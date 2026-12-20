"""Tier 1: card.conf's WORK_DISK line and the test of whether that folder is a disk of its own (qiang's Request 19, part 1; PLAN.md
open question 114). A folder is a disk of its own when /proc/mounts has a device under /dev/ mounted exactly there; a memory layer
(overlay, tmpfs) or no line at all is not."""
import pytest

from servertools import cardstate
from servertools.cardbase import CardError, parse_conf

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
def test_work_disk_is_a_setting_that_is_kept_as_written():
    assert parse_conf("OWNER=ana\nWORK_DISK=/data/work\n")["WORK_DISK"] == "/data/work"


def test_no_work_disk_line_means_no_check():
    assert "WORK_DISK" not in parse_conf("OWNER=ana\n")


@WAITING
def test_work_disk_must_be_a_full_path():
    with pytest.raises(CardError) as caught:
        parse_conf("OWNER=ana\nWORK_DISK=data/work\n")
    assert caught.value.message == ("card: card.conf line 2: WORK_DISK: 'data/work' is not a full path: give the folder as /data/work, "
                                    "starting with a slash")


@WAITING
def test_the_unknown_setting_message_names_work_disk():
    with pytest.raises(CardError) as caught:
        parse_conf("OWNER=ana\nWORK_DISKS=/data/work\n")
    assert "SCOPE and WORK_DISK" in caught.value.message


def mounts(tmp_path, *rows):
    path = tmp_path / "mounts"
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


@WAITING
def test_a_device_mounted_there_is_a_disk_of_its_own(tmp_path):
    path = mounts(tmp_path, "overlay / overlay rw 0 0", "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0")
    assert cardstate.work_disk_mounted("/data/work", path) is True


@WAITING
@pytest.mark.parametrize("row", ["tmpfs /data/work tmpfs rw 0 0", "overlay /data/work overlay rw 0 0",
                                 "/dev/nvme0n1p2 /data ext4 rw 0 0", "/dev/nvme1n1p1 /data/work2 ext4 rw 0 0",
                                 "/dev/nvme1n1p1 /data/work/sub ext4 rw 0 0"])
def test_anything_else_is_not(tmp_path, row):
    assert cardstate.work_disk_mounted("/data/work", mounts(tmp_path, "overlay / overlay rw 0 0", row)) is False


@WAITING
def test_a_folder_name_with_a_space_is_read_as_the_kernel_writes_it(tmp_path):
    path = mounts(tmp_path, "/dev/sdb1 /data/work\\040disk ext4 rw 0 0")
    assert cardstate.work_disk_mounted("/data/work disk", path) is True


@WAITING
def test_a_machine_whose_mounts_cannot_be_read_has_no_such_disk(tmp_path):
    assert cardstate.work_disk_mounted("/data/work", tmp_path / "missing") is False
