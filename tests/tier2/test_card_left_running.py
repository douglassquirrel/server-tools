"""Tier 2: a job whose own `card run` was killed outright (kill -9) is not gone while its command runs on (gardener's Request 117, point 10; PLAN.md, Settled 360). It was called gone at the next look, and the next job started beside it. Now it
has the card until its command has ended; `card stop` ends it, and its limit is kept by whichever card looks: one whose job waits, or the helper of a planned server stop.

The command is a real process with a group of its own, as card gives each job; the card process that was killed is a number that is free."""
import json
import os
import signal
import subprocess

import pytest
from conftest import START, STUBS, card_main, end, other_job, read_state, write_state
from test_card_outlives import soon, start_run

from servertools import card as card_program
from servertools import cardjobs, cardleft, cardstate, typed
from servertools.cardbase import CardError

GRACE = 5          # the folder's card.conf
waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


def group_of(*command, **more):
    return subprocess.Popen(command, start_new_session=True, **more)


def ended(process):
    """Whether the real process has ended, looked at for a moment."""
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        return False
    return True


@pytest.fixture
def runs_on():
    """The command of the job that was left."""
    process = group_of("sleep", "300")
    yield process
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


@pytest.fixture
def killed():
    """The card process that was killed outright: its number is nobody's."""
    process = subprocess.Popen(["true"])
    process.wait()
    return process


def left(killed, runs_on, **facts):
    """Job 1 as that card left it on the queue: it runs since 30 seconds."""
    return {**other_job(1, killed), "group": {"id": runs_on.pid, "steady": START - 30}, **facts}


@pytest.fixture
def card(clock, folder):
    return lambda *words: card_main(clock, "--dir", str(folder), *words)


def second(card, *flags):
    return card("run", "--who", "ana", "--name", "second", "--limit", "1m", *flags, "--", "true")


# With real cards

@waiting
def test_a_job_whose_card_was_killed_keeps_the_card_until_card_stop_ends_it(folder, tmp_path, capfd):
    number = tmp_path / "number"
    caller = start_run(folder, "sh", "-c", f'echo $$ > "{number}"; exec sleep 300')
    soon(lambda: number.exists() and number.read_text(encoding="utf-8").strip())
    pid = int(number.read_text(encoding="utf-8"))
    try:
        soon(lambda: [job for job in cardstate.Folder(folder).load()["jobs"] if job.get("group")], seconds=5)
        os.kill(caller.pid, signal.SIGKILL)
        caller.wait()
        assert cardjobs.group_alive(pid)
        assert real_card(folder, "run", "--who", "ana", "--name", "second", "--limit", "1m", "--no-wait", "--", "true") == 121
        assert "is running, since" in capfd.readouterr().err
        assert real_card(folder, "stop", "1") == 0
        assert 'job 1 "test job" (film) stopped by card stop at ' in capfd.readouterr().out
        soon(lambda: not cardjobs.group_alive(pid))
    finally:
        caller.kill()
        caller.communicate()
        if cardjobs.group_alive(pid):
            os.killpg(pid, signal.SIGKILL)


def real_card(folder, *words):
    return card_program.main(["--dir", str(folder), *words])


# While its command runs

@waiting
def test_the_next_job_starts_only_once_its_command_has_ended(card, clock, folder, killed, runs_on, capfd):
    write_state(folder, [left(killed, runs_on)])
    clock.at(9, lambda: end(runs_on))
    assert second(card) == 0
    said = capfd.readouterr().err
    assert "card: job 2 waits: job 1 (film) is running, since 07:59Z, though its card run was killed.\n" in said
    [first, then] = read_state(folder)["ended"]
    assert (first["id"], first["how"], first["ended"]) == (1, "gone", START + 9) and then["started"] >= START + 9


@waiting
def test_status_says_so_and_how_to_end_it_and_changes_nothing(card, folder, killed, runs_on, capfd):
    write_state(folder, [left(killed, runs_on)])
    before = (folder / "state.json").read_text(encoding="utf-8")
    assert card("status") == 0
    out = capfd.readouterr().out
    assert "Running: job 1 (film) since 07:59Z, limit 1h, cannot be stopped: make video\n" in out
    assert f"  Its card run was killed, and its command runs on. Its limit is kept only while another job waits, or a server stop is planned: {typed.card(folder, 'stop', '1')} ends it.\n" in out
    assert card("status", "--json") == 0
    assert json.loads(capfd.readouterr().out)["running"]["card_gone"] is True
    assert (folder / "state.json").read_text(encoding="utf-8") == before


def test_a_job_whose_card_is_there_has_no_such_line(card, folder, stand_in_process, runs_on, capfd):
    """(A control.)"""
    write_state(folder, [left(stand_in_process, runs_on)])
    card("status")
    assert "was killed" not in capfd.readouterr().out
    card("status", "--json")
    assert "card_gone" not in json.loads(capfd.readouterr().out)["running"]


@waiting
def test_no_reservation_can_put_it_back(card, folder, killed, runs_on, capfd):
    """Its card would have done that."""
    write_state(folder, [left(killed, runs_on, stoppable=True)])
    assert card("reserve", "10m", "--who", "ana", "--dry-run") == 0
    assert "Job 1 (film) cannot be stopped" in capfd.readouterr().out


@waiting
def test_what_it_started_and_left_in_its_group_counts_too(card, folder, killed, tmp_path):
    number = tmp_path / "number"
    first = group_of("sh", "-c", f'sleep 300 & echo $! > "{number}"')
    first.wait()
    child = int(number.read_text(encoding="utf-8"))
    write_state(folder, [left(killed, first)])
    try:
        assert second(card, "--no-wait") == 121
    finally:
        os.kill(child, signal.SIGKILL)


@waiting
def test_where_it_cannot_be_told_it_counts_as_running(card, folder, killed, runs_on, monkeypatch):
    write_state(folder, [left(killed, runs_on)])
    monkeypatch.setattr(cardleft, "members", lambda group: None)
    assert second(card, "--no-wait") == 121


# When it is over

@pytest.mark.parametrize("facts", [
    {"boot": "the boot before"},
    {"group": {"id": None, "steady": START - 30, "began": 41}}], ids=["another start of the machine", "the number is another program's now"])
@waiting
def test_a_number_that_is_used_again_does_not_keep_it(card, folder, killed, runs_on, monkeypatch, facts):
    monkeypatch.setattr(cardstate, "boot_id", lambda *_: "this boot")
    monkeypatch.setattr(cardleft, "began", lambda pid: 42)
    job = left(killed, runs_on, **{"boot": "this boot", **facts})
    job["group"]["id"] = runs_on.pid
    write_state(folder, [job])
    assert second(card, "--no-wait") == 0
    assert read_state(folder)["ended"][0]["how"] == "gone" and runs_on.poll() is None


@waiting
def test_a_card_process_whose_number_is_used_again_is_gone(card, folder, stand_in_process, monkeypatch):
    """gardener's I5 of 27 December: some other program with that number kept the job on the queue for good."""
    monkeypatch.setattr(cardleft, "began", lambda pid: 42)
    write_state(folder, [{**other_job(1, stand_in_process), "began": 41}])
    assert second(card, "--no-wait") == 0


@waiting
def test_a_job_notes_when_its_card_process_began(card, folder, monkeypatch):
    monkeypatch.setattr(cardleft, "began", lambda pid: 42 if pid == os.getpid() else 43)
    seen = tmp_state(folder)
    assert card("run", "--who", "ana", "--name", "x", "--limit", "1m", "--", "cp", str(folder / "state.json"), str(seen)) == 0
    assert json.loads(seen.read_text(encoding="utf-8"))["jobs"][0]["began"] == 42


def tmp_state(folder):
    return folder.parent / "state seen by the job"


# card stop, and the limit

@waiting
def test_card_stop_kills_one_that_does_not_end_when_asked(card, clock, folder, killed, tmp_path, monkeypatch, capfd):
    ready = tmp_path / "ready"
    deaf = group_of(str(STUBS / "ignore-term"), env={**os.environ, "CARD_TEST_READY": str(ready)})
    soon(ready.exists)
    write_state(folder, [left(killed, deaf)])
    killed_at = []
    kill = os.killpg
    monkeypatch.setattr(os, "killpg", lambda group, number: (number == signal.SIGKILL and killed_at.append(clock.now()), kill(group, number), number == signal.SIGKILL and deaf.wait())[1])
    assert card("stop", "1") == 0
    assert killed_at == [START + GRACE]
    assert "job 1 (film) stopped by card stop at 08:00Z after 35s: make video\n" in capfd.readouterr().out
    assert read_state(folder)["ended"][0]["how"] == "stopped by card stop"


@waiting
def test_its_limit_is_kept_by_the_card_of_a_job_that_waits(card, clock, folder, killed, runs_on, capfd):
    write_state(folder, [left(killed, runs_on, limit=40)])
    clock.set_by = 7200          # the limit goes by what has gone by, not by the clock on the wall
    at = []
    clock.at(9, lambda: at.append(runs_on.poll()))
    assert second(card) == 0
    assert at == [None] and ended(runs_on)
    entry = read_state(folder)["ended"][0]
    assert entry["how"] == "stopped at limit" and entry["ended"] >= START + 7200 + 10


@waiting
def test_its_limit_is_kept_by_the_helper_of_a_planned_server_stop(card, clock, folder, killed, runs_on):
    write_state(folder, [left(killed, runs_on, limit=40)])
    state = read_state(folder)
    state["stop_after"] = {"job": 1, "who": "film", "given": START - 5, "until": START + 3600, "shutdown_at": None, "looker": os.getpid()}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SHUTDOWN=touch '{folder / 'down'}'\n")
    seen = []
    clock.at(59, lambda: seen.append((runs_on.poll(), (folder / "down").exists())))
    assert card("look-for-stop", "--until", str(START + 1800)) == 0
    assert seen == [(None, False)] and ended(runs_on) and (folder / "down").exists()


@waiting
def test_asked_to_stop_from_elsewhere_it_is_asked_at_once(clock, folder, killed, runs_on):
    """cleanroom asks so, and waits by itself."""
    write_state(folder, [left(killed, runs_on)])
    cardjobs.ask_stop(cardstate.Folder(folder), 1, clock.now())
    assert ended(runs_on)


@waiting
def test_one_that_this_account_may_not_end_is_said(card, folder, killed, runs_on, monkeypatch, capfd):
    write_state(folder, [left(killed, runs_on, user="miao")])

    def not_yours(_group, _number):
        raise PermissionError
    with monkeypatch.context() as patched:
        patched.setattr(os, "killpg", not_yours)
        assert card("stop", "1") == 131
    assert "card: job 1 (film) runs on without its card, and this account may not end it: run card as miao, or as root end its group: kill -- -" in capfd.readouterr().err
    assert "stop" not in read_state(folder)["jobs"][0]


# With --free-after

@waiting
def test_the_card_is_cleared_only_once_its_command_has_ended(card, clock, folder, killed, runs_on, capfd):
    write_state(folder, [left(killed, runs_on, free_after=True)])
    state = read_state(folder)
    state["to_clear"] = {"job": 1, "label": "job 1 (film)", "since": START - 30}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(9, lambda: end(runs_on))
    second(card)
    lines = [line for line in capfd.readouterr().err.splitlines() if line.startswith("card: job 2")]
    waits = next(n for n, line in enumerate(lines) if "though its card run was killed" in line)
    assert any("is cleared after job 1 (film)" in line for line in lines[waits + 1:])


# What the job's own card notes

@waiting
def test_while_a_job_runs_its_group_is_noted_and_goes_when_it_is_put_back(card, clock, folder):
    seen = []
    clock.at(3, lambda: seen.append(read_state(folder)["jobs"][0]))
    clock.at(5, lambda: card("reserve", "1m", "--who", "film"))
    clock.at(20, lambda: seen.append(read_state(folder)["jobs"][0]))
    assert card("run", "--who", "ana", "--name", "x", "--limit", "30s", "--stoppable", "--", "sleep", "300") == 122
    assert seen[0]["group"]["id"] > 1 and seen[0]["group"]["steady"] == START
    assert seen[1]["state"] == "waiting" and "group" not in seen[1]


@waiting
def test_a_job_whose_group_cannot_be_noted_runs_all_the_same(card, folder, monkeypatch, capfd):
    def full(*_words):
        raise CardError("card: the disk is full")
    monkeypatch.setattr(cardleft, "note", full)
    assert card("run", "--who", "ana", "--name", "x", "--limit", "1m", "--", "sh", "-c", "sleep 0.1; exit 3") == 3
    assert "card: job 1 goes on; that it runs could not be noted (the disk is full): should its card run be killed, the next job would start beside it\n" in capfd.readouterr().err


@waiting
def test_when_a_process_began_is_read_where_the_machine_says_it(monkeypatch, tmp_path):
    (tmp_path / "7").mkdir()
    (tmp_path / "7" / "stat").write_text("7 (a (odd) name) S 1 7 7 0 -1 4194560 1 0 0 0 0 0 0 0 20 0 1 0 98765 1 2\n", encoding="utf-8")
    monkeypatch.setattr(cardleft, "PROC", tmp_path)
    assert (cardleft.began(7), cardleft.began(8)) == (98765, None)


