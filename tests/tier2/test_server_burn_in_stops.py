"""Tier 2: accept's burn-in ends the card's load whatever else fails, and looks whether the card is free afterwards (gardener's reading of 96f943e, 26 December 2026, mends 2 to 4; PLAN.md, Settled 308): a failing disk, a load that starts something apart from
itself and an nvidia-smi that hangs are what such a test meets. The machine is that of test_server_burn_in.py; its nvidia-smi says what is on the card where NAME.--query-compute-apps.out is there."""
import os
import subprocess
import threading

import pytest
from conftest import STUBS
from test_server_burn_in import box, burn_in, has, said, scratch  # noqa: F401

from servertools import serverburnin, serverburnload

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
LOAD = ("--card-load", "card-load", "--card-load-as", "root")
APPS = "nvidia-smi.--query-compute-apps.out"


@pytest.fixture
def busy(box, monkeypatch):  # noqa: F811
    """A card's load that goes on until it is stopped, with short waits after it."""
    box.lasts("card-load", until=100000)
    monkeypatch.setattr(serverburnload, "CARD_FREE", 0.2, raising=False)
    return box


@pytest.fixture
def read_only(box, monkeypatch):  # noqa: F811
    """The disk of the scratch folder turns read-only: nothing can be removed from it."""
    monkeypatch.setenv("PATH", f"{STUBS / 'burnin-rm'}:{os.environ['PATH']}")
    box.put("rm.code", "1")
    box.put("rm.err", "rm: cannot remove 'x': Read-only file system\n")


# The scratch file (mend 2)

@WAITING
def test_a_scratch_file_that_cannot_be_removed_keeps_no_load_going_and_is_said(busy, scratch, read_only, capfd):  # noqa: F811
    busy.holds_memory()
    busy.put("fio.code", "1")
    busy.put("fio.err", "fio: io_u error on file: Read-only file system\n")
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    lines, err = said(capfd)
    assert (busy.programs / "card-load.stopped").exists() and err == ""
    assert f"NOT OK: the scratch file of the disk test: {scratch}/server-tools-burn-in cannot be removed: Read-only file system (expected to be removed)" in lines
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines


@WAITING
def test_stopped_by_hand_a_scratch_file_that_stays_is_said_too(busy, scratch, read_only, capfd):  # noqa: F811
    busy.holds_memory()
    busy.lasts("fio", until=100000)

    def stop():
        raise KeyboardInterrupt
    busy.clock.at(10, stop)
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    lines, err = said(capfd)
    assert (busy.programs / "card-load.stopped").exists() and err == "server-setup: here: accept: burn-in all: stopped by hand: nothing was judged\n"
    assert any(line.startswith("NOT OK: the scratch file of the disk test: ") for line in lines)


@pytest.mark.parametrize("failure", [OSError(5, "Input/output error"), KeyboardInterrupt()])
def test_every_load_is_stopped_whatever_stopping_another_brings(failure):
    """The first is a failure of its own; the second, Ctrl-C just then, comes once: the load that it broke in on is stopped too."""
    stopped = []

    class Load:
        def __init__(self, name, fails=False):
            self.name, self.fails = name, fails

        def stop(self):
            fails, self.fails = self.fails, False
            if fails:
                raise failure
            stopped.append(self.name)
    with pytest.raises(type(failure)):
        serverburnin.stop_all([Load("memory"), Load("disk", fails=True), Load("card")])
    assert stopped == (["memory", "disk", "card"] if isinstance(failure, KeyboardInterrupt) else ["memory", "card"])


def test_the_card_is_stopped_first(busy, scratch, monkeypatch):  # noqa: F811
    """A disk that hangs keeps its program for as long as the kernel likes."""
    order = []
    real = serverburnload.Load.stop

    def stop(self):
        if self.child is not None:
            order.append(type(self).__name__)
        real(self)
    monkeypatch.setattr(serverburnload.Load, "stop", stop)
    busy.lasts("stress-ng", until=100000)
    busy.lasts("fio", until=100000)

    def ctrl_c():
        raise KeyboardInterrupt
    busy.clock.at(10, ctrl_c)
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    assert order == ["Card", "Memory", "Disk"]


@WAITING
def test_a_program_that_the_kernel_does_not_let_go_is_said_and_not_waited_for(monkeypatch):
    monkeypatch.setattr(serverburnload, "STOP_WAIT", 0.1)
    monkeypatch.setattr(serverburnload, "GONE_WITHIN", 0.1, raising=False)
    load = serverburnload.Card("sleep 41", 60)
    load.start()
    child = load.child

    class Stuck:
        pid, returncode = child.pid, None

        def poll(self):
            return None

        def wait(self, timeout):
            raise subprocess.TimeoutExpired("sleep", timeout)
    load.child = Stuck()
    monkeypatch.setattr(serverburnload.os, "killpg", lambda *_: None)
    try:
        load.stop()
        [check] = load.left
        assert (check.looked, check.found, check.verdict) == ("the card's load once it was stopped", f"something of it does not end, though it was killed (process group {child.pid})", "not ok")
    finally:
        os.kill(child.pid, 9)
        child.wait()


# An nvidia-smi that hangs (mend 3)

@WAITING
def test_an_nvidia_smi_that_hangs_counts_as_silent_and_the_load_is_stopped(busy, monkeypatch, capfd):
    monkeypatch.setattr(serverburnin, "CARD_ANSWERS_WITHIN", 0.3)
    busy.clock.at(20, lambda: busy.put("nvidia-smi.lasts"))
    assert burn_in("card", *LOAD, "--time", "1h") == 236
    lines, _ = said(capfd)
    assert has(lines, "NOT OK: the card's load: stopped after #s: the card no longer answers nvidia-smi (expected to run for 1h)")
    assert "NOT OK: what the load left on the card: the card no longer answers nvidia-smi (expected nothing that was not there before)" in lines
    assert (busy.programs / "card-load.stopped").exists() and busy.clock.now() - 1_800_000_000.0 < 90


def test_a_program_that_does_not_answer_in_time_is_ended_and_no_answer(busy):
    from servertools.serverprograms import Programs
    busy.put("nvidia-smi.lasts")
    assert Programs().read("nvidia-smi", "-L", within=0.3) is None
    (busy.programs / "nvidia-smi.lasts").unlink()
    assert Programs().read("nvidia-smi", "-L", within=5).stdout == "590.00, 71, 600.00, 14\n"


# What is left on the card (mend 4)

def test_what_the_load_started_apart_from_itself_is_named_where_it_stays_on_the_card(busy, capfd):
    busy.put(APPS, "11, /usr/bin/other\n")
    busy.clock.at(30, lambda: busy.put(APPS, "11, /usr/bin/other\n4711, /opt/lab/burn it.bin\n"))
    assert burn_in("card", *LOAD, "--time", "60s") == 236
    lines, _ = said(capfd)
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines
    assert "NOT OK: what the load left on the card: still there: 4711 /opt/lab/burn it.bin: it was not killed, as it may be another's (expected nothing that was not there before)" in lines
    assert lines[-1].startswith("burn-in card NOT passed")


def test_the_same_after_a_stop_by_hand(busy, capfd):
    def stop():
        raise KeyboardInterrupt
    busy.put(APPS, "")
    busy.clock.at(20, lambda: busy.put(APPS, "4711, [Not Found]\n"))
    busy.clock.at(30, stop)
    assert burn_in("card", *LOAD, "--time", "60s") == 236
    lines, err = said(capfd)
    assert any(line.startswith("NOT OK: what the load left on the card: still there: 4711 [Not Found]: ") for line in lines) and err.endswith("stopped by hand: nothing was judged\n")


def test_a_program_that_leaves_the_card_a_moment_later_is_no_fault(busy, monkeypatch, capfd):
    monkeypatch.setattr(serverburnload, "CARD_FREE", 5, raising=False)
    busy.put(APPS, "")
    busy.clock.at(20, lambda: busy.put(APPS, "4711, /opt/lab/burn\n"))
    sleep = serverburnload.time.sleep

    def and_gone(seconds):
        if (busy.programs / "card-load.stopped").exists():
            busy.put(APPS, "")
        sleep(seconds)
    monkeypatch.setattr(serverburnload.time, "sleep", and_gone)
    assert burn_in("card", *LOAD, "--time", "60s") == 0
    assert not any("left on the card" in line for line in said(capfd)[0])


# The card first, and nobody waited for while it is under load (gardener's reading of 8884489, 26 December 2026; Settled 309)



@WAITING
@pytest.mark.parametrize("code", ["0", "1"])
def test_while_the_card_is_under_load_no_other_load_is_waited_for(busy, scratch, monkeypatch, code):  # noqa: F811
    """A disk that hangs holds its program for as long as the kernel likes, and nobody would look at the card's heat meanwhile."""
    seen = []
    real = serverburnload.Disk.stop

    def stop(self):
        seen.append((busy.programs / "card-load.stopped").exists())
        real(self)
    monkeypatch.setattr(serverburnload.Disk, "stop", stop)
    busy.holds_memory()
    busy.put("fio.code", code)
    burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s")
    assert seen and all(seen)


@WAITING
def test_a_removal_that_hangs_is_not_waited_for(busy, scratch, monkeypatch, capfd):  # noqa: F811
    """It is a program of its own: our own process would be held, and Ctrl-C not reach it."""
    monkeypatch.setenv("PATH", f"{STUBS / 'burnin-rm'}:{os.environ['PATH']}")
    monkeypatch.setattr(serverburnload, "REMOVED_WITHIN", 0.3)
    busy.put("rm.lasts")
    busy.lasts("fio", until=100000)
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    assert any(line.startswith(f"NOT OK: the scratch file of the disk test: {scratch}/server-tools-burn-in cannot be removed: no answer within ") for line in said(capfd)[0])


@WAITING
def test_a_sensor_that_hangs_keeps_nobody_from_the_card(busy, monkeypatch):
    """A disk's own sensor asks the disk."""
    asked, held = [], threading.Event()
    monkeypatch.setattr(serverburnin, "SENSORS_WITHIN", 0.05, raising=False)
    monkeypatch.setattr(serverburnin.serversensors, "temperatures", lambda _root: asked.append(1) or held.wait(0.6) or {})
    try:
        assert burn_in("card", *LOAD, "--time", "60s") == 0
    finally:
        held.set()
    assert len(asked) < 5 < len(busy.calls("nvidia-smi"))


@WAITING
def test_a_held_program_is_said_also_where_it_is_not_the_first_of_its_group(monkeypatch):
    """fio does its work in a process that it starts."""
    monkeypatch.setattr(serverburnload, "STOP_WAIT", 0.1)
    monkeypatch.setattr(serverburnload.os, "killpg", lambda *_: None)
    load = serverburnload.Card("true", 60)
    load.start()
    number = load.child.pid
    load.stop()
    [check] = load.left
    assert (check.looked, check.found, check.verdict) == ("the card's load once it was stopped", f"something of it does not end, though it was killed (process group {number})", "not ok")


@WAITING
def test_a_card_that_stops_answering_as_its_load_is_stopped_does_not_pass(busy, monkeypatch, capfd):
    monkeypatch.setattr(serverburnin, "CARD_ANSWERS_WITHIN", 0.3)
    real = serverburnload.Load.stop

    def stop(self):
        real(self)
        busy.put("nvidia-smi.lasts")
    monkeypatch.setattr(serverburnload.Load, "stop", stop)
    assert burn_in("card", *LOAD, "--time", "60s") == 236
    lines, _ = said(capfd)
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines
    assert "NOT OK: what the load left on the card: the card no longer answers nvidia-smi (expected nothing that was not there before)" in lines


@WAITING
def test_an_answer_about_the_programs_that_cannot_be_read_is_no_answer(busy, capfd):
    busy.put(APPS, "Unable to determine the device handle\n")
    assert burn_in("card", *LOAD, "--time", "60s") == 0
    assert "to note: what the load left on the card: not looked at: nvidia-smi does not say" in said(capfd)[0]


@WAITING
def test_a_card_that_no_longer_says_its_temperature_is_not_left_under_load(busy, capfd):
    busy.clock.at(20, lambda: busy.put("nvidia-smi.out", "[Unknown Error], [Unknown Error], [Unknown Error], [Unknown Error]\n"))
    assert burn_in("card", *LOAD, "--time", "1h") == 236
    assert has(said(capfd)[0], "NOT OK: the card's load: stopped after #s: the card no longer answers nvidia-smi (expected to run for 1h)")


@WAITING
def test_a_second_ctrl_c_does_not_reach_the_programs_that_only_look(busy, monkeypatch):
    from servertools import serverprograms
    groups = []
    real = serverprograms.subprocess.Popen
    monkeypatch.setattr(serverprograms.subprocess, "Popen", lambda argv, **more: groups.append(more.get("start_new_session")) or real(argv, **more))
    assert serverprograms.Programs().read("nvidia-smi", "-L").returncode == 0 and groups == [True]
