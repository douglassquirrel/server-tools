"""Tier 2: a planned server stop is noted first and asked for then, with card's lock let go (gardener's M4, I3 and I4 of 25 December 2026, its reading of bbed780; PLAN.md, Settled 279).
Before, SHUTDOWN ran under the lock, for up to 65 seconds, and was noted after: on a full disk nobody but the process that asked knew that the server goes down, and a job queued within the minute was cut off."""
import errno
import fcntl
import json
import os

import pytest
from conftest import START, other_job, read_state, write_state
from test_card_stop_time_limit import new_conf
from test_card_stop_to_the_end import queue_a_job
from test_card_stop_told import (  # noqa: F401
    asked,
    calls,
    card,
    full_disk,
    planned,
    shutdown,
    told,
)

from servertools import cardstate

GONE = 99_999_999                 # the number of no process


def with_plan(folder, **more):
    state = read_state(folder)
    state["stop_after"].update(more)
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def during_shutdown(monkeypatch, action):
    """SHUTDOWN, with something that happens while it runs; card's lock is free then: a test that needs it would wait for ever."""
    real = cardstate.run_stop_command

    def run(folder, key):
        with (folder.path / "lock").open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)          # a BlockingIOError if somebody holds it
        action()
        return real(folder, key)
    monkeypatch.setattr(cardstate, "run_stop_command", run)


# Noted first, asked then

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cards_lock_is_free_while_shutdown_runs_and_the_notes_say_that_it_is_asked_for(clock, folder, shutdown, stand_in_process, monkeypatch, capsys):  # noqa: F811
    found = []
    planned(clock, folder, stand_in_process)
    during_shutdown(monkeypatch, lambda: found.append(read_state(folder)["stop_after"]))
    assert card(clock, folder, "release") == 0
    [plan] = found
    assert plan["shutdown_at"] is None and plan["asking"] == {"at": START, "pid": os.getpid()}
    after = read_state(folder)["stop_after"]
    assert after["shutdown_at"] == START and "asking" not in after and calls(shutdown) == ["stop shutdown -h +10"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_job_is_taken_while_the_stop_is_asked_for(clock, folder, shutdown, stand_in_process, monkeypatch, capsys):  # noqa: F811
    codes = []
    planned(clock, folder, stand_in_process)
    during_shutdown(monkeypatch, lambda: codes.append(queue_a_job(clock, folder)))
    assert card(clock, folder, "release") == 0
    assert codes == [121] and "the server is being stopped, asked at 08:00Z after job 5 (lab)" in capsys.readouterr().err


def test_a_shutdown_that_fails_lets_jobs_in_again(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    planned(clock, folder, stand_in_process)
    card(clock, folder, "release")
    plan = read_state(folder)["stop_after"]
    assert "asking" not in plan and plan["failed"]["why"] == "SHUTDOWN exit 1" and queue_a_job(clock, folder) == 0


# On a full disk

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_a_full_disk_whoever_is_not_the_helper_asks_for_nothing(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    """The helper asks within the minute, and remembers; whoever else asked would be gone, and its knowledge with it."""
    planned(clock, folder, stand_in_process)
    full_disk(monkeypatch, clock, START + 30)
    assert card(clock, folder, "release") == 120
    assert calls(shutdown) == []
    clock.sleep(30)
    assert queue_a_job(clock, folder) == 0                           # room was made: nothing was asked for, so the job is safe
    assert calls(shutdown) == ["stop shutdown -h +10"]              # and the stop comes once it has ended


def test_on_a_full_disk_with_no_helper_left_the_stop_is_asked_for_all_the_same(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    """Nobody else would, and the rented server would run on."""
    planned(clock, folder, stand_in_process)
    with_plan(folder, looker=GONE)
    full_disk(monkeypatch, clock, START + 30)
    assert card(clock, folder, "release") == 120
    assert calls(shutdown) == ["stop shutdown -h +10"]


# Who asked is gone, or is still at it

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_while_another_asks_nobody_else_does(clock, folder, shutdown, stand_in_process):  # noqa: F811
    planned(clock, folder, stand_in_process)
    with_plan(folder, asking={"at": START, "pid": os.getppid()})
    card(clock, folder, "release")
    assert calls(shutdown) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("who", "seconds"), [("gone", 1), ("alive", 91)])
def test_whoever_asked_and_did_not_come_back_is_not_waited_for(clock, folder, shutdown, stand_in_process, who, seconds):  # noqa: F811
    """It was killed while SHUTDOWN ran: it is not known whether the server stops, so no job is taken, and it is asked for again."""
    planned(clock, folder, stand_in_process)
    with_plan(folder, asking={"at": START, "pid": GONE if who == "gone" else os.getppid()})
    clock.sleep(seconds)
    assert queue_a_job(clock, folder) == 121
    card(clock, folder, "release")
    plan = read_state(folder)["stop_after"]
    assert calls(shutdown) == ["stop shutdown -h +10"] and plan["shutdown_at"] == START + seconds and "asking" not in plan


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_plan_does_not_lapse_while_its_stop_is_asked_for(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    planned(clock, folder, stand_in_process, "--within", "1h")
    clock.sleep(3599)
    during_shutdown(monkeypatch, lambda: clock.sleep(60))
    card(clock, folder, "release")
    state = read_state(folder)
    assert state["stop_after"]["shutdown_at"] == START + 3599 and not state.get("stop_over")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_that_it_is_being_asked_for(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    planned(clock, folder, stand_in_process)
    with_plan(folder, asking={"at": START, "pid": os.getppid()})
    assert told(clock, folder, capsys) == ["Server stop: being asked of the server since 08:00Z, after job 5 (lab)."]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cancel_stop_waits_until_it_is_known_how_the_asking_ended(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    """Called off before SHUTDOWN has done its work, the stop would come after the cancelling."""
    planned(clock, folder, stand_in_process)
    with_plan(folder, asking={"at": START, "pid": os.getppid()})

    def noted():
        assert calls(shutdown) == []
        state = read_state(folder)
        del state["stop_after"]["asking"]
        state["stop_after"]["shutdown_at"] = START
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(5, noted)
    assert card(clock, folder, "cancel-stop") == 0
    assert calls(shutdown) == ["stop cancel"] and read_state(folder)["stop_after"] is None
    assert "SHUTDOWN is running just now: waiting for its end" in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_time_that_a_job_took_does_not_hold_that_of_shutdown(clock, folder, shutdown, monkeypatch, capsys):  # noqa: F811
    """The job is the plan's own, and its card asks for the stop."""
    write_state(folder)

    def plan_it():
        state = read_state(folder)
        state["stop_after"] = {"job": 1, "who": "lab", "given": START, "until": START + 3600, "shutdown_at": None, "looker": os.getpid(), "boot": None}
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(1, plan_it)
    during_shutdown(monkeypatch, lambda: clock.sleep(60))
    assert card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/bin/sleep", "0.1") == 0
    [said] = [line for line in capsys.readouterr().err.splitlines() if "ended with exit 0 after" in line]
    assert calls(shutdown) == ["stop shutdown -h +10"] and int(said.rpartition(" ")[2].rstrip("s.")) < 60


# I4: not known is not fine

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("cancel", "why"), [(None, "card.conf has no SHUTDOWN_CANCEL"), ("SHUTDOWN_CANCEL=/usr/bin/false", "SHUTDOWN_CANCEL exit 1")])
def test_a_cancelled_plan_whose_stop_may_still_come_has_an_exit_of_its_own(clock, folder, shutdown, stand_in_process, capsys, cancel, why):  # noqa: F811
    new_conf(folder, "SHUTDOWN=/usr/bin/true", *([cancel] if cancel else []))
    planned(clock, folder, stand_in_process)
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 138
    said = capsys.readouterr()
    assert said.out == f"card: the plan of the server stop after job 5 is cancelled, but the server may still stop: it may have been asked to already, and that is not called off ({why}): make sure on the server with shutdown -c\n"
    assert said.err == "" and read_state(folder)["stop_after"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_cancel_that_a_full_disk_kept_out_of_the_notes_says_that_the_stop_comes_again(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):  # noqa: F811
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    full_disk(monkeypatch, clock, START + 3600)
    assert card(clock, folder, "cancel-stop") == 120
    assert capsys.readouterr().err == (f"card: the queue in {folder} cannot be written (No space left on device): the plan stands, and the stop will be asked for again: make room on that disk, "
                                       "then run it again\n")


# I3: a file of the queue's that is another's

def refused(real, name):
    def opening(path, *more, **others):
        if os.path.basename(os.fspath(path)) == name:
            raise PermissionError(errno.EACCES, "Permission denied")
        return real(path, *more, **others)
    return opening


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_log_of_use_that_is_anothers_is_said_and_the_change_is_kept(clock, folder, monkeypatch, capsys, stand_in_process):
    write_state(folder)
    assert card(clock, folder, "reserve", "10m", "--who", "ana") == 0
    capsys.readouterr()
    monkeypatch.setattr(cardstate, "open_plain", refused(cardstate.open_plain, "usage.log"))
    clock.sleep(5)
    assert card(clock, folder, "release") == 131
    assert capsys.readouterr().err == (f"card: {folder}/usage.log cannot be written (permission denied): the change itself is noted, its line in the log of use is not: run card as the queue's owner, "
                                       "or ask its owner\n")
    assert read_state(folder)["reservation"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_output_that_may_not_be_deleted_is_left_behind(clock, folder, monkeypatch, stand_in_process):
    write_state(folder, [other_job(99, stand_in_process)], next_number=100)
    state = read_state(folder)
    state["ended"] = [{"id": number, "who": "a", "command": ["true"], "exit": 0, "how": "ended", "started": 1, "ended": 2, "name": None, "expect": None} for number in range(1, 51)]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def denied(path, *_args, **_more):
        raise PermissionError(errno.EACCES, "Permission denied")
    monkeypatch.setattr(type(folder), "unlink", denied)
    stand_in_process.kill()
    stand_in_process.wait()
    assert card(clock, folder, "release") == 0
    assert [entry["id"] for entry in read_state(folder)["ended"]][-1] == 99
