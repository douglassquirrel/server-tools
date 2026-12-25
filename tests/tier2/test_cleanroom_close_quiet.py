"""Tier 2: cleanroom close says that it waits when a step takes over a minute, and does all that it did (PLAN.md, Settled 262)."""
import threading

import pytest
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_close import CLOSED, CLOSING, close, ends, private, queue  # noqa: F401
from test_cleanroom_open import calls, ready  # noqa: F401

from servertools import card, cleanroomclose, cleanroomsteps

WAITS = "this has taken over a minute: the drive may not be answering."
NOT_YET = "this has taken over a minute: not all that was written may be on c07 yet"          # until all is written out


@pytest.fixture
def slow(private, monkeypatch):  # noqa: F811
    """A machine whose steps can be made to stand still until close has said that it waits."""
    from servertools import cleanroomquiet
    monkeypatch.setattr(cleanroomquiet, "LIMIT", 0.01)
    said = threading.Event()
    put = cleanroomquiet.put
    monkeypatch.setattr(cleanroomquiet, "put", lambda words, screen: (put(words, screen), said.set() if private.said_in in words else None))

    def stand_still(module, name, words=WAITS):
        private.said_in, work = words, getattr(module, name)
        monkeypatch.setattr(module, name, lambda *args, **more: (said.wait(10), work(*args, **more))[-1])   # it says so once: a later call finds it said
    private.stand_still = stand_still
    return private


def test_a_step_that_stands_still_is_said_and_the_drive_is_closed_all_the_same(slow, capfd):
    slow.stand_still(cleanroomsteps, "log_to")
    lines, err = close(capfd)
    assert any(line.startswith(WAITS) for line in lines)
    assert (err, calls(slow), [line for line in lines if not line.startswith((WAITS, NOT_YET))]) == ("", CLOSING, CLOSED)


def test_it_is_said_too_while_card_is_asked_whose_own_words_are_hidden(slow, capfd):
    queue(slow, job(8, "waiting"))
    slow.stand_still(card, "main", NOT_YET)
    lines, err = close(capfd, "--stop-now")
    assert lines[0].startswith(NOT_YET) and err == "" and calls(slow) == CLOSING
    assert "job 8 (film) was waiting, and is taken off the queue" in lines


def test_each_look_at_a_job_that_runs_begins_the_minute_anew(private, capfd, monkeypatch):  # noqa: F811
    """Waiting for a job to end is no drive that does not answer: close has said that it waits."""
    from servertools import cleanroomquiet
    heard, looks = [], []
    monkeypatch.setattr(cleanroomquiet.Quiet, "heard", lambda self: heard.append(len(looks)))

    def wait(_seconds):
        looks.append(1)
        if len(looks) == 5:
            ends(private, 7)
    monkeypatch.setattr(cleanroomclose, "sleep", wait)
    queue(private, job(7, "running"))
    close(capfd, "--when-done")
    assert {0, 1, 2, 3, 4, 5} <= set(heard)


def test_with_no_drive_open_nothing_waits(private, capfd):  # noqa: F811
    close(capfd)
    lines, _ = close(capfd)
    assert lines == ["no private drive is open: nothing to do"]
