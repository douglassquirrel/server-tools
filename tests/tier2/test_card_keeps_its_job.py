"""Tier 2: card run stays with its job to the end, and its job with it (gardener's reading of 7be9521, 27 December 2026, C M1, M2, M3, M5 and I4; PLAN.md, Settled 329). A full disk, one look at the queue that failed, a clock that somebody set and two keys at the keyboard each ended card, or the job, and mostly left the
job running with the card given to the next. The clock is the fake one: `set_by` sets the wall's alone."""
import errno
import json
import os
import signal
import subprocess
import sys
import time

import pytest
from conftest import START, card_main, read_state
from test_card_outlives import CARD, soon, start_run, until_flag

from servertools import cardbase, cardjobs, cardloaded, cardstate


def run(clock, folder, *command, limit="1h", more=()):
    return card_main(clock, "--dir", str(folder), "run", "--name", "take", "--who", "lab", "--limit", limit, *more, "--", *command)


# M1: a full disk

class Full:
    """The kept output on a disk with room for so many bytes more: a write that does not fit goes in part, as the kernel does it, and the next fails."""

    def __init__(self, room):
        self.room, self.held = room, b""

    def write(self, data):
        if not self.room:
            raise OSError(errno.ENOSPC, "No space left on device")
        taken = bytes(data[:self.room])
        self.room, self.held = self.room - len(taken), self.held + taken
        return len(taken)

    def __enter__(self):
        return self

    def __exit__(self, *_why):
        return None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("room", [0, 3, 40])
def test_a_job_that_fills_the_disk_with_its_output_runs_on_to_its_end(clock, folder, monkeypatch, capfd, room):
    clock.real_wait = 5
    full = Full(room)
    monkeypatch.setattr(cardstate.Folder, "open_output", lambda *_args: full)
    assert run(clock, folder, "sh", "-c", "for i in 1 2 3; do echo line $i; sleep 0.05; done; echo last >&2; exit 0") == 0
    out, err = capfd.readouterr()
    assert out == "line 1\nline 2\nline 3\n" and "last\n" in err and len(full.held) == room
    assert err.count("card: what the job says is kept no further, as the queue's disk cannot be written (No space left on device): it goes on, and here all of it is shown\n") == 1
    assert "card: job 1 ended with exit 0 after " in err


# M2: a look at the queue that failed

def failing(monkeypatch, clock, seconds, error):
    """For so many seconds from the third of the job on, each look at the state fails."""
    load = cardstate.Folder.load

    def looked(self):
        if START + 3 <= clock.time < START + 3 + seconds:
            raise error
        return load(self)
    monkeypatch.setattr(cardstate.Folder, "load", looked)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("error", [cardbase.CardError("card: cannot read state.json", 131), OSError(errno.EMFILE, "Too many open files")])
def test_a_look_at_the_queue_that_fails_is_said_once_and_the_job_goes_on(clock, folder, monkeypatch, capsys, error):
    failing(monkeypatch, clock, 20, error)
    assert run(clock, folder, "sh", "-c", "sleep 0.4; exit 3") == 3
    err = capsys.readouterr().err
    assert err.count("card: job 1 goes on, with its limit, though the queue cannot be looked at just now (") == 1
    assert [(one["id"], one["exit"]) for one in read_state(folder)["ended"]] == [(1, 3)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_its_limit_is_kept_without_the_queue(clock, folder, monkeypatch):
    failing(monkeypatch, clock, 60, OSError(errno.EIO, "Input/output error"))
    assert run(clock, folder, "sleep", "30", limit="30s") == 122
    assert clock.time - START < 60


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_card_stop_is_heard_once_the_queue_can_be_looked_at_again(clock, folder, monkeypatch):
    failing(monkeypatch, clock, 10, OSError(errno.EIO, "Input/output error"))
    clock.at(14, lambda: cardjobs.ask_stop(cardstate.Folder(folder), 1, clock.now()))
    assert run(clock, folder, "sleep", "30") == 128


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_whatever_else_ends_the_watching_ends_the_job_first(clock, folder, monkeypatch, tmp_path):
    def broken(*_args):
        raise ZeroDivisionError("a fault of our own")
    monkeypatch.setattr(cardjobs, "gives_way_to", broken)
    number = tmp_path / "number"
    with pytest.raises(ZeroDivisionError):
        run(clock, folder, "sh", "-c", f"echo $$ > '{number}'; exec sleep 30")
    with pytest.raises(ProcessLookupError):
        os.kill(int(number.read_text(encoding="utf-8")), 0)


# M3: somebody sets the clock

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("hours", [3, -3])
def test_a_job_ends_at_its_limit_by_the_time_that_went_by(clock, folder, hours):
    clock.at(5, lambda: setattr(clock, "set_by", hours * 3600))
    assert run(clock, folder, "sleep", "30", limit="10m") == 122
    assert 600 <= clock.time - START < 660


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("hours", [3, -3])
def test_a_job_that_is_asked_to_stop_has_its_time_for_it(clock, folder, capsys, hours):
    """With the clock set forward it was killed at once, with no time to save; set back, it kept the card."""
    clock.at(5, lambda: cardjobs.ask_stop(cardstate.Folder(folder), 1, clock.now()))
    clock.at(8, lambda: setattr(clock, "set_by", hours * 3600))
    assert run(clock, folder, "sh", "-c", "trap '' TERM; while :; do sleep 0.01; done") == 128
    assert "did not stop within" in capsys.readouterr().err
    assert 60 <= clock.time - START < 90


BOOT, OTHER = "5b3c", "77aa"


def loaded(folder, monkeypatch, info, uptime=100.0, boot=BOOT):
    monkeypatch.setattr(cardstate, "machine_uptime", lambda path=None: uptime)
    monkeypatch.setattr(cardstate, "boot_id", lambda path=None: boot)
    (folder / "state.json").write_text(json.dumps({"next": 1, "jobs": [], "reservation": None, "ended": [], "loaded": {"talk": info}}), encoding="utf-8")
    return cardstate.looking(cardstate.Folder(folder), START)["loaded"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_service_is_known_by_the_start_of_the_machine_not_by_its_clock(folder, monkeypatch):
    """The clock was set forward: by the wall's time it was loaded before the last start."""
    assert loaded(folder, monkeypatch, {"since": START - 9000, "job": 1, "boot": BOOT}) != {}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_of_another_start_is_gone_whatever_the_clock_says(folder, monkeypatch):
    assert loaded(folder, monkeypatch, {"since": START - 5, "job": 1, "boot": OTHER}) == {}


@pytest.mark.parametrize("since, there", [(START - 5, True), (START - 9000, False)])
def test_one_that_an_older_card_loaded_goes_by_the_uptime_as_before(folder, monkeypatch, since, there):
    assert (loaded(folder, monkeypatch, {"since": since, "job": 1}) != {}) == there


# M5: two keys at the keyboard

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_backslash_stops_the_job_as_ctrl_c_does(folder, tmp_path):
    caller = start_run(folder, *until_flag(tmp_path / "never", "echo done"))
    soon(lambda: any(job["state"] == "running" for job in cardstate.Folder(folder).load()["jobs"]))
    os.kill(caller.pid, signal.SIGQUIT)
    assert caller.wait(timeout=30) == 124
    assert [one["how"] for one in read_state(folder)["ended"]] == ["card stopped"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_z_does_nothing_to_card(folder, tmp_path):
    flag = tmp_path / "go"
    caller = subprocess.Popen([sys.executable, CARD, "--dir", str(folder), "run", "--name", "take", "--who", "film", "--limit", "1m", "--", *until_flag(flag, "exit 5")], stderr=subprocess.DEVNULL,
                              preexec_fn=lambda: os.setpgid(0, 0))          # a group of its own in our session, as a shell makes it: in a session of its own the kernel passes over the signal
    soon(lambda: any(job["state"] == "running" for job in cardstate.Folder(folder).load()["jobs"]))
    os.kill(caller.pid, signal.SIGTSTP)
    time.sleep(0.3)
    said = subprocess.run(["ps", "-o", "stat=", "-p", str(caller.pid)], capture_output=True, text=True, check=True).stdout
    if said.startswith("T"):
        os.killpg(caller.pid, signal.SIGKILL)
        caller.wait()
    assert not said.startswith("T")
    flag.touch()
    assert caller.wait(timeout=30) == 5


# I4: a job that will not wait is not passed over

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_with_no_wait_is_never_passed_over(folder, clock):
    def job(number, uses, **more):
        return {"id": number, "who": f"p{number}", "limit": 60, "added": START, "state": "waiting", "requeued": False, "stoppable": True, "uses": uses, "keeps": [], **more}
    conf = cardstate.Folder(folder).conf
    first, other = job(1, ["films"]), job(2, ["talk"])
    state = {"next": 3, "jobs": [first, other], "reservation": None, "ended": [], "loaded": {"talk": {"since": START, "job": None}}}
    assert cardloaded.goes_first([first, other], state, conf, START) is other
    assert cardloaded.goes_first([dict(first, no_wait=True), other], state, conf, START) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_job_keeps_that_it_will_not_wait(clock, folder, tmp_path):
    kept = tmp_path / "kept.json"
    assert run(clock, folder, "cp", str(folder / "state.json"), str(kept), more=["--no-wait"]) == 0
    assert [job.get("no_wait") for job in json.loads(kept.read_text(encoding="utf-8"))["jobs"]] == [True]
