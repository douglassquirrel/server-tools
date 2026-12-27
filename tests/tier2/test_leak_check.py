"""Tier 2: leak-check (PLAN.md, Settled 180): whether a word is anywhere on a machine after a session, and what was written since it started. The machine is an invented one under a
folder, with stand-ins for logger and journalctl (tests/stubs/leaks). The mounts are in the shape the throwaway Ubuntu 26.04 machine gave on 20 December 2026."""
import gzip
import io
import os
import sys

import pytest
from conftest import STUBS

from servertools import leakcheck

WORD = "leakmark-7Q2x"
ROOT = "49 1 253:1 / / rw,relatime shared:1 - ext4 /dev/vda1 rw\n"
OTHERS = ("35 49 0:30 / /run rw,nosuid shared:13 - tmpfs tmpfs rw\n42 49 0:7 / /dev rw,nosuid shared:2 - devtmpfs devtmpfs rw\n43 42 0:28 / /dev/shm rw shared:3 - tmpfs tmpfs rw\n"
          "45 49 0:27 / /sys rw shared:5 - sysfs sysfs rw\n54 49 0:26 / /proc rw shared:12 - proc proc rw\n31 49 0:36 / /tmp rw shared:16 - tmpfs tmpfs rw\n"
          "60 49 259:1 / /data/work rw,relatime shared:90 - ext4 /dev/nvme1n1p1 rw\n")
LAYER = ("49 1 0:40 / / rw,relatime shared:1 - overlay LiveOS_rootfs rw,lowerdir=/run/rootfsbase,upperdir=/run/initramfs/overlay/overlayfs\n"
         "70 35 253:1 / /run/rootfsbase ro,relatime shared:99 - ext4 /dev/vda1 ro\n")
STARTED = 1_800_000_000


class Machine:
    def __init__(self, folder, monkeypatch):
        self.folder, self.root, self.monkeypatch = folder, folder / "root", monkeypatch
        monkeypatch.setenv("LEAK_TEST_DIR", str(folder))
        monkeypatch.setenv("PATH", f"{STUBS / 'leaks'}:/usr/bin:/bin")
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(leakcheck, "ROOT", str(self.root))
        for name in ("data/work", "var/log", "var/tmp", "tmp", "dev/shm", "run", "proc/self", "sys"):
            (self.root / name).mkdir(parents=True)
        self.mounts(ROOT + OTHERS)
        self.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n")
        self.write("proc/stat", f"cpu 1 2 3\nbtime {STARTED}\n")
        self.typed(f"{WORD}\n")

    def write(self, path, data, when=None):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def mounts(self, text):
        self.write("proc/self/mountinfo", text)

    def typed(self, text):
        self.monkeypatch.setattr(sys, "stdin", io.StringIO(text))

    def fails(self, program, words, code=1):
        (self.folder / f"{program}.code").write_text(str(code), encoding="utf-8")
        (self.folder / f"{program}.err").write_text(words + "\n", encoding="utf-8")

    def damaged(self, looks):
        """That many looks of journalctl --verify find it damaged; reading it goes on as before."""
        (self.folder / "journalctl.damaged").write_text(f"{looks}\n", encoding="utf-8")

    def calls(self, word):
        return sum(word in line for line in (self.folder / "calls").read_text(encoding="utf-8").splitlines())

    def left(self):
        """What leak-check left behind on the machine's disks and in its memory, but for the journal's line."""
        return sorted(str(path.relative_to(self.root)) for path in self.root.rglob("*") if "leak-check" in path.name)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def search(*args):
    return leakcheck.main(["search", *args])


def lines(capfd):
    heard = capfd.readouterr()
    assert heard.err == ""
    assert all(line.startswith("leak-check: ") for line in heard.out.splitlines())
    return [line[len("leak-check: "):] for line in heard.out.splitlines()]


PLACES = "/, /data/work, /dev/shm, /run, /tmp"
SELF_WELL = "ok: the check itself: it found its own word in all 12 places and forms it had put it in"


# Nothing there

def test_a_clean_machine_passes_and_the_check_shows_that_it_can_find(machine, capfd):
    assert search() == 0
    said = lines(capfd)
    assert said[:2] == [f"looking in {PLACES}", SELF_WELL]
    assert said[2].startswith("search passed: the word is nowhere in the ") and said[2].endswith(" looked at")
    assert len(said) == 3 and machine.left() == []


def test_the_word_itself_is_never_said(machine, capfd):
    machine.write(f"data/work/{WORD}/{WORD}.txt", WORD)
    search()
    assert WORD not in capfd.readouterr().out


# What it finds, and where

@pytest.mark.parametrize("path, data, said", [
    ("data/work/notes.txt", WORD, "/data/work/notes.txt"),
    ("data/work/a b/é.txt", WORD, "/data/work/a b/é.txt"),
    (f"tmp/{WORD}.txt", "x", "/tmp/[word 1].txt, in its name"),
    (f"var/log/{WORD}/x", "x", "/var/log/[word 1], in its name"),
    ("var/log/syslog.2.gz", gzip.compress(WORD.encode()), "/var/log/syslog.2.gz, unpacked"),
    ("dev/shm/cache", WORD.encode("utf-16-le"), "/dev/shm/cache, as UTF-16"),
    ("run/state", WORD + WORD.encode().hex(), "/run/state, as it is and as hex"),
])
def test_a_word_is_found_wherever_it_is(machine, capfd, path, data, said):
    machine.write(path, data)
    assert search() == 1
    assert lines(capfd)[1:] == [f"NOT OK: word 1: {said}", SELF_WELL, "search NOT passed: 1 place holds a word"]


def test_a_link_that_leads_to_the_word_is_found(machine, capfd):
    os.symlink(f"/mnt/{WORD}", machine.root / "data/work/last")
    assert search() == 1
    assert "NOT OK: word 1: /data/work/last, in its name" in lines(capfd)


def test_the_journal_is_read_as_journalctl_reads_it(machine, capfd):
    machine.write("run/log/journal/system.journal", b"LPKSHHRH")
    (machine.folder / "journal.text").write_text(f"MESSAGE=opened {WORD}\n", encoding="utf-8")
    assert search() == 1
    assert "NOT OK: word 1: /run/log/journal/system.journal, unpacked" in lines(capfd)


def test_several_words_one_a_line(machine, capfd):
    machine.typed(f"{WORD}\n\nsecond-mark-4\n")
    machine.write("data/work/a", "second-mark-4")
    machine.write("data/work/b", f"second-mark-4 {WORD}")
    assert search() == 1
    assert lines(capfd)[1:] == ["NOT OK: word 2: /data/work/a", "NOT OK: word 1: /data/work/b", "NOT OK: word 2: /data/work/b", SELF_WELL, "search NOT passed: 2 places hold a word"]


def test_under_the_read_only_disk_the_layer_and_the_real_disk_are_looked_at(machine, capfd):
    machine.mounts(LAYER + OTHERS)
    for name in ("var/log", "var/tmp"):      # what is written there lands in the layer, and is found at its place in it
        (machine.root / "run/initramfs/overlay/overlayfs" / name).mkdir(parents=True)
        (machine.root / name).rmdir()
        os.symlink(machine.root / "run/initramfs/overlay/overlayfs" / name, machine.root / name)
    machine.write("run/initramfs/overlay/overlayfs/etc/made", WORD)
    machine.write("run/rootfsbase/etc/there", WORD)
    machine.write("etc/made", WORD)
    assert search() == 1
    said = lines(capfd)
    assert said[0] == "looking in /data/work, /dev/shm, /run, /run/rootfsbase, /tmp"
    assert said[1:3] == ["NOT OK: word 1: /run/initramfs/overlay/overlayfs/etc/made", "NOT OK: word 1: /run/rootfsbase/etc/there"]
    assert SELF_WELL in said
    assert "NOT OK: word 1: /etc/made" not in said


def test_the_small_folders_of_systemd_are_looked_in_and_counted(machine, capfd):
    machine.mounts(ROOT + OTHERS + "".join(f"9{n} 35 0:9{n} / /run/credentials/{name}.service ro shared:9 - tmpfs none ro\n" for n, name in enumerate(("a", "b"))))
    machine.write("run/credentials/b.service/key", WORD)
    assert search() == 1
    said = lines(capfd)
    assert said[:2] == [f"looking in {PLACES}, and 2 places under /run/credentials", "NOT OK: word 1: /run/credentials/b.service/key"]


def test_a_disk_mounted_twice_is_looked_at_once(machine, capfd):
    machine.mounts(ROOT + OTHERS + "61 49 259:1 /films /srv/films rw shared:90 - ext4 /dev/nvme1n1p1 rw\n")
    machine.write("srv/films/a", WORD)
    assert search() == 0
    assert "/srv/films" not in lines(capfd)[0]


def test_swap_on_a_partition_is_read_as_it_is(machine, capfd, monkeypatch):
    machine.write("proc/swaps", "Filename Type Size Used Priority\n/dev/vda9 partition 100 5 -2\n/swap.img file 100 5 -3\n")
    machine.write("dev/vda9", b"." * 50 + WORD.encode())
    machine.write("swap.img", WORD)
    assert search() == 1
    said = lines(capfd)
    assert "NOT OK: word 1: the disk /dev/vda9, from byte 50" in said and "NOT OK: word 1: /swap.img" in said


def test_a_whole_disk_is_read_for_what_deleted_files_left(machine, capfd, monkeypatch):
    monkeypatch.setattr(leakcheck, "is_disk", lambda path: True)
    machine.write("dev/nvme1n1", b"." * 4096 + WORD.encode())
    assert search("--raw", "/dev/nvme1n1") == 1
    said = lines(capfd)
    assert said[0] == f"looking in {PLACES}, and at the whole of /dev/nvme1n1"
    assert "NOT OK: word 1: the disk /dev/nvme1n1, from byte 4096" in said


# What it does not look at

def test_a_folder_left_out_is_said(machine, capfd):
    machine.write("data/work/models/a", WORD)
    assert search("--not-in", "/data/work/models") == 0
    assert "to note: not looked at, as asked: /data/work/models" in lines(capfd)


def test_the_private_drive_may_be_left_out_whole(machine, capfd):
    (machine.root / "mnt/identity").mkdir(parents=True)
    machine.mounts(ROOT + OTHERS + "88 49 252:0 / /mnt/identity rw shared:91 - ext4 /dev/mapper/identity rw\n")
    machine.write("mnt/identity/a", WORD)
    assert search("--not-in", "/mnt/identity") == 0
    assert lines(capfd)[0] == f"looking in {PLACES}"


def test_a_place_that_is_no_disk_of_this_machine_is_said(machine, capfd):
    machine.mounts(ROOT + OTHERS + "90 49 0:77 / /Users/ana rw shared:92 - virtiofs mount0 rw\n")
    (machine.root / "Users/ana").mkdir(parents=True)
    machine.write("Users/ana/a", WORD)
    assert search() == 0
    assert "to note: not looked at: /Users/ana (virtiofs, no disk of this machine)" in lines(capfd)


def test_the_file_the_words_come_from_is_not_a_find(machine, capfd, monkeypatch):
    path = machine.write("data/work/words", f"{WORD}\n")
    with open(path, encoding="utf-8") as words:
        monkeypatch.setattr(sys, "stdin", words)
        assert search() == 0


def test_a_packed_file_that_cannot_be_unpacked_is_noted(machine, capfd):
    machine.write("data/work/broken.gz", gzip.compress(b"x" * 999)[:15])
    assert search() == 0
    assert "to note: 1 packed file could not be unpacked, and was looked at as it is: /data/work/broken.gz" in lines(capfd)


@pytest.mark.skipif(os.getuid() == 0, reason="root may read anything")
def test_a_file_that_cannot_be_read_makes_it_not_complete(machine, capfd):
    machine.write("data/work/shut", "x").chmod(0)
    assert search() == 3
    assert lines(capfd)[1:] == ["NOT OK: /data/work/shut cannot be read: Permission denied", SELF_WELL, "search NOT complete: the word was not found, but not everything could be looked at"]


def test_a_journal_that_cannot_be_read_makes_it_not_complete(machine, capfd):
    machine.fails("journalctl", "journalctl: no")
    assert search() == 3
    said = lines(capfd)
    assert "NOT OK: /run/log/journal/system.journal cannot be read: journalctl: no" in said
    assert "NOT OK: the check itself: it did not find its own word in the journal" in said


# The check itself

def test_it_is_not_complete_when_it_does_not_find_its_own_word(machine, capfd, monkeypatch):
    from servertools import leaksearch
    real = leaksearch.forms
    monkeypatch.setattr(leaksearch, "forms", lambda words: [form for form in real(words) if form[0][1] != "as UTF-16"])
    assert search() == 3
    assert "NOT OK: the check itself: it did not find its own word in UTF-16 in /data/work" in lines(capfd)
    assert machine.left() == []


def test_a_machine_without_a_journal_is_said(machine, capfd):
    machine.fails("logger", "logger: no journal here")
    assert search() == 3
    assert "NOT OK: the check itself: it did not find its own word in the journal" in lines(capfd)


@pytest.mark.skipif(os.getuid() == 0, reason="root may write anywhere")
def test_a_place_it_cannot_write_to_is_noted_and_the_rest_tried(machine, capfd):
    (machine.root / "data/work").chmod(0o555)
    assert search() == 0
    (machine.root / "data/work").chmod(0o755)
    said = lines(capfd)
    assert "to note: the check itself: no word put in /data/work: Permission denied" in said
    assert "ok: the check itself: it found its own word in all 11 places and forms it had put it in" in said


def test_stopped_by_hand_it_leaves_nothing(machine, capfd, monkeypatch):
    def stop(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(leakcheck, "look_in", stop)
    assert search() == 3
    assert capfd.readouterr().err == "leak-check: stopped by hand: the search is not complete\n"
    assert machine.left() == []


# The words

@pytest.mark.parametrize("text, why", [
    ("", "no word to look for: type one, or give a file of them, one a line, with < FILE"),
    ("short\n", "line 1 is not a word that can be looked for: 8 to 64 letters, digits, - and _"),
    (f"{WORD}\ntwo words here\n", "line 2 is not a word that can be looked for: 8 to 64 letters, digits, - and _"),
])
def test_a_word_that_cannot_be_looked_for_is_refused(machine, capfd, text, why):
    machine.typed(text)
    assert search() == 4
    assert capfd.readouterr() == ("", f"leak-check: {why}; nothing was looked at\n")


def test_at_a_terminal_the_word_is_asked_for_and_not_shown(machine, capfd, monkeypatch):
    asked = []

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr(sys, "stdin", Terminal())
    monkeypatch.setattr(leakcheck, "getpass", lambda words: asked.append(words) or WORD)
    machine.write("tmp/a", WORD)
    assert search() == 1
    assert asked == ["The word to look for (nothing is shown as you type): "]


# Written since the start

def test_written_lists_what_was_written_to_the_kept_disks_since_the_start(machine, capfd, monkeypatch):
    for path in ("data/work/new.txt", "data/work/old.txt", "etc/changed", "tmp/gone", "run/gone"):
        machine.write(path, "x")
    real = os.lstat

    def lstat(path, **more):
        found = real(path, **more)
        name = str(path)
        changed = STARTED + 60 if name.endswith(("new.txt", "changed", "gone")) else STARTED - 60
        return os.stat_result((*found[:9], changed))
    monkeypatch.setattr(os, "lstat", lstat)
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd) == ["written since the start, 2027-01-15T08:00:00Z, and kept: 2 files on /, /data/work",
                            "2027-01-15T08:01:00Z /data/work/new.txt", "2027-01-15T08:01:00Z /etc/changed"]
    assert leakcheck.main(["written", "--not-in", "/etc", "--not-in", "/data/work"]) == 0
    assert lines(capfd) == ["written since the start, 2027-01-15T08:00:00Z, and kept: nothing on /"]


def test_written_looks_at_a_disk_that_is_read_only_now(machine, capfd, monkeypatch):
    """/data/work is made read-only when a private drive is opened: what was written there between the start and then is still there, and is said."""
    machine.mounts(LAYER + OTHERS.replace("/data/work rw,", "/data/work ro,"))
    machine.write("run/rootfsbase/etc/x", "x")
    machine.write("data/work/before", "x")
    real = os.lstat
    monkeypatch.setattr(os, "lstat", lambda path, **more: os.stat_result((*real(path, **more)[:9], STARTED + 60 if str(path).endswith("before") else STARTED - 60)))
    assert leakcheck.main(["written"]) == 1
    assert lines(capfd) == ["written since the start, 2027-01-15T08:00:00Z, and kept: 1 file on /data/work, /run/rootfsbase", "2027-01-15T08:01:00Z /data/work/before"]


# Refusals and flags

@pytest.mark.parametrize("verb", ["search", "written"])
def test_not_root_is_refused(machine, capfd, monkeypatch, verb):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert leakcheck.main([verb]) == 4
    assert capfd.readouterr() == ("", "leak-check: it needs root: run it with sudo in front; nothing was looked at\n")


@pytest.mark.parametrize("args, why", [
    (["search", "--not-in", "data/work"], "--not-in: 'data/work' is not a whole path"),
    (["search", "--not-in", "/data/wrok"], "--not-in: /data/wrok is not there"),
    (["search", "--raw", "/data/work"], "--raw: /data/work is not a disk"),
    (["search", "--raw", "/dev/nvme7n1"], "--raw: /dev/nvme7n1 is not a disk"),
])
def test_a_place_that_is_wrong_is_refused(machine, capfd, args, why):
    assert leakcheck.main(args) == 4
    assert capfd.readouterr() == ("", f"leak-check: {why}; nothing was looked at\n")


def test_mounts_that_cannot_be_read_are_refused(machine, capfd):
    (machine.root / "proc/self/mountinfo").unlink()
    assert search() == 4
    assert capfd.readouterr() == ("", "leak-check: /proc/self/mountinfo cannot be read: No such file or directory; nothing was looked at\n")


@pytest.mark.parametrize("args", [[], ["search", "--not", "/tmp"], ["search", WORD], ["written", "--raw", "/dev/vda"], ["look"]])
def test_bad_arguments_are_refused(machine, capfd, args):
    assert leakcheck.main(args) == 2
    assert capfd.readouterr().out == ""


def test_the_help_says_why_no_word_is_taken_as_an_argument(capfd):
    assert leakcheck.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "The words are never arguments" in out and "  3  " in out


# model-manager-tools' wish (Settled 298 (2)): search --since TIME, by the change time (ctime), never the modification time, which a program can set

SINCE = "2026-01-01T00:00:00Z"
LONG_AGO = 1_700_000_000           # 2023: before SINCE


def older(monkeypatch, *marks, at=LONG_AGO):
    """Paths with one of these marks in them changed at `at`, by their ctime; all others now."""
    real = os.lstat

    def lstat(path, **more):
        found = real(path, **more)
        return os.stat_result((*found[:9], at)) if any(mark in str(path) for mark in marks) else found
    monkeypatch.setattr(os, "lstat", lstat)


MARGIN_START = "2025-12-31T23:50:00Z"          # ten minutes before SINCE
LEFT_OUT_ONE = (f"to note: not read, as asked: 1 file on ext4 whose ctime is before {MARGIN_START} (ten minutes before {SINCE}, for a clock that is behind), 0.0 GiB: "
                "this search says nothing of what is in it; every name, and all on other kinds of disk and in memory, was looked at")
SELF_SINCE = f"{SELF_WELL}, in files made just now: this does not prove the choice by time"


def test_since_leaves_out_what_changed_before_and_says_what_it_left_out(machine, capfd, monkeypatch):
    machine.write("data/work/old/a", WORD)
    machine.write("data/work/new/b", "nothing")
    older(monkeypatch, "/data/work/old")
    assert search("--since", SINCE) == 0
    said = lines(capfd)
    assert said[:3] == [f"looking in {PLACES}", LEFT_OUT_ONE, SELF_SINCE]
    assert said[3].startswith(f"search of what changed since {SINCE} passed: the word is nowhere in the ") and len(said) == 4


# gardener's reading of ef28ea7: what --since must never leave out

def test_since_still_looks_at_the_name_of_what_is_older(machine, capfd, monkeypatch):
    machine.write(f"data/work/old/{WORD}.txt", "nothing")
    older(monkeypatch, "/data/work/old")
    assert search("--since", SINCE) == 1
    assert "NOT OK: word 1: /data/work/old/[word 1].txt, in its name" in lines(capfd)


@pytest.mark.parametrize("path", ["dev/shm/segment", "tmp/old"])
def test_since_reads_all_that_is_in_memory(machine, capfd, monkeypatch, path):
    machine.write(path, WORD)                            # a map written through after TIME keeps the ctime of its first write
    older(monkeypatch, path)
    assert search("--since", SINCE) == 1
    assert f"NOT OK: word 1: /{path}" in lines(capfd)


def test_since_reads_a_swap_file_whole(machine, capfd, monkeypatch):
    machine.write("proc/swaps", "Filename Type Size Used Priority\n/swap.img file 100 5 -3\n")
    machine.write("swap.img", WORD)                     # the kernel writes into it and leaves its ctime
    older(monkeypatch, "swap.img")
    assert search("--since", SINCE) == 1
    assert "NOT OK: word 1: /swap.img" in lines(capfd)


def test_since_reads_a_disk_that_keeps_no_ctime(machine, capfd, monkeypatch):
    machine.mounts(ROOT + OTHERS + "61 49 8:15 / /boot/efi rw,relatime shared:91 - vfat /dev/vda15 rw\n")
    machine.write("boot/efi/grub.cfg", WORD)            # FAT shows its modification time in the place of a ctime: cp -p keeps it old
    older(monkeypatch, "boot/efi/grub.cfg")
    assert search("--since", SINCE) == 1
    assert "NOT OK: word 1: /boot/efi/grub.cfg" in lines(capfd)




@pytest.mark.parametrize("before, found", [(1, 1), (599.5, 1), (600, 1), (600.5, 0)])
def test_since_leaves_ten_minutes_for_a_clock_that_is_behind(machine, capfd, monkeypatch, before, found):
    machine.write("data/work/near", WORD)
    older(monkeypatch, "data/work/near", at=1_767_225_600 - before)          # SINCE, less so many seconds
    assert search("--since", SINCE) == found


def test_since_without_seconds_is_taken(machine, capfd, monkeypatch):
    machine.write("data/work/old/a", WORD)
    older(monkeypatch, "/data/work/old")
    assert search("--since", "2026-01-01T00:00Z") == 0
    assert LEFT_OUT_ONE in lines(capfd)


def test_since_with_a_file_that_cannot_be_looked_at_is_not_complete(machine, capfd, monkeypatch):
    machine.write("data/work/locked", "nothing")
    real = os.lstat

    def lstat(path, **more):
        if str(path).endswith("/data/work/locked"):
            raise PermissionError(13, "Permission denied")
        return real(path, **more)
    monkeypatch.setattr(os, "lstat", lstat)
    assert search("--since", SINCE) == 3
    assert "NOT OK: /data/work/locked cannot be read: Permission denied" in lines(capfd)


def test_since_finds_the_word_in_what_changed_after(machine, capfd, monkeypatch):
    machine.write("data/work/old/a", "nothing")
    machine.write("data/work/new/b", WORD)
    older(monkeypatch, "/data/work/old")
    assert search("--since", SINCE) == 1
    assert "NOT OK: word 1: /data/work/new/b" in lines(capfd)


def test_since_goes_by_the_change_time_never_by_the_time_a_program_set(machine, capfd):
    hidden = machine.write("data/work/set-back", WORD)
    os.utime(hidden, (LONG_AGO, LONG_AGO))           # its modification time is set back; its ctime is now
    assert search("--since", SINCE) == 1
    assert "NOT OK: word 1: /data/work/set-back" in lines(capfd)


def test_without_since_nothing_is_left_out_for_its_age(machine, capfd, monkeypatch):
    machine.write("data/work/old/a", WORD)
    older(monkeypatch, "/data/work/old")
    assert search() == 1
    assert "NOT OK: word 1: /data/work/old/a" in lines(capfd)


def test_since_later_than_this_machines_time_is_refused_with_that_time(machine, capfd, monkeypatch):
    monkeypatch.setattr(leakcheck.time, "time", lambda: 1_767_225_570.0)        # 30 seconds before SINCE, by this machine's clock
    assert search("--since", SINCE) == 4
    assert capfd.readouterr() == ("", (f"leak-check: --since: {SINCE} is later than this machine's own time, 2025-12-31T23:59:30Z: take TIME on this machine, "
                                       "with date -u +%Y-%m-%dT%H:%M:%SZ, before the word is made up; nothing was looked at\n"))


@pytest.mark.parametrize("when", ["yesterday", "2026-01-01 00:00", "2026-01-01T00:00:00", "2026-13-01T00:00:00Z"])
def test_since_that_is_no_time_is_refused(machine, capfd, when):
    assert search("--since", when) == 2
    assert f"argument --since: {when!r} is not a time such as 2026-12-26T13:00:00Z (UTC, with its Z)" in capfd.readouterr().err
    assert machine.left() == []


def test_a_shortened_since_is_refused(machine, capfd):
    assert search("--sinc", SINCE) == 2
    assert "unrecognized arguments: --sinc" in capfd.readouterr().err


def test_written_takes_no_since(machine, capfd):
    assert leakcheck.main(["written", "--since", SINCE]) == 2


# A damaged journal: journalctl passes over what is damaged, says nothing and ends with 0 (seen with systemd 259 on 27 December 2026: 229 entries of 10,649); only --verify tells (gardener, 17:46Z)

DAMAGED = "journalctl --verify does not pass it (FAIL: system.journal (Bad message)), and journalctl passes over what is damaged without a word: what it holds is not known"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_damaged_journal_makes_the_search_not_complete(machine, capfd):
    machine.write("run/log/journal/system.journal", b"LPKSHHRH")
    machine.damaged(99)
    assert search() == 3
    said = lines(capfd)
    assert f"NOT OK: /run/log/journal/system.journal cannot be read: {DAMAGED}" in said
    assert "search NOT complete: the word was not found, but not everything could be looked at" in said
    assert machine.calls("--verify") == 5


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_word_found_in_a_damaged_journal_counts(machine, capfd):
    machine.write("run/log/journal/system.journal", b"LPKSHHRH")
    (machine.folder / "journal.text").write_text(f"MESSAGE=opened {WORD}\n", encoding="utf-8")
    machine.damaged(99)
    assert search() == 1
    said = lines(capfd)
    assert "NOT OK: word 1: /run/log/journal/system.journal, unpacked" in said
    assert f"NOT OK: /run/log/journal/system.journal cannot be read: {DAMAGED}" in said


def test_a_word_that_stands_plain_in_a_journal_that_cannot_be_read_counts(machine, capfd):
    machine.write("run/log/journal/older.journal", f"LPKSHHRH {WORD}")          # the stand-in for logger writes system.journal anew
    machine.fails("journalctl", "Failed to open files: Bad message")
    assert search() == 1
    said = lines(capfd)
    assert "NOT OK: word 1: /run/log/journal/older.journal" in said
    assert "NOT OK: /run/log/journal/older.journal cannot be read: Failed to open files: Bad message" in said


def test_a_journal_that_is_written_while_it_is_verified_is_looked_at_again(machine, capfd):
    """9 of 40 looks at a sound one failed while two programs wrote into it as fast as they could."""
    machine.write("run/log/journal/system.journal", b"LPKSHHRH")
    machine.damaged(4)
    assert search() == 0
    assert machine.calls("--verify") == 5 and not any("damaged" in line for line in lines(capfd))


# A file that has a journal's name and cannot be read as one (gardener, 27 December 2026): one whose beginning was lost at a power cut would be read as a plain file, and its packed lines passed over

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("name", ["system.journal", "system@0005-00aa.journal~"])
def test_a_journal_that_does_not_begin_as_one_makes_the_search_not_complete(machine, capfd, name):
    machine.write(f"var/log/journal/{name}", bytes(4096) + b"packed")
    assert search() == 3
    said = lines(capfd)
    assert f"NOT OK: /var/log/journal/{name} cannot be read: it has a journal's name and does not begin as one: what it holds is not known" in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_journal_of_another_accounts_makes_the_search_not_complete(machine, capfd, monkeypatch):
    machine.write("var/log/journal/older.journal", b"LPKSHHRH")
    older = (machine.root / "var/log/journal/older.journal").stat().st_ino
    monkeypatch.setattr(leakcheck.leaksearch, "is_ours", lambda file: os.fstat(file.fileno()).st_ino != older)
    assert search() == 3
    said = lines(capfd)
    assert "NOT OK: /var/log/journal/older.journal cannot be read: this journal is not root's, and journalctl is given none that an account may have written: what it holds is not known" in said


def test_an_empty_file_with_a_journals_name_holds_nothing(machine, capfd):
    machine.write("var/log/journal/older.journal", b"")
    assert search() == 0
