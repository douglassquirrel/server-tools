"""Tier 2: work-backup, part 2 (Settled 240; PLAN.md, "work-backup"): the backup drive, a folder of the test's own: names it cannot hold, what would change, the copying with
its reading back, a drive that fills up or goes, removals, and the comparing at the end."""
import errno
import hashlib
import json
import os

import pytest

from servertools import serverreadonly, workbackupdrive, workbackuplists
from servertools.workbackupdrive import DriveFailed, Entry
from servertools.workbackuplists import Item

T = 1_700_000_000_000_000_000


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(serverreadonly, "ROOT", tmp_path)
    (tmp_path / "data/work").mkdir(parents=True)
    (tmp_path / "drive").mkdir()
    return tmp_path


def put(root, path, text="x\n"):
    file = root / "data/work" / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def drive_of(root):
    drive = workbackupdrive.Drive(root / "drive")
    drive.begin()
    return drive


def look(*paths):
    work = workbackuplists.Work()
    return work, work.look(list(paths), ())


def copy_all(root, *paths):
    """A drive on which all that these paths hold has been copied."""
    drive = drive_of(root)
    work, found = look(*paths)
    assert [drive.copy(work, item) for item in found.items] == [None] * len(found.items)
    return drive


def on_drive(root, path):
    return root / "drive/work-backup/files" / path


# names

@pytest.mark.parametrize("path, shown", [("a/it's é.txt", "a/it's é.txt"), ("a/new\nline", "a/new\\nline"), ("a/\udcff", "a/\\udcff"), ("a/tab\t\x1b[1m", "a/tab\\t\\x1b[1m")])
def test_a_name_is_shown_on_one_line_with_odd_characters_written_out(path, shown):
    assert workbackupdrive.shown(path) == shown


def test_every_name_the_machine_can_hold_goes_onto_the_drive_and_back(root):
    for name in ("10:30.txt", "Take", "ends.", "what?", "new\nline"):
        put(root, f"film/{name}", f"{name}\n")
    copy_all(root, "film")
    drive = drive_of(root)
    assert sorted(drive.entries) == sorted(f"film/{name}" for name in ("10:30.txt", "Take", "ends.", "what?", "new\nline"))
    assert drive.check() == [] and not hasattr(workbackupdrive, "bad_names")


# what would change

def test_compare_sorts_the_files():
    items = [Item("film/new", 1, T, 0o644), Item("film/size", 2, T, 0o644), Item("film/time", 1, T + 1, 0o644), Item("film/same", 1, T, 0o600)]
    contents = {path: Entry(path, 1, T, 0o644, "0") for path in ("film/size", "film/time", "film/same", "film/gone", "cast/old")}
    plan = workbackupdrive.compare(items, contents, {"film"})
    assert [[one.path for one in kind] for kind in plan] == [["film/new"], ["film/size", "film/time"], ["film/same"], ["film/gone"], ["cast/old"]]


# copying

def test_a_copy_is_whole_in_its_place_and_in_the_contents(root):
    file = put(root, "film/takes/it's é.txt", "hello\n")
    copy_all(root, "film")
    there = on_drive(root, "film/takes/it's é.txt")
    assert there.read_text(encoding="utf-8") == "hello\n"
    assert there.stat().st_mtime == pytest.approx(file.stat().st_mtime, abs=2)
    assert not (root / "drive/work-backup/partial").exists()
    again = workbackupdrive.Drive(root / "drive")
    assert again.read_contents() == {"film/takes/it's é.txt": Entry("film/takes/it's é.txt", 6, file.stat().st_mtime_ns, 0o644, sha("hello\n"))}


def test_a_copy_keeps_its_mode_and_our_folder_is_the_owner_s_alone(root):
    put(root, "film/a").chmod(0o640)
    copy_all(root, "film")
    assert on_drive(root, "film/a").stat().st_mode & 0o7777 == 0o640
    assert (root / "drive/work-backup").stat().st_mode & 0o7777 == 0o700


def test_a_changed_file_takes_the_place_of_the_old_one(root):
    file = put(root, "film/a", "one\n")
    drive = copy_all(root, "film")
    file.write_text("two two\n", encoding="utf-8")
    work, found = look("film")
    assert drive.copy(work, found.items[0]) is None
    assert on_drive(root, "film/a").read_text(encoding="utf-8") == "two two\n"
    assert workbackupdrive.Drive(root / "drive").read_contents()["film/a"].sha256 == sha("two two\n")


def test_the_machine_s_own_files_are_never_changed(root):
    put(root, "film/a", "one\n")
    before = {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in (root / "data").rglob("*") if path.is_file()}
    copy_all(root, "film")
    assert {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in (root / "data").rglob("*") if path.is_file()} == before


def test_a_file_that_changes_while_it_is_copied_is_not_kept(root):
    put(root, "film/a", "one\n")
    drive = drive_of(root)
    work, found = look("film")
    put(root, "film/a", "one and more\n")
    assert drive.copy(work, found.items[0]) == "it changed while it was copied"
    assert not on_drive(root, "film/a").exists() and drive.read_contents() == {}
    assert not (root / "drive/work-backup/partial").exists()


def test_a_file_that_cannot_be_read_is_said_and_nothing_is_kept(root):
    file = put(root, "film/a")
    drive = drive_of(root)
    work, found = look("film")
    file.unlink()
    assert drive.copy(work, found.items[0]) == "it cannot be read: No such file or directory"
    assert not on_drive(root, "film/a").exists()


def test_a_copy_that_reads_back_wrong_is_not_put_in_place(root, monkeypatch):
    put(root, "film/a", "one\n")
    drive = drive_of(root)
    work, found = look("film")
    monkeypatch.setattr(workbackupdrive, "read_back", lambda path: sha("something else"))
    with pytest.raises(DriveFailed, match="^film/a: what was read back from the drive is not what was written"):
        drive.copy(work, found.items[0])
    assert not on_drive(root, "film/a").exists()


@pytest.mark.parametrize("number, words", [(errno.ENOSPC, "the drive is full"), (errno.EIO, "the drive cannot be written: Input/output error")])
def test_a_drive_that_fails_stops_the_run_and_what_was_there_stays(root, monkeypatch, number, words):
    file = put(root, "film/a", "one\n")
    drive = copy_all(root, "film")
    file.write_text("two two\n", encoding="utf-8")
    work, found = look("film")

    def fails(*_args):
        raise OSError(number, os.strerror(number))
    monkeypatch.setattr(workbackupdrive.os, "fsync", fails)
    with pytest.raises(DriveFailed) as failed:
        drive.copy(work, found.items[0])
    assert str(failed.value) == words
    assert on_drive(root, "film/a").read_text(encoding="utf-8") == "one\n"
    assert workbackupdrive.Drive(root / "drive").read_contents()["film/a"].sha256 == sha("one\n")


def test_a_partial_copy_left_by_a_drive_pulled_out_is_cleared_at_the_next_beginning(root):
    drive_of(root)
    (root / "drive/work-backup/partial").write_text("half", encoding="utf-8")
    drive_of(root)
    assert not (root / "drive/work-backup/partial").exists()


# the contents

def test_a_last_line_cut_short_is_passed_over_and_its_file_copied_again(root):
    put(root, "film/a")
    put(root, "film/b")
    copy_all(root, "film")
    contents = root / "drive/work-backup/CONTENTS"
    contents.write_bytes(contents.read_bytes()[:-20])
    assert list(workbackupdrive.Drive(root / "drive").read_contents()) == ["film/a"]


def test_files_copied_after_a_line_cut_short_have_lines_of_their_own(root):
    put(root, "film/a")
    put(root, "film/b")
    copy_all(root, "film")
    contents = root / "drive/work-backup/CONTENTS"
    contents.write_bytes(contents.read_bytes()[:-20])
    drive = drive_of(root)
    work, found = look("film")
    assert drive.copy(work, found.items[1]) is None
    assert list(workbackupdrive.Drive(root / "drive").read_contents()) == ["film/a", "film/b"]


@pytest.mark.parametrize("line", ["nonsense", '{"path": "film/a"}', '{"path": "../../etc/x", "size": 1, "time": 1, "mode": 1, "sha256": "0"}', "[]"])
def test_a_damaged_line_inside_the_contents_is_refused(root, line):
    drive = drive_of(root)
    good = json.dumps({"path": "film/b", "size": 1, "time": 1, "mode": 420, "sha256": "0" * 64})
    (root / "drive/work-backup/CONTENTS").write_text(f"{good}\n{line}\n{good}\n", encoding="utf-8")
    with pytest.raises(DriveFailed, match="^work-backup/CONTENTS on the drive is damaged at line 2"):
        drive.read_contents()


def test_finishing_writes_the_contents_afresh_one_line_a_file(root):
    file = put(root, "film/a", "one\n")
    drive = copy_all(root, "film")
    file.write_text("two two\n", encoding="utf-8")
    work, found = look("film")
    drive.copy(work, found.items[0])
    assert len((root / "drive/work-backup/CONTENTS").read_text(encoding="utf-8").splitlines()) == 2
    drive.finish()
    assert len((root / "drive/work-backup/CONTENTS").read_text(encoding="utf-8").splitlines()) == 1
    assert workbackupdrive.Drive(root / "drive").read_contents()["film/a"].size == 8


# removing

def test_a_removal_takes_the_file_its_line_and_the_folders_left_empty(root):
    put(root, "film/takes/a")
    put(root, "film/b")
    drive = copy_all(root, "film")
    drive.remove("film/takes/a")
    assert not on_drive(root, "film/takes").exists() and on_drive(root, "film/b").exists()
    assert list(drive.read_contents()) == ["film/b"]


def test_a_removal_of_what_is_not_there_only_takes_its_line(root):
    put(root, "film/a")
    drive = copy_all(root, "film")
    on_drive(root, "film/a").unlink()
    drive.remove("film/a")
    assert drive.read_contents() == {}


# the comparing at the end

def test_a_file_on_the_drive_that_is_not_as_it_was_written_is_found(root):
    for name in ("a", "b", "c", "d"):
        put(root, f"film/{name}", f"{name}\n")
    copy_all(root, "film")
    drive = workbackupdrive.Drive(root / "drive")
    drive.begin()
    on_drive(root, "film/b").write_text("B\n", encoding="utf-8")
    on_drive(root, "film/c").unlink()
    assert drive.check() == [("film/b", "it is not as it was written"), ("film/c", "it is not on the drive")]


def test_a_file_read_back_in_this_run_is_not_read_again(root, monkeypatch):
    put(root, "film/a")
    drive = copy_all(root, "film")
    read = []
    monkeypatch.setattr(workbackupdrive, "read_back", read.append)
    assert (drive.check(), read) == ([], [])


def test_a_damaged_file_is_forgotten_so_that_it_is_copied_again(root):
    put(root, "film/a")
    drive = copy_all(root, "film")
    drive.forget("film/a")
    assert drive.read_contents() == {}
    assert on_drive(root, "film/a").exists()


# a run's record

def test_the_record_of_a_run_is_never_written_over_another(root):
    drive = drive_of(root)
    assert drive.record("2026-12-24T130000Z", ["one"]) == "work-backup/runs/2026-12-24T130000Z.txt"
    with pytest.raises(DriveFailed):
        drive.record("2026-12-24T130000Z", ["two"])
    assert (root / "drive/work-backup/runs/2026-12-24T130000Z.txt").read_text(encoding="utf-8") == "one\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_record_of_a_run_is_on_the_drive_itself_before_it_is_said_to_be(root, monkeypatch):
    """It is the last thing written: "you can unplug it" follows (gardener's Request 108, 5)."""
    drive, reached, real = drive_of(root), [], os.fsync

    def fsync(number):
        reached.append(os.fstat(number).st_ino)
        real(number)
    monkeypatch.setattr(workbackupdrive.os, "fsync", fsync)
    name = drive.record("2026-12-24T130000Z", ["one"])
    assert reached == [(drive.top / name).stat().st_ino, (drive.top / name).parent.stat().st_ino]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_record_that_does_not_reach_the_drive_is_said(root, monkeypatch):
    drive = drive_of(root)

    def fails(_number):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(workbackupdrive.os, "fsync", fails)
    with pytest.raises(DriveFailed, match="runs/2026-12-24T130000Z.txt cannot be written: Input/output error"):
        drive.record("2026-12-24T130000Z", ["one"])
