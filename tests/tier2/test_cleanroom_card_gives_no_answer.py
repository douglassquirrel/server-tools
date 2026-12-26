"""Tier 2: a private drive is closed, or its opening undone, whatever card answers or does not answer (gardener's A5 and C2 of 25 December 2026, and its reading of fdbdec4, 22:41Z; PLAN.md, Settled 280 and 281). That card is asked by a
process of its own is tested in test_cleanroom_card_apart.py; here that process is stood in for (conftest.py), and what cleanroom makes of its end is looked at."""
import os
import threading
from types import SimpleNamespace

import pytest
from test_cleanroom_backup import (  # noqa: F401
    WORK_RO,
    pair,
    with_a_service,
)
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_close import (  # noqa: F401
    UNASKED,
    close,
    ends,
    private,
    queue,
)
from test_cleanroom_drive_in_trouble import unlocked
from test_cleanroom_open import calls, ready  # noqa: F401

from servertools import typed

QUEUE = "/data/work/card-queue"
NOT_ASKED = "so card's jobs were not looked at, and none of its services was stopped"
SILENT = "card cannot be asked: it gave no answer within 90 seconds, and was ended"
CLOSED = "c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot"
MAY_BE = "may be stopped, or stop in a moment"


@pytest.fixture
def silent(monkeypatch):
    """Card gives no answer to this question, and is ended; after: from which time on that it is asked."""
    from servertools import cardapart
    real, asked = cardapart.converse, []

    def to(*questions, first=(), after=0):
        def converse(folder, words, within, hear):
            if words[0] in questions:
                asked.append(words[0])
            if words[0] not in questions or len(asked) <= after:
                return real(folder, words, within, hear)
            for line in first:
                hear(line)
            raise cardapart.CardUnusable(SILENT)
        monkeypatch.setattr(cardapart, "converse", converse)
    return to


@pytest.mark.parametrize("way", [(), ("--stop-now",), ("--when-done",)])
def test_card_that_does_not_name_its_jobs_keeps_no_drive_open(private, capfd, silent, way):  # noqa: F811
    silent("jobs")
    lines, err = close(capfd, *way, left=1)
    assert err == "" and lines.count(f"{SILENT}: {NOT_ASKED}") == 1 and lines[-1] == UNASKED and unlocked(private) == []


def test_card_that_cannot_be_reserved_is_not_asked_again(private, capfd, silent):  # noqa: F811
    silent("reserve")
    lines, err = close(capfd, "--stop-now", left=1)
    assert err == "" and f"{SILENT}: {NOT_ASKED}" in lines and f"the card may still be reserved on c07, for 24 hours at most: {typed.card('/data/work/card-queue', 'release')} frees it" in lines and unlocked(private) == []


def test_a_lock_that_is_taken_between_the_look_and_the_release_does_not_hold_the_closing(private, capfd, silent):  # noqa: F811
    """A5: from here on no Ctrl-C is heard."""
    silent("release")
    lines, err = close(capfd, "--stop-now")
    assert err == "" and SILENT in lines and f"the card may still be reserved on c07, for 24 hours at most: {typed.card('/data/work/card-queue', 'release')} frees it" in lines and lines[-1] == CLOSED and unlocked(private) == []


def test_a_running_job_that_card_does_not_answer_for_keeps_the_drive_open_with_a_way_on(private, capfd, silent):  # noqa: F811
    queue(private, job(7, "running"))
    silent("stop")
    lines, err = close(capfd, "--stop-now", left=3)
    assert f"{SILENT}: {NOT_ASKED}" in lines and "job 7 (film) runs, and card cannot ask it to stop: end it by hand" in err


def test_a_job_that_was_asked_to_stop_is_not_called_stopped_when_card_falls_silent(private, capfd, silent):  # noqa: F811
    """gardener's M3: no answer is not the answer that no job runs. The first two looks are those before it is asked to stop."""
    queue(private, job(7, "running"))
    silent("jobs", after=2)
    lines, err = close(capfd, "--stop-now", left=1)
    assert err == "" and "whether job 7 (film) has ended is not known" in lines and "job 7 (film) is stopped" not in lines and lines[-1] == UNASKED


def test_a_waiting_job_is_not_called_taken_off_when_card_falls_silent_after_its_notes_failed(private, capfd, monkeypatch, silent):  # noqa: F811
    """gardener's N2: the look whether it is still there gives no job either where card gives no answer."""
    from servertools import cardapart
    queue(private, job(8, "waiting"))

    def unwritten(*_args):
        raise cardapart.Unwritten("No space left on device")
    monkeypatch.setattr(cardapart, "ask_stop", unwritten)
    silent("jobs", after=1)
    lines, _ = close(capfd, "--stop-now", left=1)
    assert f"{SILENT}: {NOT_ASKED}" in lines and not any("is taken off the queue" in line for line in lines) and lines[-1] == UNASKED


# The services

def test_services_that_were_stopped_before_card_fell_silent_are_told(private, capfd, silent):  # noqa: F811
    silent("services", first=['{"stopped": "talk"}'])
    lines, err = close(capfd, left=1)
    assert err == "" and f"{SILENT}: not every service of card's may be stopped" in lines and "stopped: the card's service talk, in-house-tools/page" in lines and lines[-1] == UNASKED


def test_the_service_whose_stop_was_under_way_is_named_at_the_closing(private, capfd, silent):  # noqa: F811
    """gardener's I1: its STOP runs on by itself, now without a limit."""
    silent("services", first=['{"stopped": "talk"}', '{"stopping": "voice"}'])
    lines, _ = close(capfd, left=1)
    assert f"{SILENT}: not every service of card's may be stopped; voice {MAY_BE}" in lines


@pytest.mark.parametrize(("first", "words"), [
    (('{"stopping": "voice"}',), f"(voice {MAY_BE})"),
    (('{"stopped": "talk"}', '{"stopping": "voice"}'), f"(the card's service talk was stopped; card starts it when a job needs it) (voice {MAY_BE})")])
def test_the_service_whose_stop_was_under_way_is_named_when_a_closing_is_stopped_by_hand(private, capfd, monkeypatch, first, words):  # noqa: F811
    """Seen with a real STOP of a minute (cr-box, 25 December 2026): the drive stayed open, and nobody was told that the service was going."""
    from servertools import cardapart
    real = cardapart.converse

    def converse(queue, asked, within, hear):
        if asked[0] != "services":
            return real(queue, asked, within, hear)
        for line in first:
            hear(line)
        raise KeyboardInterrupt
    monkeypatch.setattr(cardapart, "converse", converse)
    _, err = close(capfd, left=3)
    assert err == f"cleanroom: c07 stays open: stopped by hand {words}\n"


@pytest.mark.parametrize(("first", "words"), [
    (('{"stopping": "voice"}',), f", but for the card's service voice, which {MAY_BE}"),
    (('{"stopped": "talk"}', '{"stopping": "voice"}'), f", but for the card's services talk, which is stopped, and voice, which {MAY_BE}"),
    (('{"stopped": "talk"}', '{"stopped": "words"}', '{"stopping": "voice"}'), f", but for the card's services talk and words, which are stopped, and voice, which {MAY_BE}")])
def test_the_service_whose_stop_was_under_way_is_named_when_an_opening_is_undone(ready, capfd, silent, first, words):  # noqa: F811
    silent("services", first=first)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == f"cleanroom: {SILENT}; c07 is locked, and all is as it was{words}\n" and unlocked(ready) == []


def test_the_service_whose_stop_was_under_way_is_named_when_a_backup_is_refused(pair, capfd, silent):  # noqa: F811
    silent("services", first=['{"stopping": "voice"}'])
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == f"cleanroom: {SILENT}; c08 and c07 are locked, and all is as it was, but for the card's service voice, which {MAY_BE}\n"


# The time that one closing gives card

@pytest.fixture
def slow(monkeypatch):
    """Every question takes card so many seconds, by a clock of the test's own; what was asked."""
    from servertools import cardapart, cleanroomclose
    found, real = SimpleNamespace(now=1000.0, asked=[], takes={}), cardapart.converse

    def converse(folder, words, within, hear):
        found.asked.append(words[0])
        found.now += found.takes.get(words[0], 0)
        return real(folder, words, within, hear)
    monkeypatch.setattr(cardapart, "converse", converse)
    monkeypatch.setattr(cleanroomclose, "monotonic", lambda: found.now, raising=False)
    return found


def test_all_that_one_closing_asks_of_card_has_an_end(private, capfd, slow):  # noqa: F811
    """gardener's M2: each question had its own 90 seconds, and an account may name some forty thousand jobs that wait."""
    queue(private, *(job(number, "waiting") for number in range(1, 41)))
    slow.takes = {"lock": 60, "stop": 60}
    lines, err = close(capfd, "--stop-now", left=1)
    assert err == "" and slow.now - 1000 <= 600 + 60 and unlocked(private) == [] and lines[-1] == UNASKED
    assert lines.count(f"card is not asked any more, as its answers took over 10 minutes in all: {NOT_ASKED}") == 1


def test_a_card_that_answers_a_little_slowly_is_asked_for_as_long_as_its_job_runs(private, capfd, slow, monkeypatch):  # noqa: F811
    """Waiting for a job may take hours, with a question each second: that is no time that card took."""
    from servertools import cleanroomclose
    queue(private, job(7, "running"))
    slow.takes = {"jobs": 4}
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: slow.now > 5000 and ends(private, 7))
    lines, err = close(capfd, "--when-done")
    assert err == "" and lines[-1] == CLOSED and slow.now > 5000


def test_cards_lock_is_asked_for_once_not_ten_times(private, capfd, slow, monkeypatch):  # noqa: F811
    """The one process looks at it for some seconds itself."""
    from servertools import cardapart
    monkeypatch.setattr(cardapart, "lock_is_free", lambda *_args: slow.asked.append("look"))          # None: it is kept
    lines, _ = close(capfd, left=1)
    assert slow.asked.count("look") == 1 and f"card cannot be asked, as another program keeps its lock: {NOT_ASKED}" in lines


@pytest.mark.parametrize("text", ['{"jobs": [{"id": 1, "pid": "x", "who": "a", "state": "running"}], "ended": [], "reservation": null}', '{"jobs": [], "ended": [], "reservation": 4, "stop_after": 5}'])
def test_a_state_with_the_wrong_kinds_in_it_is_no_fault_of_cleanrooms_and_keeps_no_drive_open(private, capfd, text):  # noqa: F811
    private.write(f"{QUEUE.lstrip('/')}/state.json", text)
    lines, err = close(capfd, left=1)
    assert err == "" and any(line.startswith("card cannot be asked: ") and line.endswith(NOT_ASKED) for line in lines) and lines[-1] == UNASKED


def test_card_that_does_not_stop_its_services_undoes_the_opening(ready, capfd, silent):  # noqa: F811
    silent("services")
    assert cleanroom("open", "c07") == 3
    assert f"{SILENT}" in capfd.readouterr().err and unlocked(ready) == []


def test_the_look_before_an_opening_says_that_card_gives_no_answer(ready, capfd, silent):  # noqa: F811
    silent("jobs")
    assert cleanroom("open", "c07") == 3
    assert f"NOT OK: the card's jobs: {SILENT}" in capfd.readouterr().out and calls(ready) == []


def test_a_pipe_in_the_place_of_card_conf_does_not_hold_the_look(ready, capfd):  # noqa: F811
    conf, held = ready.root / QUEUE.lstrip("/") / "card.conf", []
    conf.unlink()
    os.mkfifo(conf)

    def free():                      # ends the wait of code that reads there: it must not be what ends this look
        try:
            os.close(os.open(conf, os.O_WRONLY | os.O_NONBLOCK))
            held.append(1)
        except OSError:
            pass
    timer = threading.Timer(3, free)
    timer.start()
    left = cleanroom("open", "c07", "--dry-run")
    timer.cancel()
    timer.join()
    assert left == 3 and held == [] and "NOT OK: the card's jobs: " in capfd.readouterr().out


def test_the_rights_that_an_account_names_for_card_conf_are_never_a_programs(ready, monkeypatch):  # noqa: F811
    from servertools import cardapart, cleanroomsteps
    monkeypatch.setattr(cardapart, "conf_of", lambda _card: (b"OWNER=ana\n", 0o6777, ready.root.stat()))
    cleanroomsteps.bring_card_conf(QUEUE, "/mnt/client/c07")
    [brought] = (ready.root / "mnt/client/c07").rglob("card.conf")
    assert brought.stat().st_mode & 0o7777 == 0o644
