"""Tier 2: what was written to the machine's own disks is told whole, or said to be not known (gardener's reading of 7be9521, 27 December 2026, A M1 and improve 1; PLAN.md, Settled 321). A file that was made and deleted again leaves only its folder's new time; a file whose facts cannot be read was
passed over; and FAT keeps no time of a change. `cleanroom open` names every other disk that can be written, before the drive is opened. Invented machines: test_leak_check's and test_cleanroom_checks'."""
import os

import pytest
from test_cleanroom_checks import OTHER_DISKS, box, look  # noqa: F401
from test_cleanroom_close import CLOSED, close, private, ready  # noqa: F401
from test_leak_check import OTHERS, ROOT, STARTED, lines, machine  # noqa: F401

from servertools import leakcheck

KEPT = "written since the start, 2027-01-15T08:00:00Z, and kept: "
DONE_THERE = "something in this folder was made, renamed or taken away, or its rights were changed"


@pytest.fixture
def changed(machine, monkeypatch):  # noqa: F811
    """Gives these paths of the machine, and no others, a change after the start."""
    late, real = set(), os.lstat

    def lstat(path, **more):
        found = real(path, **more)
        when = STARTED + 60 if str(path)[len(str(machine.root)):] in late else STARTED - 60
        return os.stat_result((*found[:8], when, when))
    monkeypatch.setattr(os, "lstat", lstat)
    return late.update


def test_a_folder_in_which_a_file_was_made_and_deleted_again_is_named(machine, capfd, changed):  # noqa: F811
    machine.write("data/work/clips/old.mp4", "x")
    changed(["/data/work/clips"])
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd) == [KEPT + "1 folder on /, /data/work", f"2027-01-15T08:01:00Z /data/work/clips/: {DONE_THERE}"]


def test_the_top_of_a_disk_is_a_folder_too(machine, capfd, changed):  # noqa: F811
    changed(["/data/work"])
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd)[1:] == [f"2027-01-15T08:01:00Z /data/work/: {DONE_THERE}"]


def test_files_and_folders_are_counted_apart(machine, capfd, changed):  # noqa: F811
    machine.write("data/work/a", "x")
    machine.write("data/work/b", "x")
    changed(["/data/work", "/data/work/a", "/data/work/b"])
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd)[0] == KEPT + "2 files and 1 folder on /, /data/work"


def test_a_folder_that_is_left_out_is_not_looked_at_itself(machine, capfd, changed):  # noqa: F811
    changed(["/data/work"])
    assert leakcheck.main(["written", "--not-in", "/data/work"]) == 0
    assert lines(capfd) == [KEPT + "nothing on /"]


def test_a_file_whose_facts_cannot_be_read_is_named_and_one_that_is_gone_is_not(machine, capfd, monkeypatch):  # noqa: F811
    for name in ("bad", "gone"):
        machine.write(f"data/work/{name}", "x")
    real = os.lstat

    def lstat(path, **more):
        if str(path).endswith("/bad"):
            raise OSError(5, "Input/output error")
        if str(path).endswith("/gone"):
            raise FileNotFoundError(2, "No such file or directory")
        return os.stat_result((*real(path, **more)[:8], STARTED - 60, STARTED - 60))
    monkeypatch.setattr(os, "lstat", lstat)
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd) == [KEPT + "nothing on /, /data/work", "NOT OK: /data/work/bad cannot be read: Input/output error"]


EFI = "61 49 259:2 / /boot/efi rw,relatime shared:91 - vfat /dev/nvme1n1p2 rw\n"
DATES = "on /boot/efi only the files' own dates can be looked at (FAT keeps no time of a change): one that was put there with its old date is not seen"


def test_of_a_fat_disk_it_is_said_that_only_dates_were_looked_at(machine, capfd, changed):  # noqa: F811
    (machine.root / "boot/efi").mkdir(parents=True)
    machine.mounts(ROOT + OTHERS + EFI)
    assert leakcheck.main(["written"]) == 0
    assert lines(capfd) == [KEPT + "nothing on /, /boot/efi, /data/work", f"to note: {DATES}"]


def test_a_date_on_a_fat_disk_counts_where_its_time_of_change_is_older(machine, capfd, monkeypatch):  # noqa: F811
    """What the kernel gives there as the time of a change may be the day the file was made."""
    machine.write("boot/efi/x", "x")
    machine.mounts(ROOT + OTHERS + EFI)
    real = os.lstat
    monkeypatch.setattr(os, "lstat", lambda path, **more: os.stat_result((*real(path, **more)[:8], STARTED + 60 if str(path).endswith("/x") else STARTED - 60, STARTED - 60)))
    assert leakcheck.main(["written"]) == 1
    assert "2027-01-15T08:01:00Z /boot/efi/x" in lines(capfd)


def test_the_last_words_of_a_closing_do_not_say_nothing_of_a_fat_disk(private, capfd):  # noqa: F811
    (private.root / "boot/efi").mkdir(parents=True, exist_ok=True)
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + EFI)
    said, err = close(capfd)
    assert err == "" and said[-1] == CLOSED[-1]
    assert f"leak check: nothing was written to the machine's own disks while c07 was open; but {DATES}" in said


def test_a_closing_names_the_folder_in_which_a_temporary_file_lay(private, capfd):  # noqa: F811
    """`docs/leak-check.md` says itself that a deleted file is not gone from an unencrypted disk."""
    (private.root / "mnt/models").mkdir(parents=True)
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + "62 49 259:3 / /mnt/models rw,relatime shared:92 - ext4 /dev/nvme2n1 rw\n")
    os.utime(private.root / "run/miao/opened", (os.lstat(private.root / "mnt/models").st_ctime,) * 2)
    said, _ = close(capfd, left=1)
    assert any(line.endswith(f" /mnt/models/: {DONE_THERE}") for line in said) and said[-1] == CLOSED[-1]


# What the look does not reach: ZFS, a network folder, one that a virtual machine's host shares (gardener's reading of 37e7aa6, 27 December 2026; Settled 326)

ZFS = "63 49 0:77 / /mnt/models {} shared:93 - zfs tank/models rw,xattr\n"
CAN_BE = "NOT looked at: /mnt/models (zfs, no disk of this machine), which can be written: what was written there is not known"
CANNOT = "not looked at: /mnt/models (zfs, no disk of this machine)"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_place_that_was_not_looked_at_and_can_be_written_is_said_and_is_never_0(machine, capfd, changed):  # noqa: F811
    machine.mounts(ROOT + OTHERS + ZFS.format("rw,relatime"))
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd) == [KEPT + "nothing on /, /data/work", f"NOT OK: {CAN_BE}"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("mount", [ZFS.format("ro,relatime"), ZFS.format("rw").replace(" rw,xattr", " ro,xattr")])
def test_one_that_cannot_be_written_is_said_too(machine, capfd, changed, mount):  # noqa: F811
    machine.mounts(ROOT + OTHERS + mount)
    assert leakcheck.main(["written"]) == 0
    assert lines(capfd) == [KEPT + "nothing on /, /data/work", f"to note: {CANNOT}"]


def test_one_that_is_left_out_as_asked_is_not(machine, capfd, changed):  # noqa: F811
    (machine.root / "mnt/models").mkdir(parents=True)
    machine.mounts(ROOT + OTHERS + ZFS.format("rw"))
    assert leakcheck.main(["written", "--not-in", "/mnt/models"]) == 0
    assert lines(capfd) == [KEPT + "nothing on /, /data/work"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_closing_does_not_say_nothing_was_written_where_not_all_was_looked_at(private, capfd):  # noqa: F811
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + ZFS.format("rw"))
    said, err = close(capfd, left=1)
    assert err == "" and said[-1] == CLOSED[-1]
    assert said[-3:-1] == ["leak check: NOT OK: nothing was written to the disks that were looked at while c07 was open, but not all were:", CAN_BE]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_with_something_found_elsewhere_it_says_both(private, capfd):  # noqa: F811
    (private.root / "mnt/spare").mkdir(parents=True)
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + ZFS.format("rw") + "62 49 259:3 / /mnt/spare rw,relatime shared:92 - ext4 /dev/nvme2n1 rw\n")
    os.utime(private.root / "run/miao/opened", (os.lstat(private.root / "mnt/spare").st_ctime,) * 2)
    said, _ = close(capfd, left=1)
    assert any(line.endswith(f" /mnt/spare/: {DONE_THERE}") for line in said) and CAN_BE in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_closing_names_one_that_cannot_be_written_and_is_well(private, capfd):  # noqa: F811
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + ZFS.format("ro"))
    said, _ = close(capfd)
    assert f"leak check: nothing was written to the machine's own disks while c07 was open; but {CANNOT}" in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_open_names_a_place_that_the_closing_will_not_look_at(box, capfd):  # noqa: F811
    box.write("proc/mounts", box.read("proc/mounts") + "tank/models /mnt/models zfs rw,xattr 0 0\nnas:/films /mnt/films nfs4 ro 0 0\nportal /run/x fuse.portal rw 0 0\ncgroup2 /sys/fs/cgroup cgroup2 rw 0 0\n")
    left, said = look(capfd)
    assert left == 0 and OTHER_DISKS in said
    assert "to note: places that can be written and that the leak check cannot look at: /mnt/models (zfs), /run/x (fuse.portal): what a program writes there in the session is not known at the close, which then ends with 1" in said


def test_open_names_the_other_disks_that_can_be_written_before_the_drive_is_opened(box, capfd):  # noqa: F811
    left, said = look(capfd)
    assert left == 0 and OTHER_DISKS in said


def test_and_so_does_a_backup(box, capfd):  # noqa: F811
    from test_cleanroom_checks import cleanroom
    cleanroom("backup", "c07", "c08", "--dry-run")
    assert f"cleanroom: {OTHER_DISKS}\n" in capfd.readouterr().out


def test_where_there_is_no_other_nothing_is_said_of_it(box, capfd):  # noqa: F811
    box.write("proc/mounts", "".join(line for line in box.read("proc/mounts").splitlines(True) if "/boot" not in line and "films" not in line))
    assert not any("can be written" in line for line in look(capfd)[1])
