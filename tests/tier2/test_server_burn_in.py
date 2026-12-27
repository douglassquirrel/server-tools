"""Tier 2: server-setup accept --burn-in, the long part of a new machine's acceptance (qiang's Request 02, check 7; Settled 147, open question 94;
PLAN.md "server-setup accept --burn-in"): memory, disks and the card under load, at the box only, judged by what was really held, written and
drawn and not by a program's exit code alone. Every program is a stand-in (tests/stubs/burnin); time is a fake clock's."""
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
from conftest import STUBS, FakeClock

from servertools import serversetup

ME = pwd.getpwuid(os.getuid()).pw_name
HEALTHY = json.dumps({"smart_status": {"passed": True}, "nvme_smart_health_information_log": {"media_errors": 0}, "power_on_time": {"hours": 3}})
XID = "2027-01-15T08:00:30+0000 box kernel: NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.\n"


class Box:
    """The machine under test: its programs' answers and calls, its /proc and /sys, and what is typed at it."""

    def __init__(self, root, clock, monkeypatch):
        self.programs, self.root, self.clock = root / "programs", root / "root", clock
        self.programs.mkdir()
        (self.root / "proc/self").mkdir(parents=True)
        (self.root / "proc/self/mountinfo").write_text("20 1 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw\n", encoding="utf-8")
        self.memory(100000)
        self.typed = []
        self.asked = []
        monkeypatch.setenv("BURNIN_TEST_DIR", str(self.programs))
        monkeypatch.setenv("PATH", f"{STUBS / 'burnin'}:/usr/bin:/bin")
        monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr("servertools.cardapart.SETPRIV", str(STUBS / "setpriv" / "setpriv"))
        monkeypatch.setattr("servertools.cardowner.environment", lambda _account: None)          # the test's own
        monkeypatch.setattr(os, "cpu_count", lambda: 8)
        monkeypatch.setattr(clock, "wait_for", self.wait_for)
        self.put("lsblk.out", "nvme0n1 disk\nnvme1n1 disk\nsr0 rom\n")
        self.put("smartctl.out", HEALTHY)
        self.put("nvidia-smi.out", "590.00, 71, 600.00, 14\n")
        self.put("nvidia-smi.--query-compute-apps.out")

    def put(self, name, text=""):
        (self.programs / name).write_text(text, encoding="utf-8")

    def memory(self, mib):
        (self.root / "proc/meminfo").write_text(f"MemTotal: 999999999 kB\nMemAvailable: {mib * 1024} kB\n", encoding="utf-8")

    def wait_for(self, child, seconds):
        """As the fake clock's wait; but a program that ends by itself is really waited for, so that the clock does not outrun it."""
        name = Path(child.args[0]).name
        if (STUBS / "burnin" / name).exists() and not (self.programs / f"{name}.lasts").exists():
            return child.wait(timeout=30)
        return FakeClock.wait_for(self.clock, child, seconds)

    def lasts(self, name, until=60, code=0):
        """This program runs until the clock has gone on so many seconds."""
        self.put(f"{name}.lasts")
        self.put(f"{name}.code", str(code))
        self.clock.at(5, lambda: self.started(name))
        self.clock.at(until, lambda: self.put(f"{name}.stop"))

    def started(self, name):
        """Really wait until the stand-in runs, so that the fake clock does not outrun it."""
        end = time.monotonic() + 10
        while not self.calls(name) and time.monotonic() < end:
            time.sleep(0.002)

    def holds_memory(self, left=10000):
        self.lasts("stress-ng")
        self.clock.at(5, lambda: self.memory(left))

    def calls(self, name):
        path = self.programs / f"{name}.calls"
        if not path.exists():
            return []
        return [call.split("\0")[:-1] for call in path.read_text(encoding="utf-8").split("\036")[:-1]]

    def args(self, name):
        return [call[:-1] for call in self.calls(name)]

    def answer(self, words):
        self.asked.append(words)
        if not self.typed:
            raise EOFError
        return self.typed.pop(0)


@pytest.fixture
def box(tmp_path, clock, monkeypatch):
    from servertools import leakcheck, serverburnin
    found = Box(tmp_path, clock, monkeypatch)
    monkeypatch.setattr(leakcheck, "ROOT", str(found.root))          # whose list of the mounts is asked
    monkeypatch.setattr(serverburnin, "ROOT", found.root)
    monkeypatch.setattr(serverburnin, "CLOCK", clock)
    monkeypatch.setattr(serverburnin, "ask", found.answer)
    return found


@pytest.fixture
def scratch(tmp_path):
    path = tmp_path / "a disk"
    path.mkdir()
    return path


def burn_in(part, *args):
    return serversetup.main(["accept", "--here", "--burn-in", part, *[str(arg) for arg in args]], now=lambda: 1_800_000_000.0)


def said(capfd):
    start = "server-setup: here: accept: "
    out, err = capfd.readouterr()
    return [line[len(start):] for line in out.splitlines() if line.startswith(start)], err


def has(lines, words):
    """Whether a line is these words, # standing for a number."""
    pattern = re.escape(words).replace(re.escape("#"), r"\d+")
    return any(re.fullmatch(pattern, line) for line in lines)


# Memory

def test_memory_is_tested_for_its_time_and_judged_by_what_was_held(box, capfd):
    box.holds_memory()
    assert burn_in("memory", "--time", "60s") == 0
    lines, err = said(capfd)
    assert (lines[0], lines[-1], err) == ("burn-in memory: 1m", "burn-in memory passed: 6 ok, 1 to note", "")
    assert "ok: the memory test: no errors in 1m (expected no errors for 1m)" in lines
    assert "ok: the memory it held: 90000 MiB (expected at least 72000 MiB)" in lines
    assert "ok: a second memory test: no errors in one pass of 4096 MiB (expected no errors)" in lines
    assert box.args("stress-ng") == [["--vm", "8", "--vm-bytes", "90000M", "--vm-keep", "--verify", "--temp-path", tempfile.gettempdir(), "--timeout", "60s"]]
    assert box.args("memtester") == [["4096M", "1"]]


def test_memory_takes_four_hours_unless_told(box, capfd):
    assert burn_in("memory", "--dry-run") == 0
    assert said(capfd)[0][0] == "burn-in memory: 4h"


def test_memory_hardly_held_is_not_a_test(box, capfd):
    box.holds_memory(left=60000)
    assert burn_in("memory", "--time", "60s") == 236
    assert "NOT OK: the memory it held: 40000 MiB (expected at least 72000 MiB)" in said(capfd)[0]


def test_a_memory_fault_is_not_ok_and_ends_the_part(box, capfd):
    box.put("stress-ng.err", "stress-ng: fail: [4242] vm: detected 1 bit error\n")
    box.put("stress-ng.code", "2")
    assert burn_in("memory", "--time", "60s") == 236
    assert has(said(capfd)[0], "NOT OK: the memory test: failed after #s (exit 2): stress-ng: fail: [4242] vm: detected 1 bit error (expected no errors for 1m)")
    assert box.calls("memtester") == []


def test_a_memory_test_that_stops_early_though_it_says_all_is_well_is_not_ok(box, capfd):
    box.lasts("stress-ng", until=20)
    assert burn_in("memory", "--time", "60s") == 236
    assert has(said(capfd)[0], "NOT OK: the memory test: ended by itself after #s (expected no errors for 1m)")


def test_a_memory_test_that_does_not_end_is_stopped(box, capfd):
    box.lasts("stress-ng", until=100000)
    box.clock.at(5, lambda: box.memory(10000))
    assert burn_in("memory", "--time", "60s") == 236
    assert "NOT OK: the memory test: still going 5m after its time, so it was stopped (expected no errors for 1m)" in said(capfd)[0]
    assert (box.programs / "stress-ng.stopped").exists()


def test_the_second_memory_test_failing_is_not_ok(box, capfd):
    box.holds_memory()
    box.put("memtester.code", "4")
    assert burn_in("memory", "--time", "60s") == 236
    assert "NOT OK: a second memory test: failed (exit 4): it said nothing (expected no errors)" in said(capfd)[0]


# The disks

def test_a_disk_is_written_and_read_back_pass_after_pass_in_a_scratch_file(box, scratch, capfd):
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 0
    lines, _ = said(capfd)
    [line] = [line for line in lines if "the disk test" in line]
    assert line.startswith(f"ok: the disk test of {scratch}: ") and line.endswith(
        " written and read back in 1m, no errors (expected no errors for 1m)")
    call = box.args("fio")[0]
    assert (f"--filename={scratch}/server-tools-burn-in" in call, "--verify=crc32c" in call, "--rw=write" in call, "--direct=1" in call) == (
        True, True, True, True)
    assert list(scratch.iterdir()) == []


def test_two_disks_take_their_time_in_turn(box, scratch, tmp_path, capfd):
    box.clock.real_wait = 0           # as on a very busy machine: the programs have not begun when the clock is asked
    other = tmp_path / "other disk"
    other.mkdir()
    assert burn_in("disks", "--scratch", scratch, "--scratch", other, "--time", "20s") == 0
    files = [next(arg for arg in call if arg.startswith("--filename=")) for call in box.args("fio")]
    assert files == sorted(files) and len(set(files)) == 2


def test_a_disk_fault_is_not_ok_and_the_scratch_file_goes(box, scratch, capfd):
    (scratch / "theirs").write_text("kept", encoding="utf-8")
    box.put("fio.2.code", "1")
    box.put("fio.err", "crc32c: verify failed at offset 4194304\n")
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    assert (f"NOT OK: the disk test of {scratch}: failed in pass 2 (exit 1): crc32c: verify failed at offset 4194304 (expected no errors for 1m)"
            in said(capfd)[0])
    assert [path.name for path in scratch.iterdir()] == ["theirs"]


def test_no_pass_finished_is_no_test(box, scratch, capfd):
    box.lasts("fio", until=100000)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    assert f"NOT OK: the disk test of {scratch}: not one pass finished in 20s (expected no errors for 20s)" in said(capfd)[0]
    assert (box.programs / "fio.stopped").exists()


def test_a_scratch_file_there_already_is_never_written_over(box, scratch, capfd):
    (scratch / "server-tools-burn-in").write_text("theirs", encoding="utf-8")
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 237
    assert said(capfd)[1] == (f"server-setup: here: accept: {scratch}/server-tools-burn-in is there already: move it away first; nothing was "
                              "started\n")
    assert (scratch / "server-tools-burn-in").read_text(encoding="utf-8") == "theirs"


def test_a_scratch_folder_that_is_none_is_refused(box, tmp_path, capfd):
    assert burn_in("disks", "--scratch", tmp_path / "none") == 237
    assert said(capfd)[1] == f"server-setup: here: accept: --scratch {tmp_path / 'none'} is not a folder; nothing was started\n"


def test_disks_need_to_be_named(box, capfd):
    assert burn_in("disks") == 2
    assert capfd.readouterr().err == (
        "server-setup: --burn-in disks needs the disks: --scratch FOLDER (a folder on a disk in use), --blank-disk DEVICE (written over) or "
        "--read-disk DEVICE (only read)\n")


def test_a_disk_only_read_is_never_written(box, capfd):
    assert burn_in("disks", "--read-disk", "/dev/nvme1n1", "--time", "20s") == 0
    call = box.args("fio")[0]
    assert ("--readonly" in call, "--rw=read" in call, "--filename=/dev/nvme1n1" in call, any("verify" in arg for arg in call)) == (
        True, True, True, False)
    assert any(line.startswith("ok: the disk test of /dev/nvme1n1: ") and " read in 20s, no errors" in line for line in said(capfd)[0])


# A blank disk is written over only when it is blank, named and confirmed (open question 94)

def blank(box, lsblk="nvme1n1 disk   \n", wipefs=""):
    box.put("lsblk.-nr.out", lsblk)
    box.put("wipefs.out", wipefs)
    disk = box.root / "sys/block/nvme1n1"
    disk.mkdir(parents=True)
    (disk / "diskseq").write_text("7\n", encoding="utf-8")


def test_a_blank_disk_is_written_once_its_name_is_typed(box, capfd):
    blank(box)
    box.typed = ["nvme1n1"]
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 0
    assert box.asked == ["Everything on /dev/nvme1n1 will be written over. It looks blank. Type nvme1n1 to go on: "]
    call = box.args("fio")[0]
    assert ("--filename=/dev/nvme1n1" in call, "--rw=write" in call, "--verify=crc32c" in call) == (True, True, True)


@pytest.mark.parametrize("typed", [[], [""], ["yes"], ["/dev/nvme1n1"], ["nvme0n1"]])
def test_a_blank_disk_not_confirmed_is_not_touched(box, capfd, typed):
    blank(box)
    box.typed = list(typed)
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 237
    assert said(capfd)[1].endswith("accept: not confirmed: /dev/nvme1n1 was not touched; nothing was started\n")
    assert box.calls("fio") == []


@pytest.mark.parametrize("lsblk, wipefs, why", [
    ("nvme1n1 disk  ext4 \n", "", "it holds ext4"), ("nvme1n1 disk   gpt\n", "", "it holds gpt"),
    ("nvme1n1 disk /mnt/x  \n", "", "it is mounted at /mnt/x"), ("nvme1n1 disk   \nnvme1n1p1 part   \n", "", "it has partitions or is in use"),
    ("nvme1n1p1 part   \n", "", "it is not a whole disk"), ("", "", "it is not a disk lsblk knows"),
    ("nvme1n1 disk   \n", "DEVICE OFFSET TYPE\nnvme1n1 0x438 crypto_LUKS\n", "wipefs finds something on it: nvme1n1 0x438 crypto_LUKS")])
def test_a_disk_that_is_not_blank_is_refused_without_asking(box, capfd, lsblk, wipefs, why):
    blank(box, lsblk, wipefs)
    box.typed = ["nvme1n1"]
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 237
    assert said(capfd)[1] == f"server-setup: here: accept: /dev/nvme1n1 is not blank: {why}; nothing was started\n"
    assert (box.asked, box.calls("fio")) == ([], [])


def test_a_disk_whose_blankness_cannot_be_read_is_refused(box, capfd):
    blank(box)
    box.put("wipefs.code", "1")
    box.typed = ["nvme1n1"]
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 237
    assert (box.asked, box.calls("fio")) == ([], [])


@pytest.mark.parametrize("device", ["nvme1n1", "/dev/../etc/passwd", "/dev/nvme1n1 x", "/tmp/file"])
def test_a_device_is_named_by_its_dev_path(box, capfd, device):
    assert burn_in("disks", "--blank-disk", device) == 2
    assert capfd.readouterr().err == f"server-setup: --blank-disk: '{device}' is not a disk's path such as /dev/nvme1n1\n"


# The card, and all together

def test_the_card_is_judged_by_the_power_it_drew(box, capfd):
    box.lasts("card-load", until=100000)
    assert burn_in("card", "--card-load", "card-load --model 'a b'", "--card-load-as", ME, "--time", "60s") == 0
    lines, _ = said(capfd)
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines
    assert "ok: the card's power: at most 590 W (expected at least 480 W, 80% of its 600 W limit)" in lines
    assert "to note: the card's temperature: at most 71 C (its limit is 85 C)" in lines
    assert box.args("card-load") == [["--model", "a b"]]
    assert (box.programs / "card-load.stopped").exists()


@pytest.mark.parametrize("later, why", [
    ("590.00, 80, 600.00, 5", "the card reached 80 C, 5 C below its limit of 85 C"),
    ("590.00, 88, 600.00, -3", "the card reached 88 C, 3 C above its limit of 85 C"),
    ("590.00, 80, 600.00, [N/A]", "the card reached 80 C, and does not say its limit"),
])
def test_a_card_too_near_its_limit_is_spared(box, capfd, later, why):
    """The load is stopped well before the card has to protect itself: 5 C below its own limit, or at 80 C if it says none."""
    box.lasts("card-load", until=100000)
    box.clock.at(20, lambda: box.put("nvidia-smi.out", later + "\n"))
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "1h") == 236
    lines, _ = said(capfd)
    assert has(lines, f"NOT OK: the card's load: stopped after #s: {why} (expected to run for 1h)")
    assert (box.programs / "card-load.stopped").exists()
    assert box.clock.now() - 1_800_000_000.0 < 60


def test_a_card_hot_but_far_enough_from_its_limit_goes_on(box, capfd):
    box.lasts("card-load", until=100000)
    box.clock.at(20, lambda: box.put("nvidia-smi.out", "590.00, 84, 600.00, 6\n"))
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 0


def test_a_card_that_stops_answering_is_not_left_under_load(box, capfd):
    """What cannot be watched is stopped; one look without an answer is not enough for that."""
    box.lasts("card-load", until=100000)
    box.clock.at(20, lambda: box.put("nvidia-smi.out", "Unable to determine the device handle\n"))
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "1h") == 236
    assert has(said(capfd)[0], "NOT OK: the card's load: stopped after #s: the card no longer answers nvidia-smi (expected to run for 1h)")
    assert box.clock.now() - 1_800_000_000.0 < 90


def test_a_card_that_misses_one_look_goes_on(box, capfd):
    box.lasts("card-load", until=100000)
    box.clock.at(20, lambda: box.put("nvidia-smi.out", ""))
    box.clock.at(27, lambda: box.put("nvidia-smi.out", "590.00, 71, 600.00, 14\n"))
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 0


def test_a_hot_card_stops_its_own_load_and_not_the_others(box, scratch, capfd):
    box.holds_memory()
    box.lasts("card-load", until=100000)
    box.clock.at(20, lambda: box.put("nvidia-smi.out", "590.00, 81, 600.00, 4\n"))
    assert burn_in("all", "--scratch", scratch, "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 236
    lines, _ = said(capfd)
    assert has(lines, "NOT OK: the card's load: stopped after #s: the card reached 81 C, 4 C below its limit of 85 C (expected to run for 1m)")
    assert "ok: the memory test: no errors in 1m (expected no errors for 1m)" in lines
    assert any(line.startswith("ok: the disk test of ") for line in lines)


def test_a_load_too_light_is_not_a_test(box, capfd):
    box.lasts("card-load", until=100000)
    box.put("nvidia-smi.out", "220.00, 50, 600.00, 35\n")
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 236
    assert "NOT OK: the card's power: at most 220 W (expected at least 480 W, 80% of its 600 W limit)" in said(capfd)[0]


@pytest.mark.parametrize("code", [0, 3])
def test_a_load_that_ends_by_itself_is_not_ok(box, capfd, code):
    box.put("card-load.err", "out of memory\n")
    box.put("card-load.code", str(code))
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 236
    assert has(said(capfd)[0], f"NOT OK: the card's load: ended by itself after #s (exit {code}): out of memory (expected to run for 1m)")


def test_the_card_needs_a_load(box, capfd):
    assert burn_in("card") == 2
    assert capfd.readouterr().err == "server-setup: --burn-in card needs --card-load COMMAND: a program that keeps the card busy\n"


def test_a_card_that_does_not_answer_is_refused(box, capfd):
    box.put("nvidia-smi.out", "No devices were found\n")
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME) == 237
    assert said(capfd)[1] == ("server-setup: here: accept: the card does not answer nvidia-smi: install its driver first; nothing was "
                              "started\n")


def test_all_runs_the_three_at_once(box, scratch, capfd):
    box.holds_memory()
    box.lasts("card-load", until=100000)
    assert burn_in("all", "--scratch", scratch, "--card-load", "card-load", "--card-load-as", ME, "--time", "60s") == 0
    lines, _ = said(capfd)
    for words in ("ok: the memory test: ", "ok: the memory it held: ", "ok: the disk test of ", "ok: the card's load: ", "ok: the card's power: "):
        assert any(line.startswith(words) for line in lines), words
    assert box.clock.now() - 1_800_000_000.0 < 120
    assert box.calls("memtester") == []


# What every part looks at afterwards

def test_hardware_errors_during_it_are_not_ok(box, capfd):
    box.holds_memory()
    box.put("journalctl.out", f"2027-01-15T08:00:01+0000 box kernel: usb 1-1: new device\n{XID}")
    assert burn_in("memory", "--time", "60s") == 236
    assert f"NOT OK: hardware errors in the kernel's log during it: 1: {XID.strip()} (expected none)" in said(capfd)[0]
    assert box.args("journalctl") == [["--show-cursor", "-k", "-n", "0", "--no-pager"], ["-k", "--no-pager", "-o", "short-iso", "--since", "@1800000000"]]


def test_a_disk_s_health_is_compared_with_before(box, capfd):
    box.holds_memory()
    box.put("smartctl.3.out", HEALTHY.replace('"media_errors": 0', '"media_errors": 2'))
    assert burn_in("memory", "--time", "60s") == 236
    lines, _ = said(capfd)
    assert "NOT OK: the health of nvme0n1 afterwards: passed, 2 new media errors (expected passed, no new media errors)" in lines
    assert "ok: the health of nvme1n1 afterwards: passed, no new media errors (expected passed, no new media errors)" in lines


def test_the_hottest_sensors_are_noted(box, capfd):
    folder = box.root / "sys/class/hwmon/hwmon0"
    folder.mkdir(parents=True)
    (folder / "name").write_text("k10temp\n", encoding="utf-8")
    (folder / "temp1_input").write_text("60000\n", encoding="utf-8")
    box.holds_memory()
    box.clock.at(30, lambda: (folder / "temp1_input").write_text("88000\n", encoding="utf-8"))
    box.clock.at(40, lambda: (folder / "temp1_input").write_text("70000\n", encoding="utf-8"))
    assert burn_in("memory", "--time", "60s") == 0
    assert "to note: the hottest sensors: k10temp 88 C" in said(capfd)[0]


def test_the_report(box, tmp_path, capfd):
    box.holds_memory()
    assert burn_in("memory", "--time", "60s", "--out", tmp_path / "stick") == 0
    lines, _ = said(capfd)
    path = tmp_path / "stick" / "burn-in-memory-here-2027-01-15T080000Z.txt"
    assert lines[-1] == f"the report is in {path}"
    assert path.read_text(encoding="utf-8").splitlines() == ["server-setup burn-in memory: here, 2027-01-15T08:00:00Z", *lines[:-1]]


# Stopping, refusing, programs from the stick

def test_stopped_by_hand_it_leaves_nothing_behind(box, scratch, capfd):
    box.lasts("fio", until=100000)
    (scratch / "theirs").write_text("kept", encoding="utf-8")

    def stop():
        raise KeyboardInterrupt

    box.clock.at(10, stop)
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    assert said(capfd)[1] == "server-setup: here: accept: burn-in disks: stopped by hand: nothing was judged\n"
    assert ((box.programs / "fio.stopped").exists(), [path.name for path in scratch.iterdir()]) == (True, ["theirs"])


def test_a_dry_run_says_what_it_would_run_and_runs_none_of_it(box, scratch, capfd):
    assert burn_in("all", "--scratch", scratch, "--card-load", "card-load", "--card-load-as", ME, "--dry-run") == 0
    lines, _ = said(capfd)
    assert lines[0] == "burn-in all: 1h"
    assert any(line.startswith("would run: stress-ng --vm 8 --vm-bytes 90000M") for line in lines)
    assert any(line.startswith("would run: fio ") for line in lines)
    assert lines[-2:] == ["would run: card-load (as " + ME + ")", "--dry-run: nothing was started"]
    assert (box.calls("stress-ng"), box.calls("fio"), box.calls("card-load")) == ([], [], [])


def test_a_program_missing_is_said_with_where_to_get_it(box, monkeypatch, capfd):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert burn_in("memory") == 237
    assert said(capfd)[1] == ("server-setup: here: accept: stress-ng is not on this machine: give the folder of Ubuntu packages (.deb) that has it "
                              "with --programs; nothing was started\n")


def test_programs_come_from_a_folder_of_packages_and_are_not_installed(box, tmp_path, monkeypatch, capfd):
    stick = tmp_path / "the stick"
    stick.mkdir()
    (stick / "stress-ng_1_amd64.deb").write_bytes(b"")
    (stick / "notes.txt").write_bytes(b"")
    from servertools import serverprograms
    box.holds_memory()
    real = serverprograms.subprocess.run
    unpacked = []

    def unpack(argv, **kwargs):
        done = real(argv, **kwargs)
        if argv[0] == "dpkg-deb":
            unpacked.append(argv)
            folder = serverprograms.Path(argv[-1]) / "usr/bin"
            folder.mkdir(parents=True)
            for name in ("stress-ng", "memtester"):
                (folder / name).symlink_to(STUBS / "burnin" / "stand-in")
            library = serverprograms.Path(argv[-1]) / "usr/lib/x86_64-linux-gnu"
            library.mkdir(parents=True)
            (library / "libexample.so.1").write_bytes(b"")
        return done

    monkeypatch.setattr(serverprograms.subprocess, "run", unpack)
    monkeypatch.setattr(serverprograms.shutil, "which", lambda name, path=None: None if name in ("stress-ng", "memtester") else f"/x/{name}")
    assert burn_in("memory", "--time", "60s", "--programs", stick) == 0
    [argv] = unpacked
    assert argv[:3] == ["dpkg-deb", "-x", str(stick / "stress-ng_1_amd64.deb")]
    assert box.calls("stress-ng")[0][-1] == f"{argv[-1]}/usr/lib/x86_64-linux-gnu"
    assert box.calls("smartctl")[0][-1] == ""
    assert not serverprograms.Path(argv[-1]).exists()


def test_a_package_that_cannot_be_unpacked_is_said(box, tmp_path, capfd):
    (tmp_path / "bad.deb").write_bytes(b"")
    box.put("dpkg-deb.code", "2")
    box.put("dpkg-deb.err", "not a Debian format archive\n")
    assert burn_in("memory", "--programs", tmp_path) == 237
    assert said(capfd)[1] == (f"server-setup: here: accept: {tmp_path / 'bad.deb'} cannot be unpacked: not a Debian format archive; nothing was "
                              "started\n")


def test_what_macos_puts_beside_the_packages_is_no_package(box, tmp_path, capfd):
    """On an exFAT drive macOS keeps a file ._NAME beside each file it writes (seen on 19 December 2026)."""
    (tmp_path / "._bad.deb").write_bytes(b"")
    assert burn_in("memory", "--programs", tmp_path) == 237
    assert said(capfd)[1] == f"server-setup: here: accept: --programs {tmp_path} has no Ubuntu packages (.deb) in it; nothing was started\n"
    (tmp_path / "bad.deb").write_bytes(b"")
    box.put("dpkg-deb.code", "2")
    assert burn_in("memory", "--programs", tmp_path) == 237
    assert [call[1] for call in box.calls("dpkg-deb")] == [str(tmp_path / "bad.deb")]


def test_it_needs_root(box, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert burn_in("memory") == 237
    assert said(capfd)[1] == "server-setup: here: accept: the burn-in needs root: run it with sudo in front; nothing was started\n"


def test_it_runs_at_the_box_only(site, capfd):
    assert serversetup.main(["accept", "--burn-in", "memory"]) == 2
    assert capfd.readouterr().err == ("server-setup: --burn-in runs at the machine itself: add --here (from another machine, start it there with "
                                      "server-job)\n")
    assert site.ssh_calls() == []


@pytest.mark.parametrize("flags, words", [
    (("memory", "--time", "soon"), "server-setup: --time: "), (("memory", "--time", "0s"), "server-setup: --time: "),
    (("memory", "--scratch", "/x"), "server-setup: --scratch, --blank-disk and --read-disk are for --burn-in disks and all\n"),
    (("disks", "--scratch", "/x", "--card-load", "x"), "server-setup: --card-load is for --burn-in card and all\n")])
def test_flags_that_do_not_belong_are_refused(box, capfd, flags, words):
    assert burn_in(*flags) == 2
    assert capfd.readouterr().err.startswith(words)


def test_help_names_the_burn_in_and_its_exit_codes(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "accept --here --burn-in memory|disks|card|all" in out
    assert ("  236  accept --burn-in" in out, "  237  accept --burn-in" in out) == (True, True)


# Found while writing the code (19 December 2026)

def test_a_disk_named_twice_is_refused(box, scratch, capfd):
    """Two tests writing the same place would find each other's data and call it a fault."""
    assert burn_in("disks", "--scratch", scratch, "--scratch", scratch) == 2
    assert capfd.readouterr().err == f"server-setup: {scratch} is named twice\n"


def test_here_takes_no_server(box, capfd):
    assert serversetup.main(["--server", "gex", "accept", "--here", "--burn-in", "memory"]) == 2
    assert capfd.readouterr().err == "server-setup: --here is this machine: it takes no --server and no --settings\n"


def test_a_report_s_folder_is_tried_before_the_hours_of_work(box, tmp_path, capfd):
    (tmp_path / "file").write_text("theirs", encoding="utf-8")
    assert burn_in("memory", "--out", tmp_path / "file") == 237
    assert said(capfd)[1].endswith("; nothing was started\n")
    assert box.calls("stress-ng") == []


def test_memory_that_cannot_be_read_is_refused(box, capfd):
    (box.root / "proc/meminfo").unlink()
    assert burn_in("memory") == 237
    assert said(capfd)[1] == ("server-setup: here: accept: the memory available cannot be read from /proc/meminfo; nothing was started\n")


def test_what_cannot_be_looked_at_is_noted_not_passed(box, capfd):
    box.put("lsblk.out", "")
    box.put("journalctl.code", "1")
    box.put("nvidia-smi.out", "[N/A], [N/A], [N/A], [N/A]\n")
    box.lasts("card-load", until=100000)
    assert burn_in("card", "--card-load", "card-load", "--card-load-as", ME, "--time", "20s") == 0
    lines, _ = said(capfd)
    for words in ("hardware errors in the kernel's log during it: not looked at: journalctl cannot read it",
                  "the health of the disks afterwards: not looked at: lsblk names no disk", "the card's power: not said by nvidia-smi",
                  "the card's temperature: not said by nvidia-smi", "the hottest sensors: none could be read"):
        assert f"to note: {words}" in lines


def test_without_a_keyboard_nothing_is_confirmed(monkeypatch):
    from servertools import serverburnin

    class NoKeyboard:
        def isatty(self):
            return False

    monkeypatch.setattr(serverburnin.sys, "stdin", NoKeyboard())
    with pytest.raises(EOFError):
        serverburnin.ask("Type nvme1n1 to go on: ")


def test_a_hang_up_stops_it_as_ctrl_c_does(box, scratch, capfd):
    box.lasts("fio", until=100000)
    box.clock.at(10, lambda: os.kill(os.getpid(), signal.SIGHUP))
    before = signal.getsignal(signal.SIGHUP)
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    assert said(capfd)[1] == "server-setup: here: accept: burn-in disks: stopped by hand: nothing was judged\n"
    assert (signal.getsignal(signal.SIGHUP), list(scratch.iterdir())) == (before, [])


# A health that cannot be read (Squirrel, 20 December 2026: "Yes, not ok")

def test_a_disks_run_whose_disk_health_cannot_be_read_does_not_pass(box, scratch, capfd):
    box.put("smartctl.out", "")
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    lines, _ = said(capfd)
    assert ("NOT OK: the health of nvme0n1 afterwards: not looked at: smartctl says nothing of it "
            "(expected passed, no new media errors)") in lines
    assert lines[-1].startswith("burn-in disks NOT passed: 2 not ok")


def test_a_memory_run_whose_disk_health_cannot_be_read_still_passes_with_a_note(box, capfd):
    box.holds_memory()
    box.put("smartctl.out", "")
    assert burn_in("memory", "--time", "60s") == 0
    lines, _ = said(capfd)
    assert "to note: the health of nvme0n1 afterwards: not looked at: smartctl says nothing of it" in lines
    assert lines[-1].startswith("burn-in memory passed:")


def test_a_stand_in_ends_once_its_tests_folder_has_gone(box):
    """One whose test run was cut off went on for days (26 December 2026)."""
    box.put("fio.lasts")
    child = subprocess.Popen([str(STUBS / "burnin/fio")])
    try:
        box.started("fio")
        shutil.rmtree(box.programs)
        assert child.wait(timeout=5) is not None
    finally:
        child.kill()
        child.wait()
