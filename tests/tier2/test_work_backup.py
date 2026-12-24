"""Tier 2: work-backup, part 3 (Settled 240; PLAN.md, "work-backup"): the command: what it refuses before anything is touched, what a run does and says, and how it ends."""
import collections
import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from servertools import cleanroomchecks, serverreadonly, workbackup, workbackupdrive

WORK = "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n"
ROOT_DISK = "/dev/mapper/ubuntu--vg-ubuntu--lv / ext4 ro,relatime 0 0\n"
DRIVE = "/dev/sda1 /mnt/backup exfat rw,relatime 0 0\n"
USUAL = ROOT_DISK + WORK + DRIVE
Room = collections.namedtuple("Room", "total used free")
GIB = 1024 ** 3


class Box:
    def __init__(self, root, monkeypatch):
        self.root, self.room, self.asked, self.answer = root, Room(1000 * GIB, 0, 1000 * GIB), [], "yes"
        monkeypatch.setattr(serverreadonly, "ROOT", root)
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(workbackup, "room", lambda path: self.room, raising=False)
        monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_000, raising=False)
        monkeypatch.setattr(workbackup, "ask", self.ask, raising=False)
        self.mounts(USUAL)
        self.write("etc/work-backup.conf", "NEVER=chat/data\nNEVER=cast/likeness\nALSO=card-queue/usage.log\n")
        (root / "mnt/backup").mkdir(parents=True)
        self.write("data/work/card-queue/usage.log", "used\n")
        self.write("data/work/chat/data/words.db", "private\n")
        self.write("data/work/cast/likeness/ana.png", "ana\n")
        self.write("data/work/hf/model.bin", "big\n")
        self.release("film", "takes\n")
        self.write("data/work/film/takes/a.mp4", "aaa\n")
        self.write("data/work/film/takes/best/b.mp4", "bb\n")

    def ask(self, question):
        self.asked.append(question)
        return self.answer

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def mounts(self, text):
        self.write("proc/mounts", text)

    def release(self, project, listed=None):
        self.write(f"data/work/{project}/releases/abc/README.md", "x\n")
        if listed is not None:
            self.write(f"data/work/{project}/releases/abc/backup.list", listed)
        os.symlink("releases/abc", self.root / f"data/work/{project}/current")

    def on_drive(self):
        files = self.root / "mnt/backup/work-backup/files"
        return {str(path.relative_to(files)): path.read_text(encoding="utf-8") for path in sorted(files.rglob("*")) if path.is_file()}

    def drive_untouched(self):
        return list((self.root / "mnt/backup").iterdir()) == []


@pytest.fixture
def box(tmp_path, monkeypatch):
    return Box(tmp_path, monkeypatch)


def run(*flags, to="/mnt/backup"):
    return workbackup.main(["--to", to, *flags])


def said(capfd):
    out = capfd.readouterr()
    assert all(line.startswith("work-backup: ") for line in (out.out + out.err).splitlines())
    return [line[len("work-backup: "):] for line in out.out.splitlines()], [line[len("work-backup: "):] for line in out.err.splitlines()]


def first(box, capfd):
    """A drive with a first backup on it."""
    assert run("--new-drive") == 0
    capfd.readouterr()


ALL = {"card-queue/usage.log": "used\n", "film/takes/a.mp4": "aaa\n", "film/takes/best/b.mp4": "bb\n"}


# a run

def test_a_first_run_copies_what_is_named_and_nothing_else(box, capfd):
    assert run("--new-drive") == 0
    out, err = said(capfd)
    assert box.on_drive() == ALL and err == []
    assert out == [
        "ok: private drives since the start: none (expected none)",
        "ok: /data/work: one plain disk, /dev/nvme1n1p1 (expected one plain disk)",
        "ok: the backup drive: /dev/sda1, exfat (expected a plain drive of its own, that can be written)",
        "ok: the list of film: 1 path (expected a list that can be used)",
        "to note: never copied, by /etc/work-backup.conf: cast/likeness, chat/data",
        "to note: not copied, as nothing names them: cast, chat, hf",
        "to copy: 3 new, 0 changed, 12 B; 0 as they were; the drive has 1000.0 GiB free",
        "  new: card-queue/usage.log", "  new: film/takes/a.mp4", "  new: film/takes/best/b.mp4",
        "ok: copied and read back: 3 files, 12 B (expected 3 files)",
        "ok: the files that were on the drive already: 0 read and compared (expected as they were written)",
        "on the drive now: 3 files, 12 B; 1000.0 GiB free",
        "work-backup passed: 6 ok, 2 to note",
        "the record of this run is on the drive, in work-backup/runs/2027-01-15T080000Z.txt: you can unmount the drive now"]


def test_the_record_on_the_drive_is_what_was_said(box, capfd):
    first(box, capfd)
    text = (box.root / "mnt/backup/work-backup/runs/2027-01-15T080000Z.txt").read_text(encoding="utf-8")
    assert "to copy: 3 new, 0 changed, 12 B" in text and text.endswith("work-backup passed: 6 ok, 2 to note\n")
    assert "  new: film/takes/a.mp4\n" in text


def test_a_second_run_copies_only_what_changed_and_compares_the_rest(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    box.write("data/work/film/takes/a.mp4", "longer\n")
    assert run() == 0
    out, _ = said(capfd)
    assert "to copy: 0 new, 1 changed, 7 B; 2 as they were; the drive has 1000.0 GiB free" in out
    assert "ok: copied and read back: 1 file, 7 B (expected 1 file)" in out
    assert "ok: the files that were on the drive already: 2 read and compared (expected as they were written)" in out
    assert box.on_drive()["film/takes/a.mp4"] == "longer\n"


def test_a_dry_run_says_what_would_be_done_and_writes_nothing(box, capfd):
    assert run("--new-drive", "--dry-run") == 0
    out, _ = said(capfd)
    assert box.drive_untouched()
    assert "to copy: 3 new, 0 changed, 12 B; 0 as they were; the drive has 1000.0 GiB free" in out
    assert "  new: film/takes/a.mp4" in out
    assert out[-1] == "--dry-run: nothing was copied"


def test_a_long_list_of_names_is_cut_on_the_screen_and_whole_in_the_record(box, capfd):
    for number in range(30):
        box.write(f"data/work/film/takes/n{number:02}", "x\n")
    assert run("--new-drive", "--dry-run") == 0
    out, _ = said(capfd)
    assert sum(line.startswith("  new: ") for line in out) == 21
    assert "  new: and 13 more" in out


# what is not copied, and is said

def test_a_wrong_list_leaves_its_project_out_and_the_others_are_copied(box, capfd):
    box.release("music", "songs\n../film\n")
    box.write("data/work/music/songs/s", "la\n")
    assert run("--new-drive") == 1
    out, _ = said(capfd)
    assert "NOT OK: the list of music: line 2: '../film' is not a path inside the project's own folder, such as results (expected a list that can be used)" in out
    assert box.on_drive() == ALL
    assert "work-backup NOT passed: 1 not ok, 6 ok, 2 to note" in out


def test_a_list_that_names_a_likeness_is_refused(box, capfd):
    box.release("cast", "library\nlikeness\n")
    box.write("data/work/cast/library/l", "x\n")
    assert run("--new-drive") == 1
    out, _ = said(capfd)
    assert any(line.startswith("NOT OK: the list of cast: line 2: likeness: never copied, by /etc/work-backup.conf") for line in out)
    assert box.on_drive() == ALL


def test_a_project_with_no_list_is_named(box, capfd):
    box.release("bench")
    assert run("--new-drive") == 0
    assert "to note: projects with no backup.list, so not copied: bench" in said(capfd)[0]


def test_what_was_left_out_of_a_listed_folder_is_said(box, capfd):
    os.symlink("a.mp4", box.root / "data/work/film/takes/way")
    os.mkfifo(box.root / "data/work/film/takes/pipe")
    box.write("data/work/film/releases/abc/backup.list", "takes\nnot-there\n")
    assert run("--new-drive") == 0
    out, _ = said(capfd)
    assert "to note: named but not there: film/not-there" in out
    assert "to note: links, not followed and not copied: film/takes/way" in out
    assert "to note: neither files nor folders, not copied: film/takes/pipe" in out


def test_a_never_that_is_not_there_is_said_as_it_may_be_mistyped(box, capfd):
    box.write("etc/work-backup.conf", "NEVER=chat/dtaa\n")
    assert run("--new-drive") == 0
    assert "to note: NEVER names what is not there (mistyped?): chat/dtaa" in said(capfd)[0]


def test_a_name_the_drive_cannot_hold_is_not_ok_and_the_rest_is_copied(box, capfd):
    box.write("data/work/film/takes/10:30.mp4", "x\n")
    assert run("--new-drive") == 1
    out, _ = said(capfd)
    assert "NOT OK: film/takes/10:30.mp4: not copied: ':' in a name (expected a name the drive can hold)" in out
    assert box.on_drive() == ALL


def test_a_file_that_changes_meanwhile_is_not_ok(box, capfd, monkeypatch):
    real = workbackupdrive.Drive.copy

    def copy(self, work, item):
        if item.path == "film/takes/a.mp4":
            box.write("data/work/film/takes/a.mp4", "it goes on\n")
        return real(self, work, item)
    monkeypatch.setattr(workbackupdrive.Drive, "copy", copy)
    assert run("--new-drive") == 1
    out, _ = said(capfd)
    assert "NOT OK: film/takes/a.mp4: not copied: it changed while it was copied (expected copied)" in out
    assert "NOT OK: copied and read back: 2 files, 8 B (expected 3 files)" in out


def test_a_file_damaged_on_the_drive_is_not_ok_and_copied_again_next_time(box, capfd, monkeypatch):
    first(box, capfd)
    (box.root / "mnt/backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    assert run() == 1
    assert "NOT OK: film/takes/a.mp4: on the drive: it is not as it was written: run this again, and it is copied afresh (expected as it was written)" in said(capfd)[0]
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_002)
    assert run() == 0
    assert box.on_drive() == ALL


def test_a_file_damaged_on_the_drive_that_the_machine_has_no_more_is_said_each_time(box, capfd, monkeypatch):
    first(box, capfd)
    (box.root / "mnt/backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")
    (box.root / "data/work/film/takes/a.mp4").unlink()
    for second in (1, 2):
        monkeypatch.setattr(workbackup, "now", lambda second=second: 1_800_000_000 + second)
        assert run() == 1
        assert ("NOT OK: film/takes/a.mp4: on the drive: it is not as it was written, and the machine has it no more: this file is lost "
                "(expected as it was written)") in said(capfd)[0]


# gone from the machine

def gone(box, capfd, monkeypatch):
    first(box, capfd)
    (box.root / "data/work/film/takes/a.mp4").unlink()
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)


def test_a_file_gone_from_the_machine_stays_and_is_listed(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    assert run() == 0
    out, _ = said(capfd)
    assert "to note: gone from the machine, and kept on the drive: 1 file, 4 B (--allow-deletions takes them off)" in out
    assert "  gone: film/takes/a.mp4" in out
    assert box.on_drive() == ALL and box.asked == []


def test_a_file_gone_is_taken_off_with_the_flag_and_a_yes(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    assert run("--allow-deletions") == 0
    out, _ = said(capfd)
    assert box.asked == ["work-backup: take these 1 file, 4 B off the drive? They are nowhere else. Type yes: "]
    assert "ok: taken off the drive: 1 file (expected 1 file)" in out
    assert "film/takes/a.mp4" not in box.on_drive()


def test_a_file_gone_stays_without_a_yes(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    box.answer = "y"
    assert run("--allow-deletions") == 0
    assert "to note: gone from the machine, and kept on the drive, as yes was not typed: 1 file, 4 B" in said(capfd)[0]
    assert box.on_drive() == ALL


def test_a_dry_run_never_asks_or_removes(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    assert run("--allow-deletions", "--dry-run") == 0
    assert box.asked == [] and box.on_drive() == ALL


def test_a_project_whose_list_is_wrong_now_loses_nothing_on_the_drive(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    box.write("data/work/film/releases/abc/backup.list", "/takes\n")
    assert run("--allow-deletions") == 1
    out, _ = said(capfd)
    assert box.asked == [] and box.on_drive() == ALL
    assert not any("0 files" in line and "kept" in line for line in out)
    assert "to note: on the drive from before, of projects not looked at now, and kept: 2 files, 7 B" in out


def test_what_could_not_be_read_now_does_not_count_as_gone(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    (box.root / "data/work/film/takes/best").chmod(0)
    try:
        assert run("--allow-deletions") == 1
    finally:
        (box.root / "data/work/film/takes/best").chmod(0o755)
    out, _ = said(capfd)
    assert "NOT OK: film/takes/best: not copied: Permission denied (expected copied)" in out
    assert box.asked == [] and box.on_drive() == ALL


def test_a_file_that_a_new_name_now_stands_beside_does_not_count_as_gone(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    monkeypatch.setattr(workbackupdrive, "bad_names", lambda paths: [(path, "it differs from another only in capitals") for path in paths if path.endswith("a.mp4")])
    assert run("--allow-deletions") == 1
    assert box.asked == [] and box.on_drive() == ALL


def test_a_folder_that_became_a_file_waits_for_the_deletions(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    (box.root / "data/work/film/takes/best/b.mp4").unlink()
    (box.root / "data/work/film/takes/best").rmdir()
    box.write("data/work/film/takes/best", "a file now\n")
    assert run() == 1
    assert ("NOT OK: film/takes/best: not copied: film/takes/best/b.mp4 is in its way, on the drive from before: --allow-deletions takes it off "
            "(expected a name the drive can hold)") in said(capfd)[0]
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_002)
    assert run("--allow-deletions") == 0
    assert box.on_drive()["film/takes/best"] == "a file now\n"


def test_a_file_that_became_a_folder_waits_for_the_deletions(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    (box.root / "data/work/film/takes/a.mp4").unlink()
    box.write("data/work/film/takes/a.mp4/part", "p\n")
    assert run() == 1
    assert any(line.startswith("NOT OK: film/takes/a.mp4/part: not copied: film/takes/a.mp4 is in its way") for line in said(capfd)[0])
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_002)
    assert run("--allow-deletions") == 0


def test_what_is_on_the_drive_and_never_to_be_copied_now_is_not_ok_until_it_is_taken_off(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    box.write("etc/work-backup.conf", "NEVER=film/takes/best\nALSO=card-queue/usage.log\n")
    assert run() == 1
    assert ("NOT OK: on the drive, though /etc/work-backup.conf says never: 1 file, 3 B: film/takes/best/b.mp4: --allow-deletions takes it off "
            "(expected none)") in said(capfd)[0]
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_002)
    assert run("--allow-deletions") == 0
    assert "film/takes/best/b.mp4" not in box.on_drive()


# what is refused, with nothing touched

def refused(box, capfd, line, *flags, to="/mnt/backup"):
    assert run(*(flags or ("--new-drive",)), to=to) == 3
    out, err = said(capfd)
    assert box.drive_untouched()
    assert [one for one in out if one.startswith("NOT OK")] == [f"NOT OK: {line}"] and err == ["refused: nothing was changed"]


def test_a_private_drive_that_is_open_refuses(box, capfd):
    box.mounts(USUAL + "/dev/mapper/c07 /mnt/client/c07 ext4 rw 0 0\n")
    refused(box, capfd, "private drives since the start: c07 is open at /mnt/client/c07: close it, and restart the machine (expected none)")


def test_a_private_drive_opened_since_the_start_refuses(box, capfd):
    box.write(cleanroomchecks.OPENED.lstrip("/"), "c07\n")
    refused(box, capfd, "private drives since the start: c07 was open: restart the machine first (expected none)")


@pytest.mark.parametrize("mounts, words", [
    (WORK + "overlay /data/work overlay rw 0 0\n", "2 things are mounted there"),
    ("overlay /data/work overlay rw 0 0\n", "overlay (overlay)"),
    ("", "a folder of the system disk"),
    ("/dev/mapper/i01 /data/work ext4 rw 0 0\n", "/dev/mapper/i01 (ext4)"),
])
def test_a_work_folder_that_is_not_one_plain_disk_refuses(box, capfd, mounts, words):
    box.mounts(ROOT_DISK + mounts + DRIVE)
    assert run("--new-drive") == 3
    assert f"NOT OK: /data/work: {words} (expected one plain disk)" in said(capfd)[0]
    assert box.drive_untouched()


EXPECTED = "(expected a plain drive of its own, that can be written)"


@pytest.mark.parametrize("mount, words", [
    ("", "nothing is mounted at /mnt/backup"),
    ("/dev/sda1 /mnt/backup exfat ro,relatime 0 0\n", "/dev/sda1 can only be read: mount it so that it can be written"),
    ("/dev/mapper/backup /mnt/backup ext4 rw 0 0\n", "/dev/mapper/backup is no plain drive"),
    ("tmpfs /mnt/backup tmpfs rw 0 0\n", "tmpfs is no plain drive"),
    ("/dev/nvme1n1p1 /mnt/backup ext4 rw 0 0\n", "/dev/nvme1n1p1 is one of the machine's own disks"),
    ("/dev/nvme0n1p2 /boot ext4 rw 0 0\n/dev/nvme0n1p5 /mnt/backup ext4 rw 0 0\n", "/dev/nvme0n1p5 is one of the machine's own disks"),
    ("/dev/sda1 /mnt/other exfat rw 0 0\n/dev/sda1 /mnt/backup exfat rw 0 0\n/dev/sdb1 /mnt/backup exfat rw 0 0\n", "2 things are mounted there"),
])
def test_a_folder_that_is_no_plain_drive_refuses(box, capfd, mount, words):
    box.mounts(ROOT_DISK + WORK + mount)
    refused(box, capfd, f"the backup drive: {words} {EXPECTED}")


def test_a_drive_never_used_for_this_needs_a_word(box, capfd):
    refused(box, capfd, "the backup drive: /dev/sda1 has no backup of ours on it: is it the right drive? For a new one, give --new-drive " + EXPECTED, "--dry-run")


def test_new_drive_on_a_drive_that_has_a_backup_is_refused(box, capfd):
    first(box, capfd)
    assert run("--new-drive") == 3
    assert f"NOT OK: the backup drive: /dev/sda1 has a backup on it already: leave --new-drive out {EXPECTED}" in said(capfd)[0]
    assert box.on_drive() == ALL


def test_too_little_room_is_refused_before_anything_is_copied(box, capfd):
    box.room = Room(GIB, GIB, 10)
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert "NOT OK: room on the drive: 10 B free (expected 64.4 MiB for this run)" in out
    assert err == ["refused: nothing was changed"] and box.drive_untouched()


def test_wrong_settings_refuse(box, capfd):
    (box.root / "etc/work-backup.conf").unlink()
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert out == [] and err[0].startswith("there is no /etc/work-backup.conf: ") and err[0].endswith("; nothing was changed")
    assert box.drive_untouched()


def test_a_user_who_is_not_root_is_refused(box, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert run("--new-drive") == 3
    assert said(capfd)[1] == ["it needs root: run it with sudo in front; nothing was changed"]


# stopped half way

def test_a_drive_that_fills_up_stops_the_run_and_the_next_one_goes_on(box, capfd, monkeypatch):
    real, count = os.fsync, []

    def full(number):
        count.append(1)
        if len(count) == 4:
            raise OSError(errno.ENOSPC, "No space left on device")
        real(number)
    monkeypatch.setattr(workbackupdrive.os, "fsync", full)
    assert run("--new-drive") == 4
    out, err = said(capfd)
    assert err == ["stopped half way: the drive is full; what is on the drive is whole: put it right, and run this again: it goes on from here"]
    assert not any("passed" in line for line in out)
    monkeypatch.setattr(workbackupdrive.os, "fsync", real)
    assert len(box.on_drive()) in (1, 2)
    assert run() == 0
    assert box.on_drive() == ALL


def test_ctrl_c_stops_it_in_words(box, capfd, monkeypatch):
    def stopped(*_args):
        raise KeyboardInterrupt
    monkeypatch.setattr(workbackupdrive.Drive, "copy", stopped)
    assert run("--new-drive") == 4
    assert said(capfd)[1] == ["stopped half way: stopped by hand; what is on the drive is whole: put it right, and run this again: it goes on from here"]


# the command

@pytest.mark.parametrize("args", [[], ["--to"], ["--t", "/mnt/backup"], ["--to", "backup"], ["--to", "/mnt/../mnt/backup"], ["--to", "/mnt/backup", "--dry"], ["--to", "/data/work"], ["--to", "/data/work/x"]])
def test_wrong_arguments_are_2_and_nothing_is_touched(box, capfd, args):
    assert workbackup.main(args) == 2
    assert box.drive_untouched()


def test_help_names_every_flag_and_exit_code(capfd):
    assert workbackup.main(["--help"]) == 0
    text = capfd.readouterr().out
    for word in ("--to FOLDER", "--new-drive", "--allow-deletions", "--dry-run", "/etc/work-backup.conf", "backup.list", *(f"\n  {code}  " for code in range(5))):
        assert word in text


def test_the_work_backup_file_is_the_program():
    program = Path(workbackup.__file__).parent.parent / "work-backup"
    done = subprocess.run([sys.executable, str(program), "--help"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "")
