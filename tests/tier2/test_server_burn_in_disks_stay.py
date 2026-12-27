"""Tier 2: accept's burn-in judges the disks that it was given, or says that it did not (gardener's reading of b3e2443, 27 December 2026, 08:26Z, two to mend and its improvements; PLAN.md, Settled 319): a scratch folder whose disk was unmounted before its turn, a disk that left and came back, an lsblk
that says nothing, a fault of accept's own, and a report whose stick was pulled out. The machine is that of test_server_burn_in.py."""
import os

import pytest
from test_server_burn_in import HEALTHY, blank, box, burn_in, said, scratch  # noqa: F401

from servertools import serverburnin, serverburnload

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
SYSTEM = "20 1 8:1 / / rw,relatime shared:1 - ext4 /dev/sda1 rw"
WENT = "it went away, if only for a moment: taken out, or lost by the machine"


def mounted(box, *folders):  # noqa: F811
    """The machine's mounts: the system disk, and a disk of its own on each of these folders."""
    lines = [SYSTEM, *(f"{30 + number} 20 8:{16 * (number + 1)} / {os.path.realpath(folder).replace(' ', chr(92) + '040')} rw - ext4 /dev/sd{'bcdef'[number]} rw" for number, folder in folders)]
    path = box.root / "proc/self/mountinfo"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def written(box):  # noqa: F811
    """The files that fio was given."""
    return [next(arg for arg in call if arg.startswith("--filename=")).partition("=")[2] for call in box.args("fio")]


def numbered(box, name, number):  # noqa: F811
    disk = box.root / "sys/block" / name
    disk.mkdir(parents=True, exist_ok=True)
    (disk / "diskseq").write_text(f"{number}\n", encoding="utf-8")


@pytest.fixture
def other(tmp_path):
    path = tmp_path / "other disk"
    path.mkdir()
    return path


# The scratch file's disk is looked at before each pass, as a blank one is

@WAITING
def test_a_scratch_folder_that_was_unmounted_before_its_turn_is_not_written_in(box, scratch, other, capfd):  # noqa: F811
    """fio would make its file in the empty folder, on the system disk, and `ok` be said of the other."""
    mounted(box, (0, scratch), (1, other))
    box.clock.at(10, lambda: mounted(box, (0, scratch)))
    assert burn_in("disks", "--scratch", scratch, "--scratch", other, "--time", "20s") == 236
    assert set(written(box)) == {str(scratch / "server-tools-burn-in")}
    assert f"NOT OK: the disk test of {other}: not started: {other} is not on the disk that it was on (/dev/sdc) any more" in [line.partition(" (expected")[0] for line in said(capfd)[0]]


@WAITING
def test_nor_one_with_another_disk_on_it_between_two_passes(box, scratch, capfd):  # noqa: F811
    mounted(box, (0, scratch))
    box.clock.at(10, lambda: mounted(box, (2, scratch)))
    assert burn_in("disks", "--scratch", scratch, "--time", "60s") == 236
    passes = len(written(box))
    [line] = [line for line in said(capfd)[0] if "the disk test of" in line and "NOT OK" in line]
    assert passes >= 1 and f"stopped before pass {passes + 1}: {scratch} is not on the disk that it was on (/dev/sdb) any more" in line


@WAITING
def test_a_scratch_folder_whose_disk_cannot_be_told_is_refused(box, scratch, capfd):  # noqa: F811
    (box.root / "proc/self/mountinfo").unlink(missing_ok=True)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 237
    assert f"--scratch {scratch}: which disk it is on cannot be told" in capfd.readouterr().err and written(box) == []


def test_one_that_stays_where_it_was_passes(box, scratch, other, capfd):  # noqa: F811
    """A control."""
    mounted(box, (0, scratch), (1, other))
    assert burn_in("disks", "--scratch", scratch, "--scratch", other, "--time", "20s") == 0


# Every disk is known by its number from the beginning to the end

@WAITING
@pytest.mark.parametrize("how", ["--read-disk", "--scratch"])
def test_a_disk_that_left_and_came_back_under_its_name_is_not_ok(box, scratch, capfd, how):  # noqa: F811
    numbered(box, "nvme1n1", 7)
    box.clock.at(10, lambda: numbered(box, "nvme1n1", 9))
    assert burn_in("disks", how, "/dev/nvme1n1" if how == "--read-disk" else scratch, "--time", "20s") == 236
    assert f"NOT OK: nvme1n1 during it: {WENT} (expected there throughout)" in said(capfd)[0]


@WAITING
def test_and_in_the_memorys_part_too(box, capfd):  # noqa: F811
    numbered(box, "nvme1n1", 7)
    box.holds_memory()
    box.clock.at(10, lambda: (box.root / "sys/block/nvme1n1/diskseq").unlink())
    assert burn_in("memory", "--time", "60s") == 236
    assert f"NOT OK: nvme1n1 during it: {WENT} (expected there throughout)" in said(capfd)[0]


def test_disks_that_stay_are_not_spoken_of(box, scratch, capfd):  # noqa: F811
    """A control."""
    numbered(box, "nvme1n1", 7)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 0
    assert not any("during it:" in line and "nvme1n1" in line for line in said(capfd)[0])


@WAITING
def test_a_blank_disk_that_is_changed_while_it_is_looked_at_is_not_written(box, scratch, capfd, monkeypatch):  # noqa: F811
    """The number is compared after the look, not before it."""
    blank(box)
    box.typed = ["nvme1n1"]
    real, looks = serverburnin.why_not_blank, []

    def why_not_blank(*args):
        looks.append(1)
        if len(looks) == 2:
            numbered(box, "nvme1n1", 9)
        return real(*args)
    monkeypatch.setattr(serverburnin, "why_not_blank", why_not_blank)
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 236
    assert written(box) == [] and any(f"the disk test of /dev/nvme1n1: not started: {WENT}" in line for line in said(capfd)[0])


# No disk's health looked at is no pass, where the disks are the test

@WAITING
@pytest.mark.parametrize("code, out, words", [("1", "", "lsblk does not answer"), ("0", "", "lsblk names no disk"), ("1", "nvme0n1 disk\n", "lsblk does not answer")])
def test_where_lsblk_says_nothing_the_disks_do_not_pass(box, scratch, capfd, code, out, words):  # noqa: F811
    box.put("lsblk.out", out)
    box.put("lsblk.code", code)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    assert f"NOT OK: the health of the disks afterwards: not looked at: {words} (expected passed, no new media errors)" in said(capfd)[0]


def test_in_the_memorys_part_it_stays_a_note(box, capfd):  # noqa: F811
    """A control."""
    box.put("lsblk.out", "")
    box.holds_memory()
    assert burn_in("memory", "--time", "60s") == 0
    assert "to note: the health of the disks afterwards: not looked at: lsblk names no disk" in said(capfd)[0]


@WAITING
def test_the_looks_at_a_disk_have_a_time_of_their_own(box, scratch, capfd, monkeypatch):  # noqa: F811
    """The second look at a blank disk comes with nobody sitting there."""
    blank(box)
    box.typed = ["nvme1n1"]
    real, given = serverburnin.Programs.read, []

    def read(self, name, *args, within=None):
        given.append((name, within))
        return real(self, name, *args, within=within)
    monkeypatch.setattr(serverburnin.Programs, "read", read)
    assert burn_in("disks", "--blank-disk", "/dev/nvme1n1", "--time", "20s") == 0
    assert {within for name, within in given if name in ("lsblk", "wipefs")} == {60}


# A fault that is nobody's stop still leaves the report, and no traceback

@WAITING
def test_an_output_that_cannot_be_read_is_said(box, scratch, capfd, monkeypatch):  # noqa: F811
    box.put("fio.code", "1")

    class Broken:
        def seek(self, _where):
            raise OSError(5, "Input/output error")

        def close(self):
            pass
    real = serverburnload.Load.said
    monkeypatch.setattr(serverburnload.Load, "said", lambda self: (setattr(self, "output", Broken()), real(self))[1])
    assert burn_in("disks", "--scratch", scratch, "--time", "20s") == 236
    assert any("failed in pass 1 (exit 1): its output cannot be read: Input/output error" in line for line in said(capfd)[0])


@WAITING
def test_a_fault_of_accepts_own_is_said_as_one_and_the_report_is_written(box, scratch, tmp_path, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(serverburnin._BurnIn, "kernel_check", lambda _self: 1 / 0)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s", "--out", tmp_path / "stick") == 236
    words = "burn-in disks: a fault in accept itself (ZeroDivisionError: division by zero): nothing was judged"
    assert capfd.readouterr().err == f"server-setup: here: accept: {words}\n"
    [report] = (tmp_path / "stick").iterdir()
    assert report.read_text(encoding="utf-8").splitlines()[-1] == words and list(scratch.iterdir()) == []


# A report whose stick was pulled out is not put on the system disk

@WAITING
def test_a_reports_folder_that_is_gone_is_not_made_again(box, scratch, tmp_path, capfd):  # noqa: F811
    folder = tmp_path / "T7" / "reports"
    box.clock.at(10, folder.rmdir)
    assert burn_in("disks", "--scratch", scratch, "--time", "20s", "--out", folder) == 237
    assert not folder.exists() and f"accept: {folder} is not there any more, so the report was not written: what it says is above" in capfd.readouterr().err


@WAITING
def test_nor_written_on_another_disk_than_it_was_made_on(box, scratch, tmp_path, capfd):  # noqa: F811
    folder = tmp_path / "T7"
    folder.mkdir()
    mounted(box, (0, scratch), (1, folder))
    box.clock.at(10, lambda: mounted(box, (0, scratch)))
    assert burn_in("disks", "--scratch", scratch, "--time", "20s", "--out", folder) == 237
    assert list(folder.iterdir()) == [] and f"accept: {folder} is not on the disk that it was on (/dev/sdc) any more, so the report was not written: what it says is above" in capfd.readouterr().err
