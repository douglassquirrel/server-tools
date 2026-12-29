"""Tier 2: `card run --free-after` (in-house-tools' Requests 101 and 102; PLAN.md, Settled 354). What a job heard, a call say, stays in the memory of the services that it used until these end. With the flag, once the job has ended, however it ended,
every loaded service is stopped, and no other job starts before that. Where card itself was killed, the next one in the queue does it first; where a service cannot be stopped the queue stays closed, and says so.

The services are invented: START and STOP write their name with + and - in a log and make or take away a mark file; HEALTH answers while the mark is there. The jobs write in the same log, so that it holds the order of all."""
import json
import os
import shlex
import signal

import pytest
from conftest import START, card_main, end, other_job, read_state, write_state

from servertools import cardstate

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


class Card:
    def __init__(self, clock, folder, marks):
        self.clock, self.folder, self.marks, self.log = clock, folder, marks, marks / "log"
        (folder / "services").mkdir(mode=0o755)
        os.chmod(folder / "services", 0o755)
        for name in ("alpha", "beta"):
            self.service(name)
        with (folder / "card.conf").open("a", encoding="utf-8") as conf:
            conf.write("SERVICES=services\n")

    def service(self, name, stop_exit=0):
        up, log = shlex.quote(str(self.marks / f"{name}.up")), shlex.quote(str(self.log))
        stop = f"echo -{name} >> {log}; rm -f {up}" if stop_exit == 0 else f"echo {name} stays >> {log}; exit {stop_exit}"
        path = self.folder / "services" / f"{name}.conf"
        path.write_text(f"START=sh -c {shlex.quote(f'echo +{name} >> {log}; touch {up}')}\nSTOP=sh -c {shlex.quote(stop)}\nHEALTH=test -e {up}\nMAINTAINER=film\n", encoding="utf-8")
        os.chmod(path, 0o644)

    def __call__(self, *words):
        return card_main(self.clock, "--dir", str(self.folder), *words)

    def run(self, *flags, says="first", then="exit 0", who="call"):
        return self("run", "--who", who, "--name", says, "--limit", "1m", *flags, "--", "sh", "-c", f"echo {says} >> {shlex.quote(str(self.log))}; {then}")

    def did(self):
        return self.log.read_text(encoding="utf-8").split("\n")[:-1] if self.log.exists() else []

    def state(self):
        return read_state(self.folder)

    def left_by_a_killed_card(self, process, services=("alpha",)):
        """A job with the flag whose card process was killed outright: its number is on the queue still, and what it used is loaded."""
        write_state(self.folder, jobs=[{**other_job(7, process, who="call"), "free_after": True, "name": "a call"}], next_number=8)
        state = self.state()
        state["loaded"] = {name: {"since": START - 40, "job": 7} for name in services}
        state["to_clear"] = {"job": 7, "label": 'job 7 "a call" (call)', "since": START - 30}
        (self.folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
        for name in services:
            (self.marks / f"{name}.up").touch()
        end(process)


@pytest.fixture
def card(clock, folder, tmp_path):
    (tmp_path / "marks").mkdir()
    return Card(clock, folder, tmp_path / "marks")


# However the job ends

@WAITING
def test_once_the_job_has_ended_what_it_used_is_stopped_and_its_own_exit_stays(card, capfd):
    assert card.run("--free-after", "--uses", "alpha", then="echo words; exit 3") == 3
    assert card.did() == ["+alpha", "first", "-alpha"]
    assert card.state()["loaded"] == {} and "to_clear" not in card.state()
    out, err = capfd.readouterr()
    assert out == "words\n" and "card: job 1: the card is cleared after it, as asked: stopped alpha.\n" in err


def test_without_the_flag_what_it_used_stays_loaded(card):
    """(A control.)"""
    assert card.run("--uses", "alpha") == 0
    assert card.did() == ["+alpha", "first"] and list(card.state()["loaded"]) == ["alpha"]


@WAITING
def test_what_others_left_loaded_goes_too(card):
    (card.marks / "beta.up").touch()
    assert card.run("--free-after", "--uses", "alpha", "--keeps", "beta") == 0
    assert card.did() == ["+alpha", "first", "-alpha", "-beta"]


@WAITING
@pytest.mark.parametrize("then, meanwhile, code", [
    ("kill -9 $$", None, 137),
    ("sleep 100", None, 122),
    ("sleep 100", "card stop", 128),
    ("sleep 100", signal.SIGTERM, 124),
    ("sleep 100", signal.SIGHUP, 124)], ids=["killed", "past its limit", "card stop", "card itself stopped", "its connection gone"])
def test_so_it_is_however_the_job_ends(card, then, meanwhile, code):
    def ask():
        if meanwhile == "card stop":
            with cardstate.Folder(card.folder).changing(card.clock.now()) as state:
                state["jobs"][0]["stop"] = True
        else:
            os.kill(os.getpid(), meanwhile)
    if meanwhile:
        card.clock.at(5, ask)
    assert card.run("--free-after", "--uses", "alpha", then=then) == code
    assert card.did() == ["+alpha", "first", "-alpha"] and card.state()["loaded"] == {} and "to_clear" not in card.state()


@WAITING
def test_a_job_that_is_put_back_for_a_reservation_leaves_nothing_loaded_meanwhile(card):
    card.clock.at(5, lambda: card("reserve", "1m", "--who", "film"))
    card.clock.at(20, lambda: card.log.open("a").write("reserved\n"))
    assert card.run("--free-after", "--stoppable", "--uses", "alpha", then="[ $(grep -c first " + shlex.quote(str(card.log)) + ") = 2 ] || sleep 100") == 0
    assert card.did() == ["+alpha", "first", "-alpha", "reserved", "+alpha", "first", "-alpha"]


@WAITING
def test_a_command_that_cannot_be_started_heard_nothing(card):
    """What was loaded for it stays, as for any job."""
    assert card("run", "--who", "call", "--name", "x", "--limit", "1m", "--free-after", "--uses", "alpha", "--", "/no/such/program") == 123
    assert card.did() == ["+alpha"] and "to_clear" not in card.state()


# Nobody starts before it is done

@WAITING
def test_the_next_job_clears_first_where_card_itself_was_killed(card, stand_in_process, capfd):
    card.left_by_a_killed_card(stand_in_process)
    assert card.run("--uses", "alpha", says="second", who="film") == 0
    assert card.did() == ["-alpha", "+alpha", "second"]
    assert 'card: job 8: the card is cleared after job 7 "a call" (call), as was asked for it: stopped alpha.\n' in capfd.readouterr().err
    assert "to_clear" not in card.state()


@WAITING
def test_while_another_card_clears_it_the_next_job_waits(card, stand_in_process, clock, capfd):
    card.left_by_a_killed_card(stand_in_process)
    state = card.state()
    state["to_clear"]["by"] = {"pid": os.getpid()}
    (card.folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def done():
        with cardstate.Folder(card.folder).changing(clock.now()) as now:
            del now["to_clear"]
        card.log.open("a").write("cleared\n")
    clock.at(9, done)
    assert card.run(says="second", who="film") == 0
    assert card.did()[:1] == ["cleared"] and 'job 8 waits: the card is being cleared after job 7 "a call" (call).' in capfd.readouterr().err


@WAITING
def test_a_restart_of_the_machine_has_cleared_it(card, stand_in_process, monkeypatch):
    monkeypatch.setattr(cardstate, "boot_id", lambda *_: "the boot before")
    card.left_by_a_killed_card(stand_in_process, services=())
    state = card.state()
    state["to_clear"]["boot"] = "the boot before"
    (card.folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setattr(cardstate, "boot_id", lambda *_: "this boot")
    card("status")
    assert card.run(says="second", who="film") == 0
    assert "to_clear" not in card.state()


# Where it cannot be cleared

NOT = "card: job 1: the card is NOT cleared after it: alpha's STOP failed (exit 4). What it used may still hold what the job heard, and no other job starts: "


@pytest.fixture
def stuck(card):
    """A job with the flag has ended, and alpha could not be stopped."""
    card.service("alpha", stop_exit=4)
    assert card.run("--free-after", "--uses", "alpha", then="exit 3") == 3
    return card


@WAITING
def test_a_stop_that_fails_is_said_by_the_job_and_by_status(stuck, capfd):
    err = capfd.readouterr().err
    assert NOT in err and " free, once that is mended; or free --not-cleared --who NAME, which leaves it as it is.\n" in err
    assert stuck("status") == 0
    assert 'NOT cleared: after job 1 "first" (call): alpha\'s STOP failed (exit 4). No job starts until it is (card free), or until somebody lets it be (card free --not-cleared --who NAME).\n' in capfd.readouterr().out
    assert stuck("status", "--json") == 0
    told = json.loads(capfd.readouterr().out)["to_clear"]
    assert (told["job"], told["failed"]) == (1, "alpha's STOP failed (exit 4)")


@WAITING
def test_no_other_job_starts_then(stuck, capfd):
    capfd.readouterr()
    assert stuck.run("--uses", "alpha", "--no-wait", says="second", who="film") == 121
    assert 'job 2 cannot start now: the card could not be cleared after job 1 "first" (call): alpha\'s STOP failed (exit 4).' in capfd.readouterr().err
    assert stuck.did() == ["+alpha", "first", "alpha stays"]


@WAITING
def test_card_free_opens_the_queue_though_jobs_wait(stuck, capfd):
    def mended():
        stuck.service("alpha")
        capfd.readouterr()
        assert stuck("free") == 0
        assert "card: the card is cleared after job 1 \"first\" (call): stopped alpha.\n" in capfd.readouterr().out
    stuck.clock.at(400, mended)
    assert stuck.run(says="second", who="film") == 0
    assert stuck.did() == ["+alpha", "first", "alpha stays", "-alpha", "second"]


@WAITING
def test_somebody_s_word_opens_it_and_is_kept_with_what_was_not_cleared(stuck, capfd):
    capfd.readouterr()
    assert stuck("free", "--not-cleared", "--who", "ana") == 0
    assert capfd.readouterr().out == 'card: NOT cleared after job 1 "first" (call), by ana\'s word: alpha stays as it is, and may still hold what the job heard. Other jobs start again.\n'
    [ended] = [entry for entry in stuck.state()["ended"] if entry["id"] == 1]
    assert ended["not_cleared"] == {"who": "ana", "at": stuck.clock.now(), "why": "alpha's STOP failed (exit 4)", "services": ["alpha"]} and "to_clear" not in stuck.state()
    stuck("status")
    assert "by ana's word" in capfd.readouterr().out
    assert stuck.run("--uses", "alpha", says="second", who="film") == 0


@WAITING
def test_that_word_needs_a_name_and_something_to_let_be(card, capfd):
    write_state(card.folder)
    assert card("free", "--not-cleared") == 2
    assert card("free", "--not-cleared", "--who", "ana") == 121
    assert "nothing waits to be cleared" in capfd.readouterr().err


@WAITING
def test_memory_that_is_held_still_after_the_stops_is_not_cleared(card, capfd):
    memory = card.marks / "memory"
    memory.write_text("9000 MiB, 97887 MiB\n", encoding="utf-8")
    with (card.folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=cat {shlex.quote(str(memory))}\nHOLDERS=echo python3 private-name.py\n")
    assert card.run("--free-after", "--uses", "alpha") == 0
    err = capfd.readouterr().err
    assert "the card is NOT cleared after it: 9000 MiB are still in use after the stops (more than 500 MiB)" in err and "private-name" not in err
    assert card.state()["to_clear"]["failed"].startswith("9000 MiB")


# What is refused, and what is said beforehand

@WAITING
def test_it_is_refused_with_shares_and_without_services(card, capfd):
    assert card("run", "--who", "call", "--name", "x", "--limit", "1m", "--free-after", "--shares", "alpha", "--", "true") == 2
    assert "--free-after is not for a job that shares its service" in capfd.readouterr().err
    (card.folder / "card.conf").write_text("OWNER=ana\n", encoding="utf-8")
    assert card("run", "--who", "call", "--name", "x", "--limit", "1m", "--free-after", "--", "true") == 121
    assert "card.conf has no SERVICES folder" in capfd.readouterr().err and card.did() == []


@WAITING
def test_a_dry_run_and_status_name_it(card, stand_in_process, capfd):
    assert card.run("--free-after", "--dry-run") == 0
    assert "(limit 1m, cannot be stopped, the card is cleared after it)" in capfd.readouterr().out
    write_state(card.folder, jobs=[{**other_job(1, stand_in_process), "free_after": True}])
    card("status")
    assert "cannot be stopped, the card is cleared after it: make video" in capfd.readouterr().out
