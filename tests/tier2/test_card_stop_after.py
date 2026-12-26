"""Tier 2: card stop-after and cancel-stop: the server stops itself after a named job, once the card is empty
(Settled 58; PLAN.md, "card stop-after and cancel-stop"). SHUTDOWN is the stand-in stop-server, which records."""
import contextlib
import json
import os
import shlex
import subprocess
import sys

import pytest
from conftest import CARD, START, STUBS, card_main, end, other_job, read_state, write_state

from servertools import card as card_module
from servertools import cardstate, cardstopafter

REAL_HELPER = cardstopafter.start_helper             # before the stand-in that every test has

STOP_SERVER = shlex.quote(str(STUBS / "stop-server"))


@pytest.fixture
def stopped(tmp_path, monkeypatch):
    path = tmp_path / "stopped"
    monkeypatch.setenv("AFTER_TEST_STOPPED", str(path))
    return path


@pytest.fixture
def shutdown(folder, stopped):
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SHUTDOWN={STOP_SERVER} shutdown -h +10\nSHUTDOWN_CANCEL={STOP_SERVER} cancel\n")
    return stopped


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


def calls(stopped):
    return stopped.read_text().splitlines() if stopped.exists() else []


def plan_after(clock, folder, number, *more):
    return card(clock, folder, "stop-after", str(number), "--who", "local-llm-trial", *more)


def test_plans_a_stop_after_a_running_job(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5) == 0
    assert capsys.readouterr().out == (
        "card: the server will stop after job 5 (film) ends and the card is empty, until 20:00Z.\n")
    assert read_state(folder)["stop_after"] == {
        "job": 5, "who": "local-llm-trial", "given": START, "until": START + 12 * 3600, "shutdown_at": None, "looker": os.getpid(), "boot": cardstate.boot_id()}
    assert calls(shutdown) == []


def test_the_window_can_be_given_and_is_at_most_a_day(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5, "--within", "25h") == 2
    assert capsys.readouterr().err == "card: --within: at most 24h\n"
    assert plan_after(clock, folder, 5, "--within", "90m") == 0
    assert read_state(folder)["stop_after"]["until"] == START + 5400


def test_stops_the_server_once_the_job_has_ended_and_the_card_is_empty(clock, folder, shutdown, stand_in_process,
                                                                       capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    clock.sleep(60)
    assert card(clock, folder, "release") == 0   # any change to card's state looks
    assert calls(shutdown) == ["stop shutdown -h +10"]
    assert "card: the server is being stopped, as planned after job 5: stopping the server\n" in (
        capsys.readouterr().err)
    plan = read_state(folder)["stop_after"]
    assert plan["shutdown_at"] == START + 60
    card(clock, folder, "release")
    assert calls(shutdown) == ["stop shutdown -h +10"]   # once only


def test_stops_after_the_named_job_when_its_own_card_run_ends_it(folder, shutdown):
    # The job itself plans the stop (a card started as a program, on the real clock), so this card runs on the real
    # clock too: card's own card run records the job's end, and that change is when it looks.
    command = [sys.executable, str(CARD), "--dir", str(folder), "stop-after", "1", "--who", "local-llm-trial"]
    assert card_module.main(["--dir", str(folder), "run", "--who", "film", "--name", "plans", "--limit", "1m", "--",
                             *command]) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"]
    helper = read_state(folder)["stop_after"]["looker"]
    assert os.getsid(helper) == helper           # it outlived the job that started it; within a minute it would end by itself
    os.kill(helper, 9)


def test_waits_for_other_work_on_the_card_and_cuts_off_nobodys(clock, folder, shutdown, capsys):
    first = subprocess.Popen(["sleep", "300"])
    second = subprocess.Popen(["sleep", "300"])
    try:
        write_state(folder, [other_job(5, first), other_job(6, second, who="voices", state="waiting")],
                    next_number=7)
        plan_after(clock, folder, 5)
        end(first)
        card(clock, folder, "release")
        assert calls(shutdown) == []
        card(clock, folder, "status")
        assert "Server stop: after job 5 ends and the card is empty, until 20:00Z (local-llm-trial).\n" in (
            capsys.readouterr().out)
        end(second)
        card(clock, folder, "release")
        assert calls(shutdown) == ["stop shutdown -h +10"]
    finally:
        for process in (first, second):
            if process.poll() is None:
                end(process)


def test_a_reservation_keeps_the_card_from_being_empty(clock, folder, shutdown, stand_in_process):
    write_state(folder, [other_job(5, stand_in_process)], reservation={"who": "ana", "until": START + 600},
                next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    any_change(clock, folder)
    assert calls(shutdown) == []
    clock.sleep(601)   # the reservation runs out
    any_change(clock, folder)
    assert calls(shutdown) == ["stop shutdown -h +10"]


def any_change(clock, folder):
    """Any change card makes to its state, which is when it looks whether the planned stop is due."""
    with card_module.Folder(folder).changing(clock.now()):
        pass


def test_lapses_unused_past_its_time(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5, "--within", "1h")
    clock.sleep(3600)
    end(stand_in_process)
    card(clock, folder, "release")
    assert calls(shutdown) == []
    state = read_state(folder)
    assert state["stop_after"] is None
    assert state["stops"][-1]["how"] == "lapsed"


def test_says_when_shutdown_fails(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    card(clock, folder, "release")
    assert "card: the planned server stop after job 5 failed: SHUTDOWN exit 1. The server is still running" in capsys.readouterr().err
    assert (failed(folder), read_state(folder).get("stops", [])) == ("SHUTDOWN exit 1", [])


def failed(folder):
    """Why the stop that is still planned has failed so far."""
    return read_state(folder)["stop_after"].get("failed", {}).get("why")


def test_cancel_before_the_job_ends_ends_the_plan(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop", "--who", "local-llm-trial") == 0
    assert capsys.readouterr().out == "card: the planned server stop after job 5 is cancelled.\n"
    end(stand_in_process)
    card(clock, folder, "release")
    assert calls(shutdown) == []
    assert read_state(folder)["stops"][-1]["how"] == "cancelled"


def test_cancel_after_shutdown_ran_calls_it_off(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    card(clock, folder, "release")
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 0
    assert calls(shutdown) == ["stop shutdown -h +10", "stop cancel"]
    assert capsys.readouterr().out == (
        "card: the planned server stop after job 5 is cancelled, and SHUTDOWN_CANCEL ran, as the server had been "
        "asked to stop: look that it stays up.\n")


def test_cancel_with_another_name_is_refused(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    assert card(clock, folder, "cancel-stop", "--who", "film") == 121
    assert capsys.readouterr().err == (
        "card: the planned server stop is local-llm-trial's, not film's: it was not cancelled.\n")
    assert read_state(folder)["stop_after"] is not None


def test_cancel_with_nothing_planned_says_so(clock, folder, shutdown, capsys):
    assert card(clock, folder, "cancel-stop") == 0
    assert capsys.readouterr().out == "card: no server stop is planned.\n"


def test_refuses_without_shutdown_in_card_conf(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5) == 121
    assert capsys.readouterr().err == (
        "card: card.conf has no SHUTDOWN: add a line SHUTDOWN=THE COMMAND THAT STOPS THE SERVER (such as "
        "shutdown -h +10)\n")


def test_refuses_a_second_plan(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process), other_job(6, stand_in_process, state="waiting")],
                next_number=7)
    plan_after(clock, folder, 5)
    assert plan_after(clock, folder, 6) == 121
    assert capsys.readouterr().err == (
        "card: a server stop is already planned, after job 5 (local-llm-trial): cancel it first with card "
        "cancel-stop\n")


def test_refuses_a_job_that_has_ended_or_is_not_there(clock, folder, shutdown, capsys):
    write_state(folder, ended=[{"id": 4, "who": "film", "command": ["x"], "exit": 0, "how": "ended",
                                "started": START - 60, "ended": START - 30}], next_number=5)
    assert plan_after(clock, folder, 4) == 121
    assert capsys.readouterr().err == "card: job 4 has already ended: name a job that waits or runs\n"
    assert plan_after(clock, folder, 9) == 125


def test_a_dry_run_says_what_it_would_plan_and_changes_nothing(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5, "--dry-run") == 0
    assert capsys.readouterr().out == (
        "card: would stop the server after job 5 (film) ends and the card is empty, until 20:00Z, with: "
        f"{STUBS / 'stop-server'} shutdown -h +10\n")
    assert "stop_after" not in read_state(folder)


def test_status_says_the_plan_and_gives_it_as_json(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    capsys.readouterr()
    card(clock, folder, "status", "--json")
    assert json.loads(capsys.readouterr().out)["stop_after"] == {
        "job": 5, "who": "local-llm-trial", "given": START, "until": START + 43200, "shutdown_at": None, "looker": os.getpid(), "boot": cardstate.boot_id()}
    end(stand_in_process)
    clock.sleep(120)
    card(clock, folder, "release")
    capsys.readouterr()
    card(clock, folder, "status")
    assert "Server stop: asked of the server at 08:02Z, after job 5 (local-llm-trial).\n" in capsys.readouterr().out


def test_status_says_nothing_of_a_stop_when_none_is_planned(clock, folder, capsys):
    card(clock, folder, "status")
    assert "Server stop" not in capsys.readouterr().out
    assert os.path.exists(folder / "card.conf")


def test_a_shutdown_taken_out_of_card_conf_after_planning_fails_the_plan(clock, folder, shutdown, stand_in_process,
                                                                          capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    (folder / "card.conf").write_text("OWNER=ana\n", encoding="utf-8")
    end(stand_in_process)
    any_change(clock, folder)
    assert "card: the planned server stop after job 5 failed: card.conf has no SHUTDOWN. The server is still running" in capsys.readouterr().err
    assert failed(folder) == "card.conf has no SHUTDOWN"


def test_a_shutdown_that_cannot_start_fails_the_plan(clock, folder, stopped, stand_in_process, capsys):
    (folder / "card.conf").write_text("OWNER=ana\nSHUTDOWN=/no/such/shutdown -h +10\n", encoding="utf-8")
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    any_change(clock, folder)
    assert failed(folder) == "SHUTDOWN could not start"


def test_cancel_after_shutdown_ran_without_shutdown_cancel_says_to_do_it_by_hand(clock, folder, stopped,
                                                                                 stand_in_process, capsys):
    (folder / "card.conf").write_text(f"OWNER=ana\nSHUTDOWN={STOP_SERVER} shutdown\n", encoding="utf-8")
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    any_change(clock, folder)
    assert card(clock, folder, "cancel-stop") == 126
    assert "card.conf has no SHUTDOWN_CANCEL, so the plan stays: call it off on the server by hand (shutdown -c)" in capsys.readouterr().err


def test_cancel_whose_shutdown_cancel_fails_says_the_server_may_still_stop(clock, folder, shutdown, stand_in_process,
                                                                           capsys, monkeypatch):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    any_change(clock, folder)
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    assert card(clock, folder, "cancel-stop") == 126
    assert "card: SHUTDOWN_CANCEL failed (exit 1): the server may still stop, and the plan stays" in capsys.readouterr().err


# The server looks by itself while a plan stands (the reviewer's Request 54, point 9): a reservation that runs out by the clock, or a job whose own card was killed, changes nothing in card's state, and the rented server ran on

def look_for_stop(clock, folder, until=START + 12 * 3600):
    return card(clock, folder, "look-for-stop", "--until", str(until))


@pytest.fixture
def looker(monkeypatch):
    """The helper that stop-after starts, not started: its words, and the number of this very process as its own."""
    started = []
    monkeypatch.setattr(cardstopafter, "start_helper", lambda *args: (started.append(args), os.getpid())[1])
    return started


def test_a_plan_has_a_helper_that_looks_for_it(clock, folder, shutdown, stand_in_process, looker):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5) == 0
    assert [(str(path), until) for path, until in looker] == [(str(folder), START + 12 * 3600)]
    assert read_state(folder)["stop_after"]["looker"] == os.getpid()


def test_a_reservation_that_runs_out_with_nobody_using_card_lets_the_planned_stop_come(clock, folder, shutdown, stand_in_process, looker):
    write_state(folder, [other_job(5, stand_in_process)], reservation={"who": "ana", "until": START + 600}, next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    assert look_for_stop(clock, folder) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"] and START + 600 <= read_state(folder)["stop_after"]["shutdown_at"] <= START + 660


@pytest.mark.parametrize("ended_by", ["cancel", "lapse", "another plan's helper"])
def test_the_helper_ends_with_its_plan(clock, folder, shutdown, stand_in_process, looker, ended_by):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5, "--within", "1h")
    if ended_by == "cancel":
        card(clock, folder, "cancel-stop")
    elif ended_by == "another plan's helper":
        state = read_state(folder)
        state["stop_after"]["looker"] = 1
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert look_for_stop(clock, folder, START + 3600) == 0
    assert calls(shutdown) == [] and clock.time <= START + (3660 if ended_by == "lapse" else 60)


def test_the_helper_goes_on_when_the_state_cannot_be_read_for_a_moment(clock, folder, shutdown, stand_in_process, looker, monkeypatch):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    whole, sleep = (folder / "state.json").read_text(encoding="utf-8"), clock.sleep
    (folder / "state.json").write_text("half", encoding="utf-8")

    def mended(seconds):
        sleep(seconds)
        if clock.time > START + 100:
            (folder / "state.json").write_text(whole, encoding="utf-8")
    monkeypatch.setattr(clock, "sleep", mended)
    assert look_for_stop(clock, folder) == 0 and calls(shutdown) == ["stop shutdown -h +10"]


def test_status_says_when_nobody_looks_for_the_stop_any_more(clock, folder, shutdown, stand_in_process, looker, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    state = read_state(folder)
    del state["stop_after"]["looker"]            # planned by an older card; or its helper was killed
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    capsys.readouterr()
    card(clock, folder, "status")
    assert ("Server stop: after job 5 ends and the card is empty, until 20:00Z (local-llm-trial). Its helper is gone, so it comes only when somebody uses card after that: "
            "card cancel-stop, then plan it again.") in capsys.readouterr().out.splitlines()


def test_a_helper_that_cannot_be_started_refuses_the_plan(clock, folder, shutdown, stand_in_process, monkeypatch, capsys):
    def fails(*_args, **_more):
        raise OSError(11, "Resource temporarily unavailable")
    monkeypatch.setattr(cardstopafter, "start_helper", REAL_HELPER)
    monkeypatch.setattr(cardstopafter.subprocess, "Popen", fails)
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert plan_after(clock, folder, 5) == 126
    assert capsys.readouterr().err == "card: the helper that looks for the stop could not be started (Resource temporarily unavailable): no stop is planned\n"
    assert read_state(folder).get("stop_after") is None


def test_the_real_helper_runs_on_its_own_and_ends_at_cancel(folder, shutdown, stand_in_process):
    from servertools.cardbase import Clock
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    helper = REAL_HELPER(folder, 4_000_000_000, 0.05)
    try:
        assert os.getsid(helper) == helper       # no closed window or ended ssh ends it
        assert card_main(Clock(), "--dir", str(folder), "cancel-stop") == 0
        assert os.waitpid(helper, 0)[1] == 0     # no plan is its own: it ends by itself
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(helper, 9)


# A private drive that is being closed (gardener's M1 of its reading of 76beb6e, 26 December 2026): on a drive that is full card can note no reservation, so nothing of card's own holds the stop back. cleanroom's mark does, which is root's and in memory

@pytest.fixture
def closing(tmp_path, monkeypatch):
    mark = tmp_path / "miao/closing"
    mark.parent.mkdir()
    mark.write_text("c07\n", encoding="utf-8")
    monkeypatch.setattr(cardstate, "CLOSING", str(mark), raising=False)
    return mark


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_planned_stop_does_not_come_while_a_private_drive_is_being_closed(clock, folder, shutdown, stand_in_process, looker, closing, monkeypatch):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    assert card(clock, folder, "release") == 0 and calls(shutdown) == []            # any change to card's state looks
    sleep = clock.sleep

    def closed_by_then(seconds):
        sleep(seconds)
        if clock.time > START + 600:
            closing.unlink(missing_ok=True)
    monkeypatch.setattr(clock, "sleep", closed_by_then)
    assert look_for_stop(clock, folder) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"] and START + 600 <= read_state(folder)["stop_after"]["shutdown_at"] <= START + 720


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_mark_that_cannot_be_looked_at_counts_as_there(clock, folder, shutdown, stand_in_process, looker, closing):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    end(stand_in_process)
    closing.parent.chmod(0)
    try:
        assert card(clock, folder, "release") == 0 and calls(shutdown) == []
    finally:
        closing.parent.chmod(0o700)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_and_stop_after_name_the_closing_that_the_stop_waits_for(clock, folder, shutdown, stand_in_process, looker, closing, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    plan_after(clock, folder, 5)
    waits = " It waits for the end of cleanroom's closing of a private drive too."
    assert f"\ncard:{waits}\n" in capsys.readouterr().out
    card(clock, folder, "status")
    assert f"Server stop: after job 5 ends and the card is empty, until 20:00Z (local-llm-trial).{waits}" in capsys.readouterr().out.splitlines()
