"""Tier 2: a private drive is closed, or its opening undone, whatever card answers or does not answer (gardener's A5 and C2 of 25 December 2026; PLAN.md, Settled 279). That card is asked by a process of its own is tested in
test_cleanroom_card_apart.py; here that process is stood in for (conftest.py), and what cleanroom makes of its end is looked at."""
import os
import threading

import pytest
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_close import close, private, queue  # noqa: F401
from test_cleanroom_drive_in_trouble import unlocked
from test_cleanroom_open import calls, ready  # noqa: F401

QUEUE = "/data/work/card-queue"
NOT_ASKED = "so card's jobs were not looked at, and none of its services was stopped"
SILENT = "card cannot be asked: it gave no answer within 90 seconds, and was ended"
CLOSED = "c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot"


@pytest.fixture
def silent(monkeypatch):
    """Card gives no answer to this question, and is ended."""
    from servertools import cleanroomcard
    real = cleanroomcard.converse

    def to(*questions, first=()):
        def converse(folder, words, within, hear):
            if words[0] not in questions:
                return real(folder, words, within, hear)
            for line in first:
                hear(line)
            raise cleanroomcard.CardUnusable(SILENT)
        monkeypatch.setattr(cleanroomcard, "converse", converse)
    return to


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", [(), ("--stop-now",), ("--when-done",)])
def test_card_that_does_not_name_its_jobs_keeps_no_drive_open(private, capfd, silent, way):  # noqa: F811
    silent("jobs")
    lines, err = close(capfd, *way, left=1)
    assert err == "" and lines.count(f"{SILENT}: {NOT_ASKED}") == 1 and lines[-1] == CLOSED and unlocked(private) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_card_that_cannot_be_reserved_is_not_asked_again(private, capfd, silent):  # noqa: F811
    silent("reserve")
    lines, err = close(capfd, "--stop-now", left=1)
    assert err == "" and f"{SILENT}: {NOT_ASKED}" in lines and "the card may still be reserved on c07, for 24 hours at most: card release frees it" in lines and unlocked(private) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_lock_that_is_taken_between_the_look_and_the_release_does_not_hold_the_closing(private, capfd, silent):  # noqa: F811
    """A5: from here on no Ctrl-C is heard."""
    silent("release")
    lines, err = close(capfd, "--stop-now")
    assert err == "" and SILENT in lines and "the card may still be reserved on c07, for 24 hours at most: card release frees it" in lines and lines[-1] == CLOSED and unlocked(private) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_running_job_that_card_does_not_answer_for_keeps_the_drive_open_with_a_way_on(private, capfd, silent):  # noqa: F811
    queue(private, job(7, "running"))
    silent("stop")
    lines, err = close(capfd, "--stop-now", left=3)
    assert f"{SILENT}: {NOT_ASKED}" in lines and "job 7 (film) runs, and card cannot ask it to stop: end it by hand" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_services_that_were_stopped_before_card_fell_silent_are_told(private, capfd, silent):  # noqa: F811
    silent("services", first=['{"stopped": "talk"}'])
    lines, err = close(capfd, left=1)
    assert err == "" and f"{SILENT}: not every service of card's may be stopped" in lines and "stopped: the card's service talk, in-house-tools/page" in lines and lines[-1] == CLOSED


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("text", ['{"jobs": [{"id": 1, "pid": "x", "who": "a", "state": "running"}], "ended": [], "reservation": null}', '{"jobs": [], "ended": 3, "reservation": 4, "stop_after": 5}'])
def test_a_state_with_the_wrong_kinds_in_it_is_no_fault_of_cleanrooms_and_keeps_no_drive_open(private, capfd, text):  # noqa: F811
    private.write(f"{QUEUE.lstrip('/')}/state.json", text)
    lines, err = close(capfd, left=1)
    assert err == "" and any(line.startswith("card cannot be asked: ") and line.endswith(NOT_ASKED) for line in lines) and lines[-1] == CLOSED


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_card_that_does_not_stop_its_services_undoes_the_opening(ready, capfd, silent):  # noqa: F811
    silent("services")
    assert cleanroom("open", "c07") == 3
    assert f"{SILENT}" in capfd.readouterr().err and unlocked(ready) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_look_before_an_opening_says_that_card_gives_no_answer(ready, capfd, silent):  # noqa: F811
    silent("jobs")
    assert cleanroom("open", "c07") == 3
    assert f"NOT OK: the card's jobs: {SILENT}" in capfd.readouterr().out and calls(ready) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_rights_that_an_account_names_for_card_conf_are_never_a_programs(ready, monkeypatch):  # noqa: F811
    from servertools import cleanroomcard, cleanroomsteps
    monkeypatch.setattr(cleanroomcard, "conf_of", lambda _card: (b"OWNER=ana\n", 0o6777))
    cleanroomsteps.bring_card_conf(QUEUE, "/mnt/client/c07")
    [brought] = (ready.root / "mnt/client/c07").rglob("card.conf")
    assert brought.stat().st_mode & 0o7777 == 0o644
