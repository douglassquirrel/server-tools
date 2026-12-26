"""Tier 2: cleanroom and what card knows besides its jobs: the pieces of work that go on beside the queue (card hold) and a planned stop of the machine (card stop-after). An opening makes /data/work read-only under whoever holds, and a stop that
comes in the midst of an opening or a closing cuts it off: gardener's I1 and I2 of its second reading of 54cfeee, 26 December 2026. And a queue on the drive with files that are not its account's is said when the drive is opened (its I3).
Stand-ins as in test_cleanroom_open.py and test_cleanroom_close.py."""
import json
import os
import pwd
import shlex
import time

import pytest
from conftest import STUBS
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import (  # noqa: F401
    box,
    cleanroom,
    job,
    look,
    refused_for,
)
from test_cleanroom_close import (  # noqa: F401
    CLOSED,
    CLOSING,
    STATE,
    UNASKED,
    close,
    ends,
    private,
    state,
)
from test_cleanroom_drive_in_trouble import full
from test_cleanroom_open import (  # noqa: F401
    calls,
    kept_on_the_drive,
    opened,
    ready,
)

from servertools import cardstate

HOUR = 3600
AT = 1_900_000_000                # 2030-03-17T17:46:40Z
HOLD = {"id": 1, "who": "film", "what": "the third film", "since": AT, "until": AT + HOUR}
HELD = "to note: work that goes on beside the card's queue: hold 1, film, since 17:46Z until 18:46Z: the third film: nothing of it reaches the disk of /data/work from now until the restart: ask first"
STOP_SERVER = shlex.quote(str(STUBS / "stop-server"))
NO_SPACE = "No space left on device"


def plan(number=7, **more):
    """A stop of the machine that is planned after this job."""
    now = time.time()
    return {"job": number, "who": "lab", "given": now, "until": now + HOUR, "shutdown_at": None, "looker": os.getpid(), "boot": cardstate.boot_id(), **more}


def with_state(box, *jobs, **more):  # noqa: F811
    box.write(STATE, json.dumps({"next": 9, "jobs": list(jobs), "reservation": None, "ended": [], **more}))


@pytest.fixture
def shutdown(tmp_path, monkeypatch):
    """What SHUTDOWN and SHUTDOWN_CANCEL of the machine's card.conf wrote down: that they ran."""
    path = tmp_path / "stopped"
    monkeypatch.setenv("AFTER_TEST_STOPPED", str(path))
    return lambda: path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def may_stop(box, cancel=f"SHUTDOWN_CANCEL={STOP_SERVER} cancel\n"):  # noqa: F811
    box.write("data/work/card-queue/card.conf", f"OWNER=ana\nSHUTDOWN={STOP_SERVER} shutdown\n{cancel}")


# Before a drive is opened

def test_work_that_goes_on_beside_the_queue_is_noted_and_does_not_hinder(box, capfd):  # noqa: F811
    with_state(box, holds=[HOLD])
    left, lines = look(capfd)
    assert left == 0 and HELD in lines


def test_a_hold_whose_time_is_over_is_not_noted(box, capfd):  # noqa: F811
    with_state(box, holds=[{**HOLD, "since": 1, "until": 2}])
    assert not any("beside the card's queue" in line for line in look(capfd)[1])


PLANNED = "a planned stop of the machine: after job 7 (lab): it would come in the midst of this: card cancel-stop calls it off (expected none)"


@pytest.mark.parametrize("more", [{}, {"shutdown_at": time.time()}, {"asking": {"at": time.time(), "pid": os.getpid()}}, {"failed": {"at": 1, "why": "SHUTDOWN exit 1"}}])
def test_a_planned_stop_is_refused_whether_it_was_asked_for_or_not(box, capfd, more):  # noqa: F811
    with_state(box, holds=[HOLD], stop_after=plan(**more))
    refused_for(capfd, PLANNED)


def test_a_planned_stop_whose_time_is_over_is_no_hindrance(box, capfd):  # noqa: F811
    with_state(box, stop_after=plan(until=2))
    assert look(capfd)[0] == 0


def test_a_backup_sees_both_too(pair, capfd):  # noqa: F811
    with_state(pair, holds=[HOLD], stop_after=plan())
    assert cleanroom("backup", "c07", "c08", "--dry-run") == 3
    lines = [line[len("cleanroom: "):] for line in capfd.readouterr().out.splitlines()]
    assert HELD in lines and f"NOT OK: {PLANNED}" in lines and calls(pair) == []


def test_a_card_that_falls_silent_after_it_named_its_jobs_is_refused(box, capfd, monkeypatch):  # noqa: F811
    from servertools import cardapart
    real = cardapart.converse

    def converse(queue, words, within, hear):
        if words[0] == "holds":
            raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
        return real(queue, words, within, hear)
    monkeypatch.setattr(cardapart, "converse", converse)
    refused_for(capfd, "work that goes on beside the card's queue: card cannot be asked: it gave no answer")


# While a drive is closed

CALLED_OFF = "the machine's stop that was planned after job 7 (lab) is called off, as it would have come in the midst of the closing: stop the machine yourself once the drive is unplugged, if it is wanted still"


def test_a_stop_that_was_planned_in_the_session_does_not_cut_the_closing_off(private, capfd, shutdown):  # noqa: F811
    """The reservation of the closing held it back; when that was given back nothing stood in its way any more, and card ran SHUTDOWN there and then."""
    may_stop(private)
    with_state(private, job(7, "running"), stop_after=plan())
    from servertools import cleanroomclose
    cleanroomclose.sleep = lambda _seconds: ends(private, 7)
    lines, err = close(capfd, "--when-done")
    assert (err, lines) == ("", ["waiting for job 7 (film) to end; Ctrl-C leaves the drive open", CALLED_OFF, *CLOSED])
    assert "stop shutdown" not in shutdown() and state(private)["stop_after"] is None and state(private)["reservation"] is None


def test_a_plain_close_calls_off_a_stop_that_only_a_hold_kept_back(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, holds=[HOLD], stop_after=plan())
    lines, _ = close(capfd)
    assert lines == [CALLED_OFF, *CLOSED] and "stop shutdown" not in shutdown() and calls(private) == CLOSING


def test_a_stop_that_was_asked_for_already_is_called_off_on_the_server(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan(shutdown_at=time.time()))
    assert CALLED_OFF in close(capfd)[0] and shutdown() == ["stop cancel"]


def test_a_stop_that_cannot_be_called_off_is_said_in_cards_words_and_the_drive_is_closed(private, capfd, shutdown):  # noqa: F811
    may_stop(private, cancel="")
    with_state(private, stop_after=plan(shutdown_at=time.time()))
    lines, err = close(capfd)
    [said] = [line for line in lines if line.startswith("the machine's stop")]
    assert said.startswith("the machine's stop that was planned after job 7 (lab) could not be called off, so the machine may go off in the midst of the closing: the server's shutdown has already been asked for, and card.conf has no SHUTDOWN_CANCEL")
    assert err == "" and lines[-1] == CLOSED[-1]


def test_a_stop_that_may_still_come_after_the_plan_is_gone_is_said(private, capfd, shutdown):  # noqa: F811
    may_stop(private, cancel="")
    with_state(private, holds=[HOLD], stop_after=plan(failed={"at": 1, "why": "SHUTDOWN exit 1"}))
    [said] = [line for line in close(capfd)[0] if line.startswith("the machine's stop")]
    assert "could not be called off, so the machine may go off in the midst of the closing: the plan of the server stop after job 7 is cancelled, but the server may still stop" in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_the_plan_cannot_be_taken_away_the_card_stays_reserved(private, capfd, monkeypatch, shutdown):  # noqa: F811
    """On a full drive: the reservation is what keeps the stop back."""
    from servertools import cardapart
    may_stop(private)
    with_state(private, stop_after=plan(number=8), holds=[HOLD])

    def unwritten(*_args):
        raise cardapart.Unwritten(NO_SPACE)
    monkeypatch.setattr(cardapart, "call_stop_off", unwritten)
    lines, err = close(capfd, "--when-done")
    assert err == "" and f"card's notes on c07 could not be written ({NO_SPACE})" in lines and stands(8, NO_SPACE) in lines
    assert "the card is still reserved on c07, for 24 hours at most: card release frees it, and lets the machine's planned stop come at once: card cancel-stop before it" in lines
    assert "stop shutdown" not in shutdown() and state(private)["reservation"] is not None and lines[-1] == CLOSED[-1]


def test_a_card_that_gives_no_answer_to_it_keeps_no_drive_open(private, capfd, monkeypatch):  # noqa: F811
    from servertools import cardapart

    def silent(*_args):
        raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
    monkeypatch.setattr(cardapart, "call_stop_off", silent)
    lines, err = close(capfd, left=1)
    assert err == "" and lines[-1] == UNASKED


# gardener's M1 and I3 of its reading of 76beb6e, 26 December 2026

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_plain_close_is_marked_before_card_is_asked_too(private, capfd, monkeypatch):  # noqa: F811
    """card's planned stop does not come while the mark is there (test_card_stop_after.py)."""
    from servertools import cardapart
    seen, real = [], cardapart.call_stop_off
    monkeypatch.setattr(cardapart, "call_stop_off", lambda folder: (seen.append(private.read("run/miao/closing")), real(folder))[1])
    assert close(capfd)[0] == CLOSED and seen == ["c07\n"] and not (private.root / "run/miao/closing").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_mark_is_where_card_looks_for_it():
    from servertools import cleanroomclose, cleanroomlock
    assert cardstate.CLOSING == cleanroomclose.CLOSING == f"{cleanroomlock.FOLDER}/closing"


def stands(number, why):
    return (f"the machine's stop that is planned after job {number} (lab) could not be called off, as card's notes cannot be written ({why}): it is held back until the closing is over. "
            "If the drive stays open, it may come at any moment from then on: make room, and type card cancel-stop. If the server was asked to stop already, call that off now, in another window: sudo shutdown -c")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", ["", "--when-done"])
def test_on_a_drive_that_was_full_before_the_closing_the_planned_stop_is_named(private, capfd, shutdown, way):  # noqa: F811
    """No reservation can be noted there, and card's fault was said once already: no line named the stop, and it came in the midst of the closing."""
    may_stop(private)
    with_state(private, *([job(7, "running")] if way else []), stop_after=plan())
    full(private)
    from servertools import cleanroomclose
    cleanroomclose.sleep = lambda _seconds: ends(private, 7)
    lines, err = close(capfd, *([way] if way else []))
    assert err == "" and lines.count(stands(7, "Is a directory")) == 1 and lines[-1] == CLOSED[-1] and "stop shutdown" not in shutdown()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_card_gives_no_answer_that_a_stop_may_be_planned_is_said(private, capfd, monkeypatch):  # noqa: F811
    from servertools import cardapart

    def silent(*_args):
        raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
    monkeypatch.setattr(cardapart, "call_stop_off", silent)
    assert close(capfd, left=1)[0].count(NOT_KNOWN) == 1


NOT_KNOWN = "whether a stop of the machine is planned is not known: card status, or shutdown --show, says it"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_so_too_where_card_could_not_be_asked_before_that(private, capfd):  # noqa: F811
    private.write(STATE, "damaged")
    assert close(capfd, left=1)[0].count(NOT_KNOWN) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_where_it_is_stopped_by_hand_while_card_is_asked(private, capfd, monkeypatch):  # noqa: F811
    """card may have taken the plan away already."""
    from servertools import cardapart

    def by_hand(*_args):
        raise KeyboardInterrupt
    monkeypatch.setattr(cardapart, "call_stop_off", by_hand)
    lines, err = close(capfd, left=3)
    assert lines[-1] == NOT_KNOWN and "stopped by hand" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_mark_that_cannot_be_written_is_said_and_keeps_no_drive_open(private, capfd, monkeypatch):  # noqa: F811
    from servertools import cleanroomsteps
    from servertools.serverreadonly import Failed
    real = cleanroomsteps.write

    def write(path, text):
        if path.endswith("/closing"):
            raise Failed(f"{path} cannot be written: {NO_SPACE}")
        real(path, text)
    monkeypatch.setattr(cleanroomsteps, "write", write)
    lines, err = close(capfd, "--when-done")
    assert err == "" and lines == [f"/run/miao/closing cannot be written: {NO_SPACE}: programs that look for it may start something new, and a stop of the machine that is planned may come in the midst of the closing", *CLOSED]


def test_a_closing_that_is_stopped_by_hand_while_it_waits_leaves_the_plan(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    planned = plan()
    with_state(private, job(7, "running"), stop_after=planned)

    def stop(_seconds):
        raise KeyboardInterrupt
    from servertools import cleanroomclose
    cleanroomclose.sleep = stop
    close(capfd, "--when-done", left=3)
    assert state(private)["stop_after"] == planned and shutdown() == []


# A queue on the drive that holds files of somebody else's


def test_files_in_the_drives_queue_that_are_not_its_accounts_are_said_with_the_line_that_mends_it(ready, capfd, monkeypatch):  # noqa: F811
    from servertools import cardowner
    for name in ("lock", "state.json", "usage.log"):
        kept_on_the_drive(ready, f"work-upper/card-queue/{name}", "")
    real = cardowner.number_of
    monkeypatch.setattr(cardowner, "number_of", lambda path: 987654 if os.path.basename(path) in ("lock", "state.json") else real(path))
    me = pwd.getpwuid(os.getuid()).pw_name
    lines, _ = opened(capfd)
    assert (f"the card's folder on c07 holds files that are not {me}'s (state.json, lock), so card may take no job: sudo chown -R {me} /data/work/card-queue, now that the drive is open") in lines


def test_a_queue_on_the_drive_that_is_all_its_accounts_is_not_spoken_of(ready, capfd):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/card-queue/lock", "")
    assert not any("holds files that are not" in line for line in opened(capfd)[0])
