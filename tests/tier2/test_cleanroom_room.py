"""Tier 2: room on a private drive (gardener, 30 December 2026, 07:38Z; PLAN.md, 375). A backup drive that got full in the last minute ended a good backup as a failed run, and its command log had stopped before without a word:
what will not fit is refused before anything is copied, little room is said, and a record that cannot be kept is told as that. The drives are the invented ones."""
import os
from types import SimpleNamespace

import pytest
from test_cleanroom_backup import COPY, MAIN, backed_up, calls, pair  # noqa: F401
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_open import opened, ready  # noqa: F401

from servertools import cleanroomsteps

MIB = 2**20


@pytest.fixture
def free(monkeypatch):
    """Sets how many MiB each drive has free, in blocks of 1 KiB."""
    def set_free(mib):
        monkeypatch.setattr("os.statvfs", lambda path: SimpleNamespace(f_bavail=int(mib * 1024), f_blocks=1024 * 1024, f_frsize=1024))
    return set_free


def film(pair, place, name, mib):  # noqa: F811
    pair.write(f"{place}/{name}", "")
    os.truncate(pair.root / place / name, int(mib * MIB))
    os.utime(pair.root / place / name, (1_000_000, 1_000_000))


def listed(pair, *lines):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def copied(pair):  # noqa: F811
    return any(call.startswith("rsync -aHAXc ") for call in calls(pair))


def test_a_copy_that_will_not_fit_is_refused_before_the_question(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    listed(pair, ">f+++++++++ new.mov")
    free(120)
    _, err = backed_up(capfd, left=3)
    assert err.startswith("cleanroom: stopped, before anything was copied: c08 has 120.0 MiB free, and the copy with its log needs 132.0 MiB: take away on c07 what is no longer needed and run this again, or take a larger drive as the backup: delete nothing on c08; c08 and c07 are locked")
    assert pair.asked == [] and not copied(pair)


def test_a_changed_file_that_grew_needs_room_beside_the_old_one_until_it_is_whole(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "cut.mov", 100)
    film(pair, COPY, "cut.mov", 90)
    listed(pair, ">f.st...... cut.mov")
    free(131)
    _, err = backed_up(capfd, left=3)
    assert "needs 132.0 MiB" in err
    free(133)
    (pair.folder / "rsync-n").unlink()
    backed_up(capfd)


def test_what_will_be_deleted_makes_room(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, "gone.mov", 20)
    listed(pair, "*deleting   gone.mov", ">f+++++++++ new.mov")
    free(111)
    _, err = backed_up(capfd, left=3)
    assert "c08 has 111.0 MiB free, 20.0 MiB more once 1 file is deleted, and the copy with its log needs 132.0 MiB" in err
    free(113)
    (pair.folder / "rsync-n").unlink()
    backed_up(capfd)


def test_a_name_that_rsync_writes_its_own_way_is_found_and_a_file_with_two_names_counts_once(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "a\nb.mov", 100)
    os.link(pair.root / MAIN / "a\nb.mov", pair.root / MAIN / "again.mov")
    listed(pair, r">f+++++++++ a\#012b.mov", ">f+++++++++ again.mov")
    free(131)
    _, err = backed_up(capfd, left=3)
    assert "needs 132.0 MiB" in err


def test_little_room_after_the_copy_is_said_before_the_question(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    listed(pair, ">f+++++++++ new.mov")
    free(2100)
    lines, _ = backed_up(capfd)
    assert "note: about 2.0 GiB will be free on c08 after the copy: once it is full the command log stops, so keep 5 GiB free" in lines


def test_little_room_is_said_as_a_drive_is_opened(ready, capfd, free):  # noqa: F811
    free(3 * 1024)
    lines, _ = opened(capfd)
    at = lines.index("c07 has 3.0 GiB free of 1.0 GiB")
    assert lines[at + 1] == "note: once c07 is full the command log stops, and nothing more is saved: keep 5 GiB free"


def test_enough_room_is_passed_over(pair, capfd):  # noqa: F811
    lines, _ = backed_up(capfd)
    assert not any("GiB free" in line for line in lines)


def test_a_large_file_that_became_small_asks_for_the_room_of_the_small_one(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "cut.mov", 1)
    film(pair, COPY, "cut.mov", 90)
    listed(pair, ">f.st...... cut.mov")
    free(32)
    _, err = backed_up(capfd, left=3)
    assert "c08 has 32.0 MiB free, and the copy with its log needs 33.0 MiB" in err
    free(34)
    (pair.folder / "rsync-n").unlink()
    backed_up(capfd)


def test_what_a_copy_that_was_cut_off_left_makes_room_as_it_is_cleared_first(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, ".cleanroom-backup-log/half-done/.new.mov.Ab12Cd", 60)
    listed(pair, ">f+++++++++ new.mov")
    free(71)
    _, err = backed_up(capfd, left=3)
    assert "c08 has 71.0 MiB free, 60.0 MiB more once what an earlier copy left half done is cleared away, and the copy with its log needs 132.0 MiB" in err
    free(73)
    (pair.folder / "rsync-n").unlink()
    backed_up(capfd)


def test_a_full_backup_with_nothing_to_copy_is_still_compared(pair, capfd, free):  # noqa: F811
    listed(pair)
    free(1)
    lines, _ = backed_up(capfd)
    assert "note: about 1.0 MiB will be free on c08 after the copy: once it is full the command log stops, so keep 5 GiB free" in lines
    assert "copied, and compared: the two are the same" in lines


def test_what_goes_goes_before_the_copy_as_its_room_is_counted_on(pair, capfd):  # noqa: F811
    backed_up(capfd)
    real, = (call for call in calls(pair) if call.startswith("rsync -aHAXc "))
    assert " --delete-before " in real


# The record

def test_a_record_that_cannot_be_kept_is_told_as_that_and_the_drives_are_closed_as_ever(pair, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.write

    def write(path, text):
        if "/backup-" in str(path):
            real(path, "")          # as the real one leaves it on a full drive
            raise cleanroomsteps.Failed(f"{path} cannot be written: No space left on device")
        real(path, text)
    monkeypatch.setattr(cleanroomsteps, "write", write)
    lines, err = backed_up(capfd, left=1)
    assert err == ""
    assert lines[lines.index("copied, and compared: the two are the same") + 1].startswith("NOT OK: the record of this run cannot be kept on c08 (/mnt/cleanroom-backup/copy/.cleanroom-backup-log/backup-")
    assert lines[lines.index("copied, and compared: the two are the same") + 1].endswith("No space left on device): the copy itself is not touched by that; before the next backup, take away on c07 what is no longer needed, or take a larger drive as the backup: delete nothing on c08")
    assert lines[-1].startswith("c07 and c08 are closed and locked: you can unplug them.")
    assert not list((pair.root / COPY / ".cleanroom-backup-log").glob("backup-*"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_deleted_name_whose_file_keeps_another_name_makes_no_room(pair, capfd, free):  # noqa: F811
    """gardener's reading of fc5e797, 31 December 2026, small 3."""
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, "old.mov", 80)
    os.link(pair.root / COPY / "old.mov", pair.root / COPY / "stays.mov")
    listed(pair, ">f+++++++++ new.mov", "*deleting   old.mov")
    free(60)
    _, err = backed_up(capfd, left=3)
    assert "c08 has 60.0 MiB free, and the copy with its log needs 132.0 MiB" in err


def test_a_file_that_goes_with_all_its_names_makes_room_once(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, "old.mov", 80)
    os.link(pair.root / COPY / "old.mov", pair.root / COPY / "old-too.mov")
    listed(pair, ">f+++++++++ new.mov", "*deleting   old.mov", "*deleting   old-too.mov")
    free(60)
    backed_up(capfd)
