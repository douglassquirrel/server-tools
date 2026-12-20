"""Tier 1: whether card's work folder is a disk of its own, and the words of the refusal (qiang's Request 19, part 1; PLAN.md open question 114).
A folder is a disk of its own when /proc/mounts has a device under /dev/ mounted exactly there; a memory layer (overlay, tmpfs) or no line at all is not."""
import pytest

from servertools import cardworkdisk

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def mounts(tmp_path, *rows):
    path = tmp_path / "mounts"
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
    return path


@WAITING
def test_a_device_mounted_there_is_a_disk_of_its_own(tmp_path):
    path = mounts(tmp_path, "overlay / overlay rw 0 0", "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0")
    assert cardworkdisk.work_disk_mounted("/data/work", path) is True


@WAITING
@pytest.mark.parametrize("row", ["tmpfs /data/work tmpfs rw 0 0", "overlay /data/work overlay rw 0 0",
                                 "/dev/nvme0n1p2 /data ext4 rw 0 0", "/dev/nvme1n1p1 /data/work2 ext4 rw 0 0",
                                 "/dev/nvme1n1p1 /data/work/sub ext4 rw 0 0"])
def test_anything_else_is_not(tmp_path, row):
    assert cardworkdisk.work_disk_mounted("/data/work", mounts(tmp_path, "overlay / overlay rw 0 0", row)) is False


@WAITING
def test_a_folder_name_with_a_space_is_read_as_the_kernel_writes_it(tmp_path):
    path = mounts(tmp_path, "/dev/sdb1 /data/work\\040disk ext4 rw 0 0")
    assert cardworkdisk.work_disk_mounted("/data/work disk", path) is True


@WAITING
def test_a_machine_whose_mounts_cannot_be_read_has_no_such_disk(tmp_path):
    assert cardworkdisk.work_disk_mounted("/data/work", tmp_path / "missing") is False


@WAITING
@pytest.mark.parametrize("place", ["/data/work", "/srv/scratch"])
def test_the_refusal_names_the_folder_and_says_what_to_do(place):
    assert cardworkdisk.refusal(place) == (f"card: the job is not run: {place} is not a disk of its own, so anything written there would be lost at the "
                                           "next restart: restart the machine so that its disk is mounted, or tell qiang. Nothing was started.")
