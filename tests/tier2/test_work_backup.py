"""Tier 2: work-backup, part 3 (Settled 240; PLAN.md, "work-backup"): the command: what it refuses before anything is touched, what a run does and says, and how it ends."""
import collections
import errno
import json
import os
import signal
import sys

import pytest
from conftest import STUBS

from servertools import (
    cleanroomchecks,
    cleanroomsteps,
    serverreadonly,
    workbackup,
    workbackupdrive,
    workbackuplists,
)

WORK = "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n"
ROOT_DISK = "/dev/mapper/ubuntu--vg-ubuntu--lv / ext4 ro,relatime 0 0\n"
BOOT = "/dev/nvme0n1p2 /boot ext4 rw,relatime 0 0\n"
USUAL = ROOT_DISK + BOOT + WORK
DRIVE = {"path": "/dev/sda1", "fstype": "crypto_LUKS", "label": "b01", "model": "PSSD T7", "serial": "S5TX"}
OPENED = ["cryptsetup open /dev/sda1 b01", "mount -o nosuid,nodev,noexec /dev/mapper/b01 /mnt/work-backup"]
SHUT = ["umount /mnt/work-backup", "cryptsetup close b01"]
Room = collections.namedtuple("Room", "total used free")
GIB = 1024 ** 3


class Box:
    def __init__(self, folder, monkeypatch):
        self.folder, root = folder, folder / "root"
        self.root, self.room, self.asked, self.answer = root, Room(1000 * GIB, 0, 1000 * GIB), [], "yes"
        monkeypatch.setattr(serverreadonly, "ROOT", root)
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(workbackup, "room", lambda path: self.room, raising=False)
        monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_000, raising=False)
        monkeypatch.setattr(workbackup, "ask", self.ask, raising=False)
        monkeypatch.setattr(workbackup, "at_a_terminal", lambda: True, raising=False)
        monkeypatch.setenv("CLEANROOM_TEST_DIR", str(folder))
        monkeypatch.setenv("PATH", f"{STUBS / 'cleanroom'}:/usr/bin:/bin")
        self.mounts(USUAL)
        self.drives(DRIVE)
        self.write("etc/work-backup.conf", "NEVER=chat/data\nNEVER=cast/likeness\nALSO=card-queue/usage.log\n")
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

    def drives(self, *found):
        (self.folder / "lsblk.json").write_text(json.dumps({"blockdevices": [{"type": "disk", "pkname": None, **row} for row in found]}), encoding="utf-8")

    def calls(self):
        """What was asked of cryptsetup, mount and umount, and no more since."""
        path = self.folder / "calls"
        found = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        return found

    def fails(self, call):
        (self.folder / "fails").write_text(f"{call}\n", encoding="utf-8")

    def mounts(self, text):
        self.write("proc/mounts", text)

    def release(self, project, listed=None):
        self.write(f"data/work/{project}/releases/abc/README.md", "x\n")
        if listed is not None:
            self.write(f"data/work/{project}/releases/abc/backup.list", listed)
        os.symlink("releases/abc", self.root / f"data/work/{project}/current")

    def on_drive(self):
        files = self.root / "mnt/work-backup/work-backup/files"
        return {str(path.relative_to(files)): path.read_text(encoding="utf-8") for path in sorted(files.rglob("*")) if path.is_file()}

    def drive_untouched(self):
        """Nothing of ours is on the drive, and it is locked and not mounted."""
        return not (self.root / "mnt/work-backup/work-backup").exists() and self.locked()

    def locked(self):
        return not (self.root / "dev/mapper/b01").exists() and "work-backup" not in (self.root / "proc/mounts").read_text(encoding="utf-8")


@pytest.fixture
def box(tmp_path, monkeypatch):
    return Box(tmp_path, monkeypatch)


def run(*flags, code="b01"):
    return workbackup.main(["--drive", code, *flags])


def said(capfd):
    out = capfd.readouterr()
    assert all(line.startswith("work-backup: ") for line in (out.out + out.err).splitlines())
    return [line[len("work-backup: "):] for line in out.out.splitlines()], [line[len("work-backup: "):] for line in out.err.splitlines()]


def first(box, capfd):
    """A drive with a first backup on it."""
    assert run("--new-drive") == 0
    capfd.readouterr()
    box.calls()


ALL = {"card-queue/usage.log": "used\n", "film/takes/a.mp4": "aaa\n", "film/takes/best/b.mp4": "bb\n"}


# a run

def test_a_first_run_copies_what_is_named_and_nothing_else(box, capfd):
    assert run("--new-drive") == 0
    out, err = said(capfd)
    assert box.on_drive() == ALL and err == []
    assert box.calls() == OPENED + SHUT and box.locked()
    assert out == [
        "ok: private drives since the start: none (expected none)",
        "ok: /data/work: one plain disk, /dev/nvme1n1p1 (expected one plain disk)",
        "ok: the backup drive: b01, encrypted, PSSD T7, S5TX (expected one, encrypted, and none of the machine's own disks)",
        "type the passphrase of b01: nothing is shown as you type",
        "b01 is unlocked",
        "ok: the list of film: 1 path (expected a list that can be used)",
        "to note: never copied, by /etc/work-backup.conf: cast/likeness, chat/data",
        "to note: not copied, as nothing names them: cast, chat, hf",
        "to copy: 3 new, 0 changed, 12 B; 0 as they were; the drive has 1000.0 GiB free",
        "  new: card-queue/usage.log", "  new: film/takes/a.mp4", "  new: film/takes/best/b.mp4",
        "ok: copied and read back: 3 files, 12 B (expected 3 files)",
        "ok: the files that were on the drive already: 0 read and compared (expected as they were written)",
        "on the drive now: 3 files, 12 B; 1000.0 GiB free",
        "work-backup passed: 6 ok, 2 to note",
        "the record of this run is on the drive, in work-backup/runs/2027-01-15T080000Z.txt",
        "b01 is locked: you can unplug it"]


def test_the_record_on_the_drive_is_what_was_said(box, capfd):
    first(box, capfd)
    text = (box.root / "mnt/work-backup/work-backup/runs/2027-01-15T080000Z.txt").read_text(encoding="utf-8")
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
    assert out[-2:] == ["--dry-run: nothing was copied", "b01 is locked: you can unplug it"]
    assert box.calls() == [OPENED[0], "mount -o ro,nosuid,nodev,noexec /dev/mapper/b01 /mnt/work-backup", *SHUT]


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


def test_the_settings_may_name_one_file_that_no_list_may(box, capfd):
    box.release("music", "# nothing\n")
    box.write("data/work/music/models/RECORD.jsonl", "loads\n")
    box.write("data/work/music/models/big.bin", "big\n")
    box.write("etc/work-backup.conf", "NEVER=chat/data\nALSO=card-queue/usage.log\nALSO=music/models/RECORD.jsonl\n")
    assert run("--new-drive") == 0
    assert box.on_drive() == {**ALL, "music/models/RECORD.jsonl": "loads\n"}
    assert "ok: the list of music: 0 paths (expected a list that can be used)" in said(capfd)[0]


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


def test_an_odd_name_is_copied_and_said_on_one_line(box, capfd):
    box.write("data/work/film/takes/new\nline", "x\n")
    assert run("--new-drive") == 0
    assert "  new: film/takes/new\\nline" in said(capfd)[0]
    assert box.on_drive() == {**ALL, "film/takes/new\nline": "x\n"}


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
    (box.root / "mnt/work-backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    assert run() == 1
    assert "NOT OK: film/takes/a.mp4: on the drive: it is not as it was written: run this again, and it is copied afresh (expected as it was written)" in said(capfd)[0]
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_002)
    assert run() == 0
    assert box.on_drive() == ALL


def test_a_file_damaged_on_the_drive_that_the_machine_has_no_more_is_said_each_time(box, capfd, monkeypatch):
    first(box, capfd)
    (box.root / "mnt/work-backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")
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
    assert box.asked == ["work-backup: take these 1 file, 4 B off the drive? 1 file of them is gone from the machine, so this may be the last copy. Type yes: "]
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


def test_a_folder_that_became_a_file_waits_for_the_deletions(box, capfd, monkeypatch):
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    (box.root / "data/work/film/takes/best/b.mp4").unlink()
    (box.root / "data/work/film/takes/best").rmdir()
    box.write("data/work/film/takes/best", "a file now\n")
    assert run() == 1
    assert ("NOT OK: film/takes/best: not copied: film/takes/best/b.mp4 is in its way, on the drive from before: --allow-deletions takes it off "
            "(expected copied)") in said(capfd)[0]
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

def refused(box, capfd, line, *flags, code="b01", asked=()):
    """Refused for this one line alone, the drive never unlocked (or, with `asked`, locked again)."""
    box.calls()
    assert run(*(flags or ("--new-drive",)), code=code) == 3
    out, err = said(capfd)
    assert box.drive_untouched() and box.calls() == list(asked)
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
    box.mounts(ROOT_DISK + BOOT + mounts)
    assert run("--new-drive") == 3
    assert f"NOT OK: /data/work: {words} (expected one plain disk)" in said(capfd)[0]
    assert box.drive_untouched()


DRIVE_WORDS = "(expected one, encrypted, and none of the machine's own disks)"


@pytest.mark.parametrize("drives, words", [
    ([], "no drive has the label b01: is it plugged in?"),
    ([dict(DRIVE, fstype="exfat")], "b01 is NOT encrypted (exfat)"),
    ([dict(DRIVE, fstype=None)], "b01 is NOT encrypted (nothing on it)"),
    ([DRIVE, dict(DRIVE, path="/dev/sdb1")], "2 drives have the label b01"),
    ([dict(DRIVE, path="/dev/nvme0n1p5")], "/dev/nvme0n1p5 is on one of the machine's own disks"),
])
def test_a_drive_that_is_not_the_backup_drive_is_never_unlocked(box, capfd, drives, words):
    box.drives(*drives)
    refused(box, capfd, f"the backup drive: {words} {DRIVE_WORDS}")


def test_a_drive_left_unlocked_by_a_run_that_was_killed_waits_for_a_restart(box, capfd):
    box.write("dev/mapper/b01", "")
    assert run() == 3
    assert (f"NOT OK: the backup drive: b01 is unlocked already, by a run that was cut off: restart the machine, then run this again {DRIVE_WORDS}") in said(capfd)[0]
    assert box.calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_wrong_passphrase_is_refused(box, capfd):
    box.fails("cryptsetup open")
    assert run("--new-drive") == 3
    assert capfd.readouterr().err == "cryptsetup: for the test\nwork-backup: b01 was not unlocked; nothing was changed\n"     # the first line is cryptsetup's own
    assert box.calls() == [OPENED[0], "cryptsetup status b01"]


def test_a_drive_that_cannot_be_mounted_is_locked_again(box, capfd):
    box.fails("mount -o")
    assert run("--new-drive") == 3
    assert said(capfd)[1] == ["mount: for the test; nothing was changed"]
    assert box.calls() == [*OPENED, SHUT[1]] and box.locked()


def test_a_drive_with_another_filesystem_inside_is_refused_and_locked(box, capfd):
    (box.folder / "fstype").write_text("vfat", encoding="utf-8")
    refused(box, capfd, "what is on b01: vfat (expected ext4)", asked=OPENED + SHUT)


def test_a_drive_never_used_for_this_needs_a_word(box, capfd):
    refused(box, capfd, "what is on b01: no backup of ours: is it the right drive? For a new one, give --new-drive (expected a backup of ours)", "--allow-deletions", asked=OPENED + SHUT)


def test_new_drive_on_a_drive_that_has_a_backup_is_refused(box, capfd):
    first(box, capfd)
    assert run("--new-drive") == 3
    assert "NOT OK: what is on b01: a backup of ours already: leave --new-drive out (expected none, for a new drive)" in said(capfd)[0]
    assert box.on_drive() == ALL and box.locked()


def test_a_run_needs_a_terminal_for_the_passphrase(box, capfd, monkeypatch):
    monkeypatch.setattr(workbackup, "at_a_terminal", lambda: False)
    assert run("--new-drive") == 3
    assert said(capfd)[1] == ["the passphrase must be typed at a terminal, with nothing piped into work-backup or out of it, or it could be seen; nothing was changed"]
    assert box.calls() == []


def test_a_drive_that_cannot_be_locked_again_is_said_and_is_4(box, capfd):
    box.fails("cryptsetup close")
    assert run("--new-drive") == 4
    assert said(capfd)[1] == ["b01 is NOT locked (cryptsetup: for the test): restart the machine before anything else, and before you unplug it"]


def test_too_little_room_is_refused_before_anything_is_copied(box, capfd):
    box.room = Room(GIB, GIB, 10)
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert "NOT OK: room on the drive: 10 B free (expected 64.0 MiB for this run)" in out
    assert err == ["refused: nothing was changed"] and box.drive_untouched()


MIB = 1024 ** 2


@pytest.mark.parametrize("free, code", [(64 * MIB + 5 * 4096, 0), (64 * MIB + 5 * 4096 - 1, 3)])
def test_changed_files_need_what_they_grow_by_and_the_biggest_old_copy_once(box, capfd, monkeypatch, free, code):
    for name in ("a", "b"):
        box.write(f"data/work/film/takes/{name}", "x" * 4096)
    first(box, capfd)
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_001)
    for name in ("a", "b"):                     # 2 pieces of 4096 for the new file, 1 for what each of the two grows by, 1 for an old copy still there
        box.write(f"data/work/film/takes/{name}", "y" * 8192)
    box.write("data/work/film/takes/new", "n" * 8192)
    box.room = Room(GIB, 0, free)
    assert run() == code


def test_the_disk_s_own_lost_and_found_is_not_named(box, capfd):
    (box.root / "data/work/lost+found").mkdir()
    assert run("--new-drive", "--dry-run") == 0
    assert not any("lost+found" in line for line in said(capfd)[0])


def test_wrong_settings_refuse(box, capfd):
    (box.root / "etc/work-backup.conf").unlink()
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert out == [] and box.calls() == [] and err[0].startswith("there is no /etc/work-backup.conf: ") and err[0].endswith("; nothing was changed")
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
    assert box.locked()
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


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_a_closed_window_or_a_kill_ends_it_with_the_drive_locked(box, capfd, monkeypatch, number):
    monkeypatch.setattr(workbackupdrive.Drive, "copy", lambda *_args: os.kill(os.getpid(), number))
    before = signal.getsignal(number)
    assert run("--new-drive") == 4
    assert box.calls() == OPENED + SHUT and box.locked()
    assert signal.getsignal(number) == before


def test_whatever_goes_wrong_the_drive_is_locked(box, monkeypatch):
    def broken(*_args):
        raise RuntimeError("a fault of ours")
    monkeypatch.setattr(workbackupdrive.Drive, "copy", broken)
    with pytest.raises(RuntimeError):
        run("--new-drive")
    assert box.calls() == OPENED + SHUT and box.locked()


# the drive is said to be locked only when it is (gardener's Request 12)

LOCKED = "b01 is locked: you can unplug it"
NOT_LOCKED = "b01 is NOT locked ({}): restart the machine before anything else, and before you unplug it"
STOPS = [signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT]


def stop(number=signal.SIGINT):
    assert signal.getsignal(number) != signal.SIG_DFL, "not heard: it would end Python at once, and pytest with it"
    os.kill(os.getpid(), number)


def stop_when_said(monkeypatch, words, number=signal.SIGINT):
    """The signal comes as this line is said."""
    real = workbackup.Report.say

    def say(self, line):
        real(self, line)
        if line == words:
            stop(number)
    monkeypatch.setattr(workbackup.Report, "say", say)


def stop_after(monkeypatch, step):
    """Ctrl-C comes just after this step of cleanroom's, before anything else."""
    real = getattr(cleanroomsteps, step)

    def stepped(*args):
        real(*args)
        stop()
    monkeypatch.setattr(cleanroomsteps, step, stepped)


def stop_as_the_locking_starts(monkeypatch, number):
    """The signal comes at the first moment that signals are to be ignored."""
    real, sent = signal.signal, []

    def setting(which, handler):
        if handler == signal.SIG_IGN and which in STOPS and not sent:
            sent.append(which)
            stop(number)
        return real(which, handler)
    monkeypatch.setattr(signal, "signal", setting)


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_as_the_drive_is_said_to_be_unlocked_locks_it(box, capfd, monkeypatch, number):
    before = [signal.getsignal(one) for one in STOPS]
    stop_when_said(monkeypatch, "b01 is unlocked", number)
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert box.calls() == OPENED + SHUT and box.drive_untouched()
    assert out[-1] == LOCKED and err == ["stopped by hand; nothing was changed"]
    assert [signal.getsignal(one) for one in STOPS] == before


def test_a_stop_just_after_the_mount_unmounts_and_locks(box, capfd, monkeypatch):
    stop_after(monkeypatch, "mount")
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert box.calls() == OPENED + SHUT and box.locked()
    assert out[-1] == LOCKED and err == ["stopped by hand; nothing was changed"]


def test_a_stop_just_after_the_unlocking_asks_cryptsetup_and_locks(box, capfd, monkeypatch):
    stop_after(monkeypatch, "unlock")
    assert run("--new-drive") == 3
    assert box.calls() == [OPENED[0], "cryptsetup status b01", SHUT[1]] and box.locked()
    assert said(capfd)[0][-1] == LOCKED


def test_a_stop_at_the_passphrase_has_nothing_to_lock_and_says_nothing_of_a_lock(box, capfd, monkeypatch):
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *_args: stop())
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert box.calls() == ["cryptsetup status b01"]
    assert out[-1] == "type the passphrase of b01: nothing is shown as you type" and err == ["stopped by hand; nothing was changed"]


def test_an_unlocking_cut_off_that_nobody_can_tell_the_end_of_is_not_locked(box, capfd, monkeypatch):
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *_args: stop())
    box.fails("cryptsetup status")
    assert run("--new-drive") == 4
    out, err = said(capfd)
    assert LOCKED not in out and err[-1] == NOT_LOCKED.format("cryptsetup: for the test")


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_as_the_locking_starts_does_not_leave_the_drive_unlocked(box, capfd, monkeypatch, number):
    stop_as_the_locking_starts(monkeypatch, number)
    assert run("--new-drive") == 4
    out, err = said(capfd)
    assert box.calls() == OPENED + SHUT and box.locked() and box.on_drive() == ALL
    assert out[-1] == LOCKED and err == ["stopped by hand at the end; what is on the drive is whole: run this again"]


def test_a_second_stop_as_the_locking_starts_does_not_leave_the_drive_unlocked(box, capfd, monkeypatch):
    monkeypatch.setattr(workbackupdrive.Drive, "copy", lambda *_args: stop())
    stop_as_the_locking_starts(monkeypatch, signal.SIGTERM)
    assert run("--new-drive") == 4
    assert box.calls() == OPENED + SHUT and box.locked()
    assert said(capfd)[0][-1] == LOCKED


@pytest.mark.parametrize("call, words", [("umount", "umount: for the test"), ("cryptsetup close", "cryptsetup: for the test")])
def test_a_drive_that_cannot_be_locked_after_a_stop_is_never_said_to_be(box, capfd, monkeypatch, call, words):
    stop_when_said(monkeypatch, "b01 is unlocked")
    box.fails(call)
    assert run("--new-drive") == 4
    out, err = said(capfd)
    assert LOCKED not in out and err[-1] == NOT_LOCKED.format(words)


def test_a_drive_whose_mapping_went_away_by_itself_is_not_said_to_be_locked(box, capfd, monkeypatch):
    real = workbackup.Run.finish

    def finish(self):
        (box.root / "dev/mapper/b01").unlink()
        return real(self)
    monkeypatch.setattr(workbackup.Run, "finish", finish)
    assert run("--new-drive") == 4
    out, err = said(capfd)
    assert LOCKED not in out and err[-1].startswith("b01 is NOT locked (")


def test_a_drive_that_could_not_be_mounted_is_said_to_be_locked(box, capfd):
    box.fails("mount -o")
    assert run("--new-drive") == 3
    assert said(capfd)[0][-1] == LOCKED


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_after_the_locking_changes_nothing(box, capfd, monkeypatch, number):
    stop_when_said(monkeypatch, LOCKED, number)
    try:
        code = run("--new-drive")
    except KeyboardInterrupt:
        code = "a KeyboardInterrupt, which would end pytest too"
    assert code == 0
    assert box.locked() and said(capfd)[1] == []


def test_what_something_else_mounted_there_is_left_alone(box, capfd, monkeypatch):
    box.mounts(USUAL + "/dev/sdz1 /mnt/work-backup ext4 rw 0 0\n")
    stop_after(monkeypatch, "unlock")
    assert run("--new-drive") == 3
    assert box.calls() == [OPENED[0], "cryptsetup status b01", SHUT[1]] and said(capfd)[0][-1] == LOCKED


def test_all_the_stops_at_the_same_instant_are_one_and_nothing_of_python_s_is_shown(box, capfd, monkeypatch):
    real, shown = workbackup.Report.say, []

    def say(self, line):
        real(self, line)
        if line == "b01 is unlocked":
            signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
            for number in STOPS:
                stop(number)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)
    monkeypatch.setattr(workbackup.Report, "say", say)
    monkeypatch.setattr(sys, "unraisablehook", lambda fault: shown.append(str(fault.exc_value)))
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert shown == [] and err == ["stopped by hand; nothing was changed"]
    assert box.calls() == OPENED + SHUT and out[-1] == LOCKED


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_while_the_drive_is_being_mounted_is_heard_after_it_and_the_drive_is_locked(box, capfd, monkeypatch, number):
    real = cleanroomsteps.mount

    def mounting(*args):
        stop(number)
        real(*args)
    monkeypatch.setattr(cleanroomsteps, "mount", mounting)
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert box.calls() == OPENED + SHUT and box.locked()
    assert out[-1] == LOCKED and "b01 is unlocked" not in out and err == ["stopped by hand; nothing was changed"]
    assert signal.pthread_sigmask(signal.SIG_BLOCK, []) & set(STOPS) == set()


def test_a_cryptsetup_that_is_cut_off_is_waited_for_until_it_is_gone(monkeypatch):
    did = []

    class Cryptsetup:
        def __init__(self, argv):
            did.append(argv)

        def __enter__(self):
            return self

        def __exit__(self, *_ended):
            pass

        def communicate(self, *_args, **_kwargs):
            self.wait()

        def wait(self, *_limit):
            did.append("wait")
            if did.count("wait") == 1:
                raise KeyboardInterrupt

        def terminate(self):
            did.append("terminate")
    monkeypatch.setattr(cleanroomsteps.subprocess, "Popen", Cryptsetup)
    with pytest.raises(KeyboardInterrupt):
        cleanroomsteps.unlock("/dev/sda1", "b01")
    assert did == [["cryptsetup", "open", "/dev/sda1", "b01"], "wait", "terminate", "wait"]


# only what is known is said, and the deletions can make room (gardener's Request 14)

def later(monkeypatch, second=1):
    monkeypatch.setattr(workbackup, "now", lambda: 1_800_000_000 + second)


def test_a_damaged_file_whose_project_was_not_looked_at_is_not_called_lost(box, capfd, monkeypatch):
    first(box, capfd)
    later(monkeypatch)
    (box.root / "mnt/work-backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")
    box.write("data/work/film/releases/abc/backup.list", "/takes\n")
    assert run() == 1
    out, _ = said(capfd)
    assert ("NOT OK: film/takes/a.mp4: on the drive: it is not as it was written, and it is not among what is copied now: the machine may still have it "
            "(expected as it was written)") in out
    assert not any("lost" in line for line in out)


def test_a_file_taken_out_of_its_list_is_not_said_to_be_gone(box, capfd, monkeypatch):
    first(box, capfd)
    later(monkeypatch)
    box.write("data/work/film/releases/abc/backup.list", "takes/best\n")
    assert run() == 0
    out, _ = said(capfd)
    assert "to note: not among what is copied now, and kept on the drive: 1 file, 4 B (--allow-deletions takes them off)" in out
    assert "  not copied now: film/takes/a.mp4" in out and not any("gone" in line for line in out)
    assert box.on_drive() == ALL


def test_what_is_gone_and_what_is_only_not_copied_now_are_told_apart(box, capfd, monkeypatch):
    first(box, capfd)
    later(monkeypatch)
    box.write("data/work/film/releases/abc/backup.list", "takes/none\n")
    (box.root / "data/work/film/takes/a.mp4").unlink()
    box.answer = "no"
    assert run("--allow-deletions") == 0
    out, _ = said(capfd)
    assert box.asked == ["work-backup: take these 2 files, 7 B off the drive? 1 file of them is gone from the machine, so this may be the last copy. Type yes: "]
    assert "  gone: film/takes/a.mp4" in out and "  not copied now: film/takes/best/b.mp4" in out
    assert "to note: gone from the machine, and kept on the drive, as yes was not typed: 1 file, 4 B" in out
    assert "to note: not among what is copied now, and kept on the drive, as yes was not typed: 1 file, 3 B" in out


def test_the_question_does_not_say_that_a_barred_file_is_gone(box, capfd, monkeypatch):
    first(box, capfd)
    later(monkeypatch)
    box.write("etc/work-backup.conf", "NEVER=film/takes/best\nALSO=card-queue/usage.log\n")
    assert run("--allow-deletions") == 0
    assert box.asked == ["work-backup: take these 1 file, 3 B off the drive? Type yes: "]
    assert "film/takes/best/b.mp4" not in box.on_drive()


def little_room(box, monkeypatch, after=1000 * GIB):
    """A drive with no room, until a.mp4 is off it; and a new file to copy."""
    monkeypatch.setattr(workbackup, "room", lambda _path: Room(1000 * GIB, 0, 10 if "film/takes/a.mp4" in box.on_drive() else after))
    box.write("data/work/film/takes/new.mp4", "new\n")


def test_the_deletions_make_room_and_the_run_goes_on(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    little_room(box, monkeypatch)
    assert run("--allow-deletions") == 0
    assert box.on_drive() == {"card-queue/usage.log": "used\n", "film/takes/best/b.mp4": "bb\n", "film/takes/new.mp4": "new\n"}
    assert "ok: taken off the drive: 1 file (expected 1 file)" in said(capfd)[0]


def test_too_little_room_after_a_deletion_is_not_said_to_have_changed_nothing(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    little_room(box, monkeypatch, after=20)
    assert run("--allow-deletions") == 4
    out, err = said(capfd)
    assert "NOT OK: room on the drive: 20 B free (expected 64.0 MiB for this run)" in out
    assert err == ["stopped half way: there is too little room on the drive; what is on the drive is whole: put it right, and run this again: it goes on from here"]
    assert "film/takes/a.mp4" not in box.on_drive() and "film/takes/new.mp4" not in box.on_drive() and box.locked()


def test_too_little_room_and_no_yes_is_refused_with_nothing_changed(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    little_room(box, monkeypatch)
    box.answer = "no"
    assert run("--allow-deletions") == 3
    out, err = said(capfd)
    assert len(box.asked) == 1 and box.on_drive() == ALL
    assert "NOT OK: room on the drive: 10 B free (expected 64.0 MiB for this run)" in out and err == ["refused: nothing was changed"]


def test_a_dry_run_with_the_flag_counts_the_room_that_the_deletions_would_make(box, capfd, monkeypatch):
    gone(box, capfd, monkeypatch)
    little_room(box, monkeypatch)
    monkeypatch.setattr(workbackup, "SPARE", 0)
    assert run("--dry-run") == 3
    assert run("--dry-run", "--allow-deletions") == 0
    assert box.asked == [] and box.on_drive() == ALL


def test_a_drive_that_goes_during_the_comparing_stops_the_run_in_words(box, capfd, monkeypatch):
    first(box, capfd)
    later(monkeypatch)
    (box.root / "mnt/work-backup/work-backup/files/film/takes/a.mp4").write_text("AAA\n", encoding="utf-8")

    def broken(*_args):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(workbackupdrive.Drive, "_write_line", broken)
    assert run() == 4
    assert said(capfd)[1] == ["stopped half way: the drive cannot be written: Input/output error; what is on the drive is whole: put it right, and run this again: it goes on from here"]
    assert box.locked()


def test_a_link_whose_name_is_no_text_is_written_out_and_the_run_ends_well(box, capfd, monkeypatch):
    real = workbackuplists.Work.look

    def look(self, *args):                       # a Mac's disk refuses such a name, so it is put in here
        found = real(self, *args)
        found.links.append("film/takes/caf\udce9")
        return found
    monkeypatch.setattr(workbackuplists.Work, "look", look)
    assert run("--new-drive") == 0
    line = "links, not followed and not copied: film/takes/caf\\udce9"
    assert f"to note: {line}" in said(capfd)[0]
    assert line in (box.root / "mnt/work-backup/work-backup/runs/2027-01-15T080000Z.txt").read_text(encoding="utf-8")


def test_a_link_with_a_newline_and_an_escape_code_in_its_name_is_on_one_line(box, capfd):
    os.symlink("a.mp4", box.root / "data/work/film/takes/two\nlines\x1b[31m")
    assert run("--new-drive") == 0
    assert "to note: links, not followed and not copied: film/takes/two\\nlines\\x1b[31m" in said(capfd)[0]


def test_a_failure_that_names_an_odd_file_is_written_out(capfd):
    assert workbackup.fail("film/caf\udce9: broken", 4) == 4
    assert said(capfd)[1] == ["film/caf\\udce9: broken"]


# Ctrl-Z does not pause it with the drive open

@pytest.mark.parametrize("words", ["type the passphrase of b01: nothing is shown as you type", "b01 is unlocked", LOCKED])
def test_ctrl_z_does_nothing_from_the_passphrase_to_the_lock(box, capfd, monkeypatch, words):
    before = signal.getsignal(signal.SIGTSTP)
    stop_when_said(monkeypatch, words, signal.SIGTSTP)
    assert run("--new-drive") == 0
    out, err = said(capfd)
    assert box.on_drive() == ALL and box.locked() and out[-1] == LOCKED and err == []
    assert signal.getsignal(signal.SIGTSTP) == before


def test_ctrl_z_while_it_copies_does_nothing(box, capfd, monkeypatch):
    real = workbackupdrive.Drive.copy

    def copy(self, *args):
        stop(signal.SIGTSTP)
        return real(self, *args)
    monkeypatch.setattr(workbackupdrive.Drive, "copy", copy)
    assert run("--new-drive") == 0
    assert box.on_drive() == ALL and box.locked()


def test_the_programs_it_starts_pass_over_ctrl_z_too(box, monkeypatch):
    real, seen = cleanroomsteps.unlock, []

    def unlock(*args):
        seen.append(signal.getsignal(signal.SIGTSTP))        # only what is ignored outright is ignored by a program started from here
        return real(*args)
    monkeypatch.setattr(cleanroomsteps, "unlock", unlock)
    assert run("--new-drive") == 0
    assert seen == [signal.SIG_IGN]


# cryptsetup's exit code does not say that the drive is not unlocked (gardener, 27 December 2026)

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_that_is_unlocked_though_cryptsetup_failed_is_locked(box, capfd, monkeypatch):
    real = cleanroomsteps.unlock
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *args: real(*args) and False)
    assert run("--new-drive") == 3
    out, err = said(capfd)
    assert box.locked() and box.calls() == [OPENED[0], "cryptsetup status b01", SHUT[-1]]
    assert out[-1] == LOCKED and err == ["b01 was not unlocked; nothing was changed"]
