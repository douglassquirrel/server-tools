"""Tier 2: a planned stop that fails, lapses or meets a restart is told and not forgotten (PLAN.md, Settled 276): the rented server costs money while it runs, and nobody's work may be cut off unsaid."""
import contextlib
import errno
import json
import os
import shlex
from collections import namedtuple

import pytest
from conftest import START, STUBS, card_main, end, other_job, read_state, write_state

from servertools import cardstate, cardstopafter, typed
from servertools.cardbase import CardError

REAL_HELPER = cardstopafter.start_helper             # before the stand-in that every test has
THIS, BEFORE = "11111111-2222-3333-4444-555555555555", "99999999-8888-7777-6666-555555555555"
STOP_SERVER = shlex.quote(str(STUBS / "stop-server"))


@pytest.fixture
def shutdown(folder, tmp_path, monkeypatch):
    """A card.conf whose SHUTDOWN and SHUTDOWN_CANCEL only write down that they ran; the file they write in."""
    path = tmp_path / "stopped"
    monkeypatch.setenv("AFTER_TEST_STOPPED", str(path))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SHUTDOWN={STOP_SERVER} shutdown -h +10\nSHUTDOWN_CANCEL={STOP_SERVER} cancel\n")
    return path


@pytest.fixture
def boot(monkeypatch):
    """This boot's id, to be changed by the test."""
    found = {"id": THIS}
    monkeypatch.setattr(cardstate, "boot_id", lambda path=None: found["id"])
    return found


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


def calls(shutdown):
    return shutdown.read_text().splitlines() if shutdown.exists() else []


def planned(clock, folder, process, *more):
    """A stop planned after job 5, which has ended since; nobody has used card after it."""
    write_state(folder, [other_job(5, process)], next_number=6)
    assert card(clock, folder, "stop-after", "5", "--who", "lab", *more) == 0
    end(process)


def asked(clock, folder, process):
    """The planned stop has come: SHUTDOWN has run, and the server goes down in ten minutes."""
    planned(clock, folder, process)
    assert card(clock, folder, "release") == 0


def told(clock, folder, capsys):
    """What card status says of the stop."""
    capsys.readouterr()
    assert card(clock, folder, "status") == 0
    return [line for line in capsys.readouterr().out.splitlines() if line.startswith("Server stop")]


def as_json(clock, folder, capsys):
    capsys.readouterr()
    assert card(clock, folder, "status", "--json") == 0
    return json.loads(capsys.readouterr().out)


# A SHUTDOWN that fails

def test_a_shutdown_that_fails_keeps_the_plan_and_status_says_failed(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    planned(clock, folder, stand_in_process)
    capsys.readouterr()
    card(clock, folder, "release")
    assert "card: the planned server stop after job 5 failed: SHUTDOWN exit 1. The server is still running; it is tried again until 20:00Z.\n" in capsys.readouterr().err
    assert read_state(folder)["stop_after"]["failed"] == {"at": START, "why": "SHUTDOWN exit 1"}
    assert told(clock, folder, capsys) == ["Server stop: FAILED at 08:00Z (SHUTDOWN exit 1), after job 5 (lab): the server is still running. It is tried again until 20:00Z."]
    assert as_json(clock, folder, capsys)["stop_after"]["failed"] == {"at": START, "why": "SHUTDOWN exit 1"}


def test_the_helper_tries_a_failed_shutdown_again_until_it_works(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    planned(clock, folder, stand_in_process)
    sleep = clock.sleep

    def mended(seconds):
        sleep(seconds)
        if len(calls(shutdown)) == 3:
            monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "0")
    monkeypatch.setattr(clock, "sleep", mended)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 12 * 3600)) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"] * 4
    plan = read_state(folder)["stop_after"]
    assert plan["shutdown_at"] == START + 240 and "failed" not in plan


def test_a_plan_that_failed_to_the_end_is_told_until_somebody_cancels_it(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    planned(clock, folder, stand_in_process, "--within", "1h")
    clock.sleep(60)
    card(clock, folder, "release")
    clock.sleep(7200)
    line = "Server stop: FAILED (SHUTDOWN exit 1, last tried at 08:01Z), after job 5 (lab): given up at 09:00Z on 15 January, and the server runs on."
    assert told(clock, folder, capsys) == [line]                      # looked at by status alone: nobody has written it down
    card(clock, folder, "release")
    assert told(clock, folder, capsys) == [line] and len(calls(shutdown)) == 1
    assert as_json(clock, folder, capsys)["stop_over"]["how"] == "failed: SHUTDOWN exit 1"
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 0
    assert capsys.readouterr().out == "card: no server stop is planned.\n"
    assert told(clock, folder, capsys) == [] and as_json(clock, folder, capsys)["stop_over"] is None


# A plan whose time has passed

def test_a_plan_that_lapsed_is_told(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    card(clock, folder, "stop-after", "5", "--who", "lab", "--within", "1h")
    clock.sleep(5400)
    assert told(clock, folder, capsys) == ["Server stop: LAPSED at 09:00Z on 15 January, planned after job 5 (lab): it did not come in its time, and the server runs on."]
    answer = as_json(clock, folder, capsys)
    assert answer["stop_after"] is None and (answer["stop_over"]["how"], answer["stop_over"]["ended"]) == ("lapsed", START + 3600)


def test_a_new_plan_takes_the_word_of_the_old_one_away(clock, folder, shutdown, stand_in_process, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    card(clock, folder, "stop-after", "5", "--who", "lab", "--within", "1h")
    clock.sleep(5400)
    assert card(clock, folder, "stop-after", "5", "--who", "lab", "--within", "1h") == 0
    assert told(clock, folder, capsys) == ["Server stop: after job 5 ends and the card is empty, until 10:30Z (lab)."]
    assert as_json(clock, folder, capsys)["stop_over"] is None


def test_status_json_says_that_there_is_no_word_of_a_stop(clock, folder, capsys):
    assert as_json(clock, folder, capsys)["stop_over"] is None


# A restart

def test_a_plan_of_another_boot_stops_nobodys_server_and_is_told(clock, folder, shutdown, stand_in_process, boot, capsys):
    planned(clock, folder, stand_in_process)
    assert read_state(folder)["stop_after"]["boot"] == THIS
    boot["id"] = "after the restart"
    assert card(clock, folder, "hold", "--who", "ana", "--for", "1m", "a look") == 0
    clock.sleep(120)
    card(clock, folder, "release")
    assert calls(shutdown) == []
    assert told(clock, folder, capsys) == ["Server stop: OVER, planned after job 5 (lab): the machine has started again since, so it will not come. Plan it again if it is still wanted."]


def test_a_stop_that_came_does_not_stand_in_the_way_after_the_next_start(clock, folder, shutdown, stand_in_process, boot, capsys):
    asked(clock, folder, stand_in_process)
    boot["id"] = "after the restart"
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z on 15 January, after job 5 (lab); the machine has started again since."]
    state = read_state(folder)
    state["jobs"] = [{**other_job(6, stand_in_process), "pid": os.getpid()}]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert card(clock, folder, "stop-after", "6", "--who", "lab") == 0
    assert calls(shutdown) == ["stop shutdown -h +10"]


def test_a_plan_with_no_boot_in_it_is_judged_by_when_the_machine_started(clock, folder, shutdown, stand_in_process, monkeypatch, capsys):
    planned(clock, folder, stand_in_process)
    state = read_state(folder)
    state["stop_after"].pop("boot", None)                             # planned by an older card
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.sleep(3600)
    monkeypatch.setattr(cardstate, "machine_uptime", lambda path=None: 600)
    card(clock, folder, "release")
    assert calls(shutdown) == [] and "started again since" in told(clock, folder, capsys)[0]


def test_a_plan_with_no_boot_in_it_stands_on_a_machine_that_has_not_restarted(clock, folder, shutdown, stand_in_process, monkeypatch):
    planned(clock, folder, stand_in_process)
    state = read_state(folder)
    state["stop_after"].pop("boot", None)
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.sleep(3600)
    monkeypatch.setattr(cardstate, "machine_uptime", lambda path=None: 7200)
    card(clock, folder, "release")
    assert calls(shutdown) == ["stop shutdown -h +10"]


# The helper, when something is wrong for a while

def full_disk(monkeypatch, clock, until):
    """No space on card's disk until this time: every write of the state fails."""
    write = cardstate.Folder._write_state

    def fails(folder, state):
        if clock.time < until:
            raise OSError(errno.ENOSPC, "No space left on device")
        write(folder, state)
    monkeypatch.setattr(cardstate.Folder, "_write_state", fails)


def test_the_helper_outlives_a_full_disk_and_asks_for_the_stop_once_only(clock, folder, shutdown, stand_in_process, monkeypatch):
    planned(clock, folder, stand_in_process)
    full_disk(monkeypatch, clock, START + 400)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 12 * 3600)) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"]                # asked again each minute, `shutdown -h +10` would never come
    assert read_state(folder)["stop_after"]["shutdown_at"] == START + 60


def test_the_helper_writes_nothing_while_the_stop_is_not_due(clock, folder, shutdown, stand_in_process, monkeypatch):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    card(clock, folder, "stop-after", "5", "--who", "lab", "--within", "1h")
    before = (folder / "state.json").stat().st_mtime_ns
    full_disk(monkeypatch, clock, START + 12 * 3600)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 3600)) == 0
    assert (folder / "state.json").stat().st_mtime_ns == before and calls(shutdown) == []


@pytest.mark.parametrize(("uid", "scope", "systemd", "words"), [
    (0, None, True, ["systemd-run", "--scope", "--quiet", "--collect", "--"]),
    (0, "SCOPE=yes", True, ["systemd-run", "--scope", "--quiet", "--collect", "--"]),
    (1000, "SCOPE=user", True, ["env", "XDG_RUNTIME_DIR=/run/user/1000", "systemd-run", "--user", "--scope", "--quiet", "--collect", "--"]),
    (1000, None, True, []),
    (0, None, False, []),
    (1000, "SCOPE=user", False, [])])
def test_the_helper_gets_a_scope_of_its_own_where_the_machine_can(folder, monkeypatch, uid, scope, systemd, words):
    # A plan made from inside a server-job would lose its helper with that job's unit: systemd ends every process of it.
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"{scope or ''}\n")
    monkeypatch.setattr(cardstopafter, "running_user", lambda: (uid, "someone"))
    monkeypatch.setattr(cardstopafter, "systemd_runs", lambda: systemd)
    assert cardstopafter.own_scope(cardstate.Folder(folder).conf) == words


def test_a_helper_whose_scope_is_refused_is_started_without_one(folder, monkeypatch):
    """systemd-run ends at once where it may not make a scope: a plan with no helper would wait for somebody to use card."""
    started, start = [], cardstopafter._start
    monkeypatch.setattr(cardstopafter, "_start", lambda words: (started.append(words), start(words))[1])
    monkeypatch.setattr(cardstopafter, "own_scope", lambda conf: ["/usr/bin/false"])
    helper = REAL_HELPER(folder, 4_000_000_000, 0.05)
    try:
        assert os.getsid(helper) == helper and started == [["/usr/bin/false", *started[1]], started[1]]
        assert os.waitpid(helper, 0) == (helper, 0)                   # no plan is its own: it ends by itself
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(helper, 9)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_is_one_started_inside_a_run_whose_scope_is_refused(folder, monkeypatch):
    """The plan had been taken, as a scope was to come; with none the helper ends with the run that the stop waits for."""
    started = []
    monkeypatch.setattr(cardstopafter, "own_scope", lambda conf: ["/usr/bin/false"])
    monkeypatch.setattr(cardstopafter, "ends_with_unit", lambda: "server-job-lab-plans.service")
    real = cardstopafter._start
    monkeypatch.setattr(cardstopafter, "_start", lambda words: (started.append(words), real(["/usr/bin/false"]))[1])
    with pytest.raises(CardError) as refused:
        REAL_HELPER(folder, 4_000_000_000, 0.05)
    assert (refused.value.code, refused.value.message) == (121, (
        "card: no stop is planned from inside a run of server-job (server-job-lab-plans.service): it would wait for the run's end, and the helper that looks for it ends with the run, "
        "as systemd did not give it a scope of its own. Plan it from outside that run"))
    assert len(started) == 1


def test_status_of_a_failed_stop_whose_helper_is_gone_says_both(folder):
    plan = {"job": 5, "who": "lab", "given": START, "until": START + 3600, "shutdown_at": None, "failed": {"at": START, "why": "SHUTDOWN exit 1"}}
    assert cardstopafter.plan_line(Queue(folder), plan) == (
        "Server stop: FAILED at 08:00Z (SHUTDOWN exit 1), after job 5 (lab): the server is still running. Its helper is gone, so it is tried again only when somebody uses card: "
        f"{typed.card(folder, 'cancel-stop')}, then plan it again.")


def test_status_says_that_a_helper_of_another_boot_is_gone_though_its_number_is_in_use(clock, folder, shutdown, stand_in_process, boot):
    plan = {"job": 5, "who": "lab", "given": START, "until": START + 3600, "shutdown_at": None, "looker": os.getpid(), "boot": BEFORE}
    assert "Its helper is gone" in cardstopafter.plan_line(Queue(folder), plan)
    assert "Its helper is gone" not in cardstopafter.plan_line(Queue(folder), {**plan, "boot": THIS})


# Work that comes once the stop is asked

Queue = namedtuple("Queue", "path")


def stopping(folder):
    return f"the server is being stopped, asked at 08:00Z after job 5 (lab): {typed.card(folder, 'cancel-stop')} calls it off"


@pytest.mark.parametrize("more", [[], ["--dry-run"], ["--no-wait"]])
def test_no_job_is_queued_on_a_server_that_is_being_stopped(clock, folder, shutdown, stand_in_process, capsys, more):
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    clock.sleep(1)
    assert card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", *more, "--", "/usr/bin/true") == 121
    assert capsys.readouterr().err == f"card: {stopping(folder)}. The job was not queued.\n"
    assert read_state(folder)["jobs"] == [] and calls(shutdown) == ["stop shutdown -h +10"]


@pytest.mark.parametrize("words", [["reserve", "4h", "--who", "film"], ["reserve", "4h", "--who", "film", "--dry-run"], ["hold", "--who", "film", "--for", "4h", "the third film"]])
def test_a_reservation_and_a_hold_say_that_the_server_is_being_stopped(clock, folder, shutdown, stand_in_process, capsys, words):
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    assert card(clock, folder, *words) == 0
    assert capsys.readouterr().err == f"card: {stopping(folder)}\n"


def test_after_the_stop_is_called_off_jobs_are_taken_again(clock, folder, shutdown, stand_in_process):
    asked(clock, folder, stand_in_process)
    assert card(clock, folder, "cancel-stop") == 0
    assert card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/usr/bin/true") == 0


# Calling it off

def test_a_stop_that_could_not_be_called_off_is_not_forgotten(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):
    asked(clock, folder, stand_in_process)
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err == ("card: SHUTDOWN_CANCEL failed (exit 1): the server may still stop, and the plan stays: call it off on the server by hand (sudo shutdown -c), "
                                       f"then again: {typed.card(folder, 'cancel-stop')}\n")
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z, after job 5 (lab)."]
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "0")
    assert card(clock, folder, "cancel-stop") == 0
    assert told(clock, folder, capsys) == [] and calls(shutdown) == ["stop shutdown -h +10", "stop cancel", "stop cancel"]


def test_a_shutdown_cancel_that_cannot_start_keeps_the_plan_too(clock, folder, shutdown, stand_in_process, capsys):
    (folder / "card.conf").write_text(f"OWNER=ana\nSHUTDOWN={STOP_SERVER} shutdown -h +10\nSHUTDOWN_CANCEL=/no/such/program\n", encoding="utf-8")
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err == ("card: SHUTDOWN_CANCEL failed (it could not start): the server may still stop, and the plan stays: call it off on the server by hand (sudo shutdown -c), "
                                       f"then again: {typed.card(folder, 'cancel-stop')}\n")
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z, after job 5 (lab)."]


def test_without_shutdown_cancel_the_plan_stays_and_the_way_on_is_said(clock, folder, shutdown, stand_in_process, capsys):
    (folder / "card.conf").write_text(f"OWNER=ana\nSHUTDOWN={STOP_SERVER} shutdown -h +10\n", encoding="utf-8")
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err == ("card: the server's shutdown has already been asked for, and card.conf has no SHUTDOWN_CANCEL, so the plan stays: call it off on the server by hand "
                                       f"(sudo shutdown -c), add a line SHUTDOWN_CANCEL=shutdown -c to card.conf, then again: {typed.card(folder, 'cancel-stop')}\n")
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z, after job 5 (lab)."]
