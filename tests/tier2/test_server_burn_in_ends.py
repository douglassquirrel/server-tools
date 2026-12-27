"""Tier 2: what accept's burn-in still lost or did needlessly (gardener's reading of 87f6c41, 26 December 2026, 22:26Z, its improvements 2 to 5 and its third small one; PLAN.md, Settled 313): a group's number that may be another's by then, programs that cannot be
started, a report that a stop by hand left unwritten, a blank disk that is not the one that was looked at any more, and a card that is asked though its load has ended. The machine is that of test_server_burn_in.py."""
import errno
import os
import signal
import threading
import time

import pytest
from test_server_burn_in import blank, box, burn_in, has, said, scratch  # noqa: F401
from test_server_burn_in_stops import LOAD, busy  # noqa: F401

from servertools import serverburnin, serverburnload, serverplace, serverprograms

DISK = "/dev/nvme1n1"


@pytest.fixture
def cannot_start(monkeypatch):
    """Has these programs fail to start from now on, as from a disk that answers with errors."""
    names = set()
    real = serverprograms.subprocess.Popen

    def popen(argv, **more):
        if os.path.basename(argv[0]) in names:
            raise OSError(errno.EIO, "Input/output error")
        return real(argv, **more)
    monkeypatch.setattr(serverprograms.subprocess, "Popen", popen)
    return names.add


# A group's number is its own only while something of the group is left

def test_a_group_that_is_gone_gets_no_signal_any_more(busy, scratch, monkeypatch):  # noqa: F811
    """fio fails early in `all`, and is stopped only when the card is through: by then its number may be another program's."""
    gone, late = set(), []
    real = os.killpg

    def killpg(number, what):
        if number in gone:
            late.append((number, what))
        try:
            real(number, what)
        except (ProcessLookupError, PermissionError):
            gone.add(number)
            raise
    monkeypatch.setattr(serverburnload.os, "killpg", killpg)
    busy.holds_memory()
    busy.put("fio.code", "1")
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    assert gone and late == []


def test_a_group_that_ends_after_its_first_program_is_seen_to_be_gone_at_the_next_look(monkeypatch):
    load = serverburnload.Load(["sh", "-c", "sleep 0.4 & exit 1"], None, 60)
    load.start()
    load.child.wait(10)
    load.end("failed")
    load.look_behind()
    assert not load.gone
    end = time.monotonic() + 10
    while not load.gone and time.monotonic() < end:
        time.sleep(0.05)
        load.look_behind()
    asked = []
    monkeypatch.setattr(serverburnload.os, "killpg", lambda *what: asked.append(what))
    load.stop()
    assert (load.gone, asked, load.left) == (True, [], [])


# A program that cannot be started is a finding, not a traceback

def test_a_removal_that_cannot_be_started_is_said(box, scratch, cannot_start, capfd):  # noqa: F811
    cannot_start("rm")
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    lines, err = said(capfd)
    assert f"NOT OK: the scratch file of the disk test: {scratch}/server-tools-burn-in cannot be removed: rm cannot be started: Input/output error (expected to be removed)" in lines
    assert err == "" and lines[-1].startswith("burn-in disks NOT passed: ")


def test_a_pass_that_cannot_be_started_is_a_failed_test_and_the_others_go_on(busy, scratch, cannot_start, capfd):  # noqa: F811
    busy.holds_memory()
    busy.clock.at(20, lambda: cannot_start("fio"))
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    lines, err = said(capfd)
    assert f"NOT OK: the disk test of {scratch}: fio cannot be started: Input/output error (expected no errors for 1m)" in lines
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines and err == ""


def test_a_load_that_cannot_be_started_at_all_is_a_failed_test(box, scratch, cannot_start, capfd):  # noqa: F811
    cannot_start("fio")
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    lines, err = said(capfd)
    assert f"NOT OK: the disk test of {scratch}: fio cannot be started: Input/output error (expected no errors for 20s)" in lines and err == ""


def test_an_nvidia_smi_that_cannot_be_started_counts_as_silent(busy, cannot_start, capfd):  # noqa: F811
    busy.clock.at(20, lambda: cannot_start("nvidia-smi"))
    assert burn_in("card", *LOAD, "--time", "1h") == 236
    lines, err = said(capfd)
    assert has(lines, "NOT OK: the card's load: stopped after #s: the card no longer answers nvidia-smi (expected to run for 1h)") and err == ""


def test_a_disk_that_hangs_is_not_waited_for_when_its_health_is_asked(box, scratch, monkeypatch, capfd):  # noqa: F811
    monkeypatch.setattr(serverburnin, "HEALTH_WITHIN", 0.3, raising=False)
    box.clock.at(10, lambda: box.put("smartctl.lasts"))
    started = time.monotonic()
    ends_the_stand_in = threading.Timer(5, lambda: box.put("smartctl.stop"))
    ends_the_stand_in.start()
    try:
        assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    finally:
        ends_the_stand_in.cancel()
    assert "NOT OK: the health of nvme0n1 afterwards: it no longer answers smartctl (expected passed, no new media errors)" in said(capfd)[0]
    assert time.monotonic() - started < 5


# What was seen is written down after a stop by hand too

def report_of(folder):
    [path] = folder.iterdir()
    return path.read_text(encoding="utf-8").splitlines()


def test_a_stop_by_hand_writes_the_report_too(box, scratch, tmp_path, capfd):  # noqa: F811
    box.lasts("fio", until=100000)

    def stop():
        raise KeyboardInterrupt
    box.clock.at(10, stop)
    assert burn_in("disks", "--scratch", scratch, "--time", "60s", "--out", tmp_path / "stick") == 236
    lines, err = said(capfd)
    assert err == "server-setup: here: accept: burn-in disks: stopped by hand: nothing was judged\n"
    assert report_of(tmp_path / "stick") == ["server-setup burn-in disks: here, 2027-01-15T08:00:00Z", "burn-in disks: 1m", "burn-in disks: stopped by hand: nothing was judged"]
    assert lines[-1].startswith("the report is in ")


def test_a_closed_window_leaves_the_report_with_what_stays_behind(busy, scratch, tmp_path, monkeypatch):  # noqa: F811
    """Nothing can be said any more: the file is all that is left."""
    from test_server_burn_in_stops import APPS
    busy.put(APPS, "")
    busy.clock.at(20, lambda: busy.put(APPS, "4711, /opt/lab/burn\n"))

    def closed():
        def gone(*_):
            raise OSError(errno.EIO, "Input/output error")
        monkeypatch.setattr(serverplace.Place, "say", gone)
        monkeypatch.setattr(serverplace.Place, "fail", gone)
        os.kill(os.getpid(), signal.SIGHUP)
    busy.clock.at(30, closed)
    assert burn_in("card", *LOAD, "--time", "60s", "--out", tmp_path / "stick") == 236
    report = report_of(tmp_path / "stick")
    assert any(line.startswith("NOT OK: what the load left on the card: still there: 4711 /opt/lab/burn: ") for line in report)
    assert report[-1] == "burn-in card: stopped by hand: nothing was judged"


def test_a_stop_at_the_question_writes_no_report(box, tmp_path, monkeypatch, capfd):  # noqa: F811
    blank(box)

    def ctrl_c(_words):
        raise KeyboardInterrupt
    monkeypatch.setattr(serverburnin, "ask", ctrl_c)
    assert burn_in("disks", "--blank-disk", DISK, "--time", "20s", "--out", tmp_path / "stick") == 236
    assert list((tmp_path / "stick").iterdir()) == [] and box.calls("fio") == []


# A blank disk is looked at again right before it is written over

def writes(box):  # noqa: F811
    return [call for call in box.args("fio") if f"--filename={DISK}" in call]


def test_a_disk_that_is_not_blank_any_more_when_its_turn_comes_is_not_written(box, scratch, capfd):  # noqa: F811
    """With two disks the second is first written an hour after it was looked at."""
    blank(box)
    box.typed = ["nvme1n1"]
    box.clock.at(10, lambda: box.put("lsblk.-nr.out", "nvme1n1 disk  ext4 \n"))
    assert burn_in("disks", "--scratch", scratch, "--blank-disk", DISK, "--time", "20s") == 236
    assert f"NOT OK: the disk test of {DISK}: not started: it is not blank any more: it holds ext4 (expected no errors for 20s)" in said(capfd)[0]
    assert writes(box) == []


@pytest.mark.parametrize("number", ["8\n", None])
def test_another_disk_under_the_same_name_is_not_written(box, capfd, number):  # noqa: F811
    """The kernel gives each disk that comes a number of its own, and the same disk a new one when it comes again."""
    blank(box)
    box.typed = ["nvme1n1"]
    seen = []

    def changed():
        path = box.root / "sys/block/nvme1n1/diskseq"
        path.write_text(number, encoding="utf-8") if number else path.unlink()
        seen.append(len(writes(box)))
    box.clock.at(10, changed)
    assert burn_in("disks", "--blank-disk", DISK, "--time", "60s") == 236
    assert has(said(capfd)[0], f"NOT OK: the disk test of {DISK}: stopped before pass #: it is not the disk that was looked at any more: that one was taken out, if only for a moment (expected no errors for 1m)")
    assert len(writes(box)) == seen[0] > 0


def test_a_disk_that_the_kernel_does_not_number_is_refused_without_asking(box, capfd):  # noqa: F811
    blank(box)
    (box.root / "sys/block/nvme1n1/diskseq").unlink()
    box.typed = ["nvme1n1"]
    assert burn_in("disks", "--blank-disk", DISK, "--time", "20s") == 237
    assert said(capfd)[1] == (f"server-setup: here: accept: {DISK} is not written over: this kernel gives its disks no numbers (/sys/block/nvme1n1/diskseq), so another disk that "
                              "took its place would not be noticed; nothing was started\n")
    assert (box.asked, box.calls("fio")) == ([], [])


# The card once its load has ended

def test_a_card_whose_load_has_ended_is_not_asked_any_more(busy, scratch):  # noqa: F811
    """Each nvidia-smi that a card which fell off the bus holds would stay behind: some 200 in an hour."""
    busy.lasts("stress-ng", until=600)
    busy.clock.at(20, lambda: busy.put("nvidia-smi.out", ""))
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "10m") == 236
    assert busy.clock.now() - 1_800_000_000.0 >= 600
    assert len(busy.calls("nvidia-smi")) < 20


# A stop that comes while a program is being started (seen on a real machine, 27 December 2026)

@pytest.fixture
def stopped_in_a_start(monkeypatch):
    """Has a closed window come while this program is being started: it runs already, and nobody has its number yet. The numbers of those that were started so."""
    started = []
    real = serverprograms.subprocess.Popen

    def arm(name, at=1):
        calls = []

        def popen(argv, **more):
            child = real(argv, **more)
            if argv[-1] == name or os.path.basename(argv[0]) == name:
                calls.append(name)
                if len(calls) == at:
                    started.append(child)
                    os.kill(os.getpid(), signal.SIGHUP)
                    time.sleep(0.01)          # the handler runs here at the latest
            return child
        monkeypatch.setattr(serverprograms.subprocess, "Popen", popen)
        return started
    yield arm
    for child in started:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("at", [1, 2])
def test_a_stop_while_a_pass_is_started_ends_that_pass_too(box, scratch, stopped_in_a_start, capfd, at):  # noqa: F811
    """Else that fio would write the scratch file anew after it was removed."""
    if at == 1:
        box.lasts("fio", until=100000)
    else:
        box.clock.at(1, lambda: box.lasts("fio", until=100000))
    started = stopped_in_a_start("fio", at)
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    assert said(capfd)[1].endswith("stopped by hand: nothing was judged\n")
    assert len(started) == 1 and started[0].poll() is not None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_while_the_cards_load_is_started_ends_it(busy, stopped_in_a_start, capfd):  # noqa: F811
    """Else the card would be under load for all of its time with nobody watching its heat."""
    started = stopped_in_a_start("card-load")
    assert burn_in("card", *LOAD, "--time", "60s") == 236
    assert said(capfd)[1].endswith("stopped by hand: nothing was judged\n")
    assert len(started) == 1 and started[0].poll() is not None


def test_a_program_that_is_started_hears_every_signal(box):  # noqa: F811
    """A stop is put off by us alone: with the signal blocked the program would not hear our TERM either."""
    load = serverburnload.Load(["/usr/bin/python3", "-c", "import signal; print(sorted(signal.pthread_sigmask(signal.SIG_BLOCK, [])), signal.getsignal(signal.SIGTERM) == signal.SIG_DFL)"], None, 60)
    load.start()
    load.child.wait(20)
    assert load.said() == "[] True\n"
    load.stop()
