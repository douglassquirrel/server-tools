"""Tier 2: cleanroom backup MAIN BACKUP (PLAN.md, question 117; qiang's Request 21): the main drive, opened so that it can only be read, copied onto its backup; the pair checked by the
backup's mark; the changes counted and a word asked; the two compared afterwards; both closed and locked, and a restart asked for. Stand-ins for cryptsetup, mount, umount, systemctl and rsync
(tests/stubs/cleanroom); nothing is mounted, so what is on a drive lies at its place."""
import os
import sys

import pytest
from test_cleanroom_checks import DRIVE, box, cleanroom, everything  # noqa: F401
from test_cleanroom_open import PAGE, Terminal, active, after_the_look, calls

from servertools import typed

MAIN, COPY = "mnt/cleanroom-backup/main", "mnt/cleanroom-backup/copy"
MARK = f"{COPY}/.cleanroom-pair"
SOURCE, TARGET = f"/{MAIN}/", f"/{COPY}/"
EXCLUDES = "--exclude=/.cleanroom-pair --exclude=/.cleanroom-backup-log/"
DRY = f"rsync -aHAXnci --delete {EXCLUDES} {SOURCE} {TARGET}"
REAL = f"rsync -aHAXc --delete {EXCLUDES} --delete-after --temp-dir=/{COPY}/.cleanroom-backup-log/half-done {SOURCE} {TARGET}"
LISTED = ">f+++++++++ new.txt\n>fc.t...... changed.txt\n*deleting   gone.txt\n.d..t...... ./\n.f..t...... kept.txt\n"
STEPS = ["cryptsetup open /dev/sda c07", "cryptsetup open /dev/sdb c08", f"mount -o ro,nosuid,nodev /dev/mapper/c07 /{MAIN}", f"mount -o ro,nosuid,nodev /dev/mapper/c08 /{COPY}", DRY, f"mount -o remount,rw /{COPY}",
         "systemctl restart auditd", "systemctl restart systemd-journald", "mount -o remount,ro /data/work", REAL, f"syncfs /{COPY}", DRY, "systemctl restart auditd", f"syncfs /{COPY}",
         f"umount /{COPY}", f"umount /{MAIN}", "cryptsetup close c08", "cryptsetup close c07"]
ASKED = "Copy c07 onto c08 now? Type yes: "


def drives(box, main="c07", backup="c08"):  # noqa: F811
    box.drives({**DRIVE, "path": "/dev/sda", "label": main}, {**DRIVE, "path": "/dev/sdb", "label": backup, "serial": "S5TXNS0T222222A"})


@pytest.fixture
def pair(box, monkeypatch, capfd):  # noqa: F811
    """Two drives, c07 and c08, the second marked as the backup of the first, at its own keyboard; the answers given are the ones to the questions asked."""
    from servertools import leakcheck
    monkeypatch.setattr(leakcheck, "ROOT", str(box.root))
    box.write("proc/self/mountinfo", "49 1 0:40 / / rw shared:1 - overlay LiveOS_rootfs rw\n60 49 259:1 / /data/work ro shared:90 - ext4 /dev/nvme1n1p1 ro\n")
    monkeypatch.setattr("servertools.cleanroom.at_a_terminal", lambda: True, raising=False)
    monkeypatch.setattr(sys, "stdin", Terminal())
    drives(box)
    box.write(MARK, "MAIN=c07 BACKUP=c08\n")
    box.write(f"{MAIN}/kept.txt", "kept\n")
    box.write(f"{COPY}/kept.txt", "kept\n")
    box.write(f"{COPY}/gone.txt", "gone\n")
    for path in (f"{MAIN}/kept.txt", f"{COPY}/kept.txt", f"{COPY}/gone.txt"):
        os.utime(box.root / path, (1_000_000, 1_000_000))
    (box.folder / "rsync-dry-1").write_text(LISTED, encoding="utf-8")
    box.asked, box.answers = [], ["yes"]
    monkeypatch.setattr("servertools.cleanroombackuprun.ask", lambda question: (box.asked.append(question), box.answers.pop(0))[1], raising=False)
    capfd.readouterr()
    return box


def backed_up(capfd, *args, left=0, code="c07 c08"):
    """Run it; what was said after the checks, and what went wrong."""
    assert cleanroom("backup", *code.split(), *args) == left
    heard = capfd.readouterr()
    lines = [line[len("cleanroom: "):] for line in heard.out.splitlines()]
    return after_the_look(lines), heard.err


# Looked at

def test_the_dry_run_looks_at_the_machine_and_the_two_drives_and_changes_nothing(pair, capfd):
    before = everything(pair)
    assert cleanroom("backup", "c07", "c08", "--dry-run") == 0
    lines = [line[len("cleanroom: "):] for line in capfd.readouterr().out.splitlines()]
    assert lines[-2:] == ["backup c07 c08 passed: 10 ok, 2 to note", "--dry-run: nothing was changed"]
    assert "ok: the drive c08: encrypted, PSSD T7, S5TXNS0T222222A (expected one, encrypted)" in lines
    assert everything(pair) == before and calls(pair) == []


def test_a_drive_opened_since_the_start_is_refused_for_a_restart(pair, capfd):
    pair.write("run/miao/opened", "c09\n")
    assert cleanroom("backup", "c07", "c08", "--dry-run") == 3
    assert "NOT OK: private drives since the start: c09: restart the machine first (expected none)" in capfd.readouterr().out


def test_it_needs_a_terminal_for_the_passphrases(pair, capfd, monkeypatch):
    monkeypatch.setattr("servertools.cleanroom.at_a_terminal", lambda: False)
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == "cleanroom: the passphrase must be typed at a terminal, with nothing piped into cleanroom or out of it, or it could be seen; nothing was changed\n"


def test_a_shortened_flag_is_refused(pair, capfd):
    assert cleanroom("backup", "c07", "c08", "--adop") == 2
    assert "unrecognized arguments: --adop" in capfd.readouterr().err


# The run

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_whole_run_in_its_order(pair, capfd):
    lines, err = backed_up(capfd)
    assert err == "" and calls(pair) == STEPS
    assert lines == ["type the passphrase of c07, then that of c08: nothing is shown as you type",
                     "c07 is unlocked and mounted read-only at /mnt/cleanroom-backup/main; c08 at /mnt/cleanroom-backup/copy",
                     "c08 is the backup of c07, as its mark says",
                     "to copy c07 onto c08: 1 new, 1 changed, 1 deleted, 2 only touched",
                     "  new: new.txt", "  changed: changed.txt", "  deleted: gone.txt",
                     "the command log is on c08 now, and the journal in memory",
                     "/data/work is read-only until the next start",
                     "copying c07 onto c08 ...",
                     "writing it out to c08: this may take some minutes, and Ctrl-C is heard once it has ended",
                     "comparing the two, both read anew from the drives: this may take as long as the copy",
                     "copied, and compared: the two are the same",
                     "the record of this run is on c08, in .cleanroom-backup-log",
                     "the command log is in memory now, until the next start",
                     "leak check: nothing was written to the machine's own disks while c07 and c08 were open",
                     "c07 and c08 are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot"]
    assert pair.asked == [ASKED]


def test_the_command_log_goes_to_the_backup_for_the_run_and_back_to_memory(pair, capfd):
    pair.write("etc/audit/auditd.conf", "log_file = /data/work/log/audit/audit.log\nlog_group = adm\n")
    backed_up(capfd)
    assert pair.read("etc/audit/auditd.conf") == "log_file = /run/miao/audit/audit.log\nlog_group = adm\n"
    assert (pair.root / COPY / ".cleanroom-backup-log/audit").is_dir()


def test_the_record_of_the_run_is_kept_on_the_backup_and_outside_the_copy(pair, capfd):
    backed_up(capfd)
    records = sorted(os.listdir(pair.root / COPY / ".cleanroom-backup-log"))
    record = [name for name in records if name.startswith("backup-")]
    assert len(record) == 1
    text = pair.read(f"{COPY}/.cleanroom-backup-log/{record[0]}")
    assert "to copy c07 onto c08: 1 new, 1 changed, 1 deleted, 2 only touched" in text and "  new: new.txt" in text and text.rstrip().endswith("result: the two are the same")


def test_the_main_drive_is_only_read_and_the_mark_stays_on_the_backup(pair, capfd):
    backed_up(capfd)
    assert (pair.read(f"{MAIN}/kept.txt"), pair.read(MARK)) == ("kept\n", "MAIN=c07 BACKUP=c08\n")
    assert not (pair.root / MAIN / ".cleanroom-pair").exists()


def test_opening_is_refused_after_it_until_the_restart(pair, capfd):
    backed_up(capfd)
    assert pair.read("run/miao/opened") == "c08\n"
    assert cleanroom("open", "c07", "--dry-run") == 3
    assert "NOT OK: private drives since the start: c08: restart the machine first (expected none but c07)" in capfd.readouterr().out


def test_a_list_of_many_names_is_cut_short(pair, capfd):
    (pair.folder / "rsync-dry-1").write_text("".join(f">f+++++++++ new{number:02d}.txt\n" for number in range(25)), encoding="utf-8")
    lines, _ = backed_up(capfd)
    assert "to copy c07 onto c08: 25 new, 0 changed, 0 deleted, 0 only touched" in lines
    assert [line for line in lines if line.startswith("  new")] == [f"  new: new{number:02d}.txt" for number in range(20)] + ["  new: and 5 more (the record has them all)"]


# Not allowed

def refused(pair, capfd, words, args=(), code="c07 c08", locked=("c08", "c07")):
    """It is refused after the passphrases: nothing was copied or written on a drive, the drives are locked again, and the machine may be used as before."""
    before = everything(pair)
    capfd.readouterr()
    assert cleanroom("backup", *code.split(), *args) == 3
    assert capfd.readouterr().err == f"cleanroom: {words}; {' and '.join(locked)} {'is' if len(locked) == 1 else 'are'} locked, and all is as it was\n"
    assert REAL not in calls(pair)
    assert everything(pair) == before and not (pair.root / "run/miao/opened").exists()


def test_a_drive_that_is_not_known_to_be_the_backup_is_refused(pair, capfd):
    (pair.root / MARK).unlink()
    refused(pair, capfd, "c08 has no backup mark, so it is not known to be the backup of c07: if it is, give --adopt")
    assert calls(pair)[-4:] == [f"umount /{COPY}", f"umount /{MAIN}", "cryptsetup close c08", "cryptsetup close c07"]


def test_the_backup_given_first_is_refused_and_the_right_order_said(pair, capfd):
    drives(pair, "c08", "c07")
    (pair.root / MARK).rename(pair.root / MAIN / ".cleanroom-pair")      # the mark is on c08, which is now given first
    refused(pair, capfd, f"c08 is the backup of c07, so it cannot be copied from: the main drive goes first: {typed.line('cleanroom', 'backup', 'c07', 'c08')}", code="c08 c07", locked=("c07", "c08"))


def test_the_backup_of_another_drive_is_refused(pair, capfd):
    pair.write(MARK, "MAIN=c05 BACKUP=c08\n")
    refused(pair, capfd, "c08 is the backup of c05, not of c07")


def test_a_mark_that_cannot_be_read_is_refused(pair, capfd):
    pair.write(MARK, "garbage\n")
    refused(pair, capfd, "c08 carries a mark that cannot be read (the mark 'garbage' is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08)")


def test_too_many_deletions_are_refused_unless_they_are_allowed(pair, capfd):
    (pair.folder / "rsync-dry-1").write_text("".join(f"*deleting   old{number}.txt\n" for number in range(30)), encoding="utf-8")
    refused(pair, capfd, "stopped, before anything was copied: 30 of the backup's 2 files would be deleted: more than 5 in 100 (--allow-deletions goes on all the same)")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_allow_deletions_goes_on(pair, capfd):
    (pair.folder / "rsync-dry-1").write_text("".join(f"*deleting   old{number}.txt\n" for number in range(30)), encoding="utf-8")
    lines, _ = backed_up(capfd, "--allow-deletions")
    assert "to copy c07 onto c08: 0 new, 0 changed, 30 deleted, 0 only touched" in lines and REAL in calls(pair)


def test_a_file_on_the_backup_newer_than_all_on_the_main_drive_is_refused(pair, capfd):
    os.utime(pair.root / MAIN / "kept.txt", (1_000_000, 1_000_000))
    os.utime(pair.root / COPY / "gone.txt", (2_000_000, 2_000_000))
    refused(pair, capfd, "stopped, before anything was copied: the backup holds a file newer than any on the main drive (gone.txt): work done on the backup would be lost (--allow-deletions goes on all the same)")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_mark_and_the_record_folder_of_the_backup_are_not_counted_as_work(pair, capfd):
    os.utime(pair.root / MAIN / "kept.txt", (1_000_000, 1_000_000))
    os.utime(pair.root / COPY / "kept.txt", (1_000_000, 1_000_000))
    os.utime(pair.root / COPY / "gone.txt", (1_000_000, 1_000_000))
    pair.write(f"{COPY}/.cleanroom-backup-log/old", "x\n")
    os.utime(pair.root / COPY / ".cleanroom-backup-log/old", (2_000_000, 2_000_000))
    os.utime(pair.root / MARK, (2_000_000, 2_000_000))
    backed_up(capfd)
    assert REAL in calls(pair)


def test_not_saying_yes_copies_nothing(pair, capfd):
    pair.answers = ["no"]
    refused(pair, capfd, "not copied: yes was not typed")


def test_a_passphrase_that_does_not_open_a_drive_changes_nothing(pair, capfd):
    (pair.folder / "fails").write_text("cryptsetup open /dev/sdb\n", encoding="utf-8")
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == "cryptsetup: for the test\ncleanroom: c08 was not unlocked; c07 is locked, and all is as it was\n"
    assert calls(pair)[-2:] == [f"umount /{MAIN}", "cryptsetup close c07"] or calls(pair)[-1] == "cryptsetup close c07"


# The first time

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_adopt_takes_a_drive_with_no_mark_as_the_backup_once_the_copy_is_compared(pair, capfd):
    (pair.root / MARK).unlink()
    pair.answers = ["c07 c08"]
    lines, _ = backed_up(capfd, "--adopt")
    assert "c08 has no mark yet: --adopt was given, so it is taken as the backup of c07 once the copy is made and compared" in lines
    assert pair.asked == ["Copy c07 onto c08 now, and take c08 as its backup? Type the two codes, c07 c08: "]
    assert pair.read(MARK) == "MAIN=c07 BACKUP=c08\n" and calls(pair) == STEPS


def test_adopt_asks_for_the_two_codes_and_yes_is_not_enough(pair, capfd):
    (pair.root / MARK).unlink()
    pair.answers = ["yes"]
    refused(pair, capfd, "not copied: c07 c08 was not typed", args=("--adopt",))


def test_a_failed_first_copy_leaves_the_drive_without_a_mark(pair, capfd):
    (pair.root / MARK).unlink()
    pair.answers = ["c07 c08"]
    (pair.folder / "fails").write_text("rsync -aHAXc --delete\n", encoding="utf-8")
    assert cleanroom("backup", "c07", "c08", "--adopt") == 4
    assert not (pair.root / MARK).exists()


# When it goes wrong half way

def test_a_copy_that_stops_half_way_closes_the_drives_and_says_how_to_go_on(pair, capfd):
    (pair.folder / "fails").write_text("rsync -aHAXc --delete\n", encoding="utf-8")
    _lines, err = backed_up(capfd, left=4)
    assert err == (f"cleanroom: rsync: for the test; both drives are locked; the copy stopped half way: the main drive is unharmed, and c08 holds some of it: restart the machine, and run once more: {typed.line('cleanroom', 'backup', 'c07', 'c08')}\n")
    assert calls(pair)[-6:] == [f"umount /{COPY}", f"umount /{MAIN}", "cryptsetup close c08", "cryptsetup close c07", "cryptsetup status c07", "cryptsetup status c08"]
    assert pair.read("run/miao/opened") == "c08\n"


def test_a_difference_after_the_copy_is_said_and_the_run_is_not_called_well(pair, capfd):
    (pair.folder / "rsync-dry-2").write_text(">fc.t...... changed.txt\n", encoding="utf-8")
    lines, _err = backed_up(capfd, left=1)
    assert f"NOT the same after the copy: changed.txt: after the restart, run once more: {typed.line('cleanroom', 'backup', 'c07', 'c08')}" in lines
    assert calls(pair)[-4:] == [f"umount /{COPY}", f"umount /{MAIN}", "cryptsetup close c08", "cryptsetup close c07"]


# More ways it can end (these tests came after the code that they cover)

def test_the_same_drive_given_twice_is_refused_before_anything_is_looked_at(pair, capfd):
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c07") == 3
    assert capfd.readouterr().err == "cleanroom: the main drive and its backup must be two drives: c07 was given twice; nothing was changed\n"


def test_a_private_drive_that_is_open_is_closed_first(pair, capfd):
    pair.write("proc/mounts", pair.read("proc/mounts") + "/dev/mapper/c09 /mnt/client/c09 ext4 rw,nosuid,nodev 0 0\n")
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == f"cleanroom: c09 is open at /mnt/client/c09: close it first: {typed.line('cleanroom', 'close')}; nothing was changed\n"


def test_stopping_it_by_hand_at_the_question_puts_all_back(pair, capfd, monkeypatch):
    def stopped(_question):
        raise KeyboardInterrupt
    monkeypatch.setattr("servertools.cleanroombackuprun.ask", stopped)
    refused(pair, capfd, "stopped by hand")


def test_something_written_to_the_machines_own_disks_is_said_and_the_run_is_not_called_well(pair, capfd, monkeypatch):
    from servertools import leakcheck
    monkeypatch.setattr(leakcheck, "written_since", lambda since, left_out: ([("/data/work/stray.txt", 5_000_000_000)], []))
    lines, _ = backed_up(capfd, left=1)
    assert "leak check: NOT OK: written to the machine's own disks while c07 and c08 were open:" in lines
    assert any(line.endswith("/data/work/stray.txt") for line in lines)
    assert lines[-1] == "c07 and c08 are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot"


def test_a_drive_that_will_not_unmount_at_the_end_is_said_and_locking_is_tried_all_the_same(pair, capfd):
    (pair.folder / "fails").write_text(f"umount /{COPY}\n", encoding="utf-8")
    _lines, err = backed_up(capfd, left=4)
    assert err.endswith(f"cleanroom: umount: for the test; c08 is NOT locked: do not unplug it: run {typed.line('cleanroom', 'close')} (umount: for the test; cryptsetup: Device c08 is still in use.); restart the machine\n")
    assert calls(pair)[-4:] == ["cryptsetup close c08", "cryptsetup close c07", "cryptsetup status c07", "cryptsetup status c08"]


# The machine is made quiet before the copy (PLAN.md, Settled 184: the second mend): server-boot's programs and the card's services stopped, no one writing on /data/work, /data/work read-only until the restart

STOPPED = f"systemctl stop {PAGE}"
WORK_RO, WORK_RW = "mount -o remount,ro /data/work", "mount -o remount,rw /data/work"


def with_a_program(pair):
    """A program of server-boot is running, as on a machine that is in use."""
    pair.write(f"etc/systemd/system/{PAGE}", "[Service]\n")
    with open(pair.folder / "active", "a", encoding="utf-8") as running:
        running.write(f"{PAGE}\n")


def with_a_service(pair):
    """The card has a service that is loaded; stopping it leaves a mark."""
    services = pair.root / "data/work/services"
    services.mkdir()
    pair.write("data/work/services/talk.conf", f"START=true\nSTOP=touch {pair.folder / 'stopped'}\nHEALTH=test ! -e {pair.folder / 'stopped'}\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    pair.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")


def test_the_dry_run_names_a_job_of_the_card_and_changes_nothing(pair, capfd):
    pair.write("data/work/card-queue/state.json", '{"next": 9, "jobs": [{"id": 7, "who": "film", "name": "x", "command": ["sleep"], "state": "running", "pid": 1, "limit": 60, "stoppable": false, "queued": 1.0, "started": 2.0, "uses": [], "keeps": []}], "reservation": null, "ended": []}')
    assert cleanroom("backup", "c07", "c08") == 3
    lines = [line[len("cleanroom: "):] for line in capfd.readouterr().out.splitlines()]
    assert f"NOT OK: the card's jobs: 1 runs or waits: {typed.card('/data/work/card-queue', 'status')} says which (expected none)" in lines
    assert lines[-1] == "nothing was changed" and calls(pair) == []


def test_a_program_writing_on_the_work_disk_is_named_before_any_passphrase(pair, capfd):
    pair.program(812, "python3", "/data/work/film-director-tools/takes/one.mp4")
    assert cleanroom("backup", "c07", "c08") == 3
    lines = [line[len("cleanroom: "):] for line in capfd.readouterr().out.splitlines()]
    assert "NOT OK: programs writing on /data/work: python3 (812): /data/work/film-director-tools/takes/one.mp4 (expected none)" in lines
    assert calls(pair) == []


def test_the_programs_of_server_boot_are_stopped_before_the_copy_and_stay_stopped_until_the_restart(pair, capfd):
    with_a_program(pair)
    lines, err = backed_up(capfd)
    assert err == "" and "stopped for now: in-house-tools/page" in lines
    steps = calls(pair)
    assert steps.index(DRY) < steps.index(STOPPED) < steps.index(f"mount -o remount,rw /{COPY}") < steps.index(WORK_RO)
    assert PAGE not in active(pair) and f"systemctl start {PAGE}" not in steps


def test_the_work_disk_is_read_only_before_the_copy_and_stays_so_until_the_restart(pair, capfd):
    lines, _ = backed_up(capfd)
    assert "/data/work is read-only until the next start" in lines
    assert WORK_RO in calls(pair) and WORK_RW not in calls(pair)


def test_the_cards_loaded_services_are_stopped_and_it_is_said(pair, capfd):
    with_a_service(pair)
    lines, _ = backed_up(capfd)
    assert "stopped for now: the card's service talk" in lines and (pair.folder / "stopped").exists()


def test_not_saying_yes_stops_nothing(pair, capfd):
    with_a_program(pair)
    with_a_service(pair)
    pair.answers = ["no"]
    refused(pair, capfd, "not copied: yes was not typed")
    assert STOPPED not in calls(pair) and WORK_RO not in calls(pair) and PAGE in active(pair) and not (pair.folder / "stopped").exists()


def test_when_the_work_disk_will_not_become_read_only_the_programs_start_again_and_all_is_put_back(pair, capfd):
    with_a_program(pair)
    (pair.folder / "fails").write_text(f"{WORK_RO}\n", encoding="utf-8")
    refused(pair, capfd, "mount: for the test")
    steps = calls(pair)
    assert steps.index(STOPPED) < steps.index(f"systemctl start {PAGE}") and PAGE in active(pair) and WORK_RW not in steps


def test_a_service_of_the_card_that_was_stopped_is_still_stopped_when_the_run_is_refused_and_it_is_said(pair, capfd):
    with_a_service(pair)
    (pair.folder / "fails").write_text(f"{WORK_RO}\n", encoding="utf-8")
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == "cleanroom: mount: for the test; c08 and c07 are locked, and all is as it was, but for the card's service talk, which is stopped\n"


def test_a_program_that_still_writes_on_the_work_disk_after_it_was_stopped_is_named_and_all_is_put_back(pair, capfd):
    with_a_program(pair)
    pair.program(602, "python3", "/data/work/in-house-tools/boot/page.log", "0102001", f"system.slice/{PAGE}")
    pair.write("data/work/in-house-tools/boot/page.log", "")
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    err = capfd.readouterr().err
    assert err == "cleanroom: still writing on /data/work, or standing in it: python3 (602): /data/work/in-house-tools/boot/page.log; c08 and c07 are locked, and all is as it was\n"
    assert PAGE in active(pair) and REAL not in calls(pair)


def test_the_leak_check_counts_from_the_moment_the_machine_was_quiet(pair, capfd, monkeypatch):
    from servertools import cleanroomsteps
    moments = {}
    make_work = cleanroomsteps.make_work

    def quiet(how):
        os.utime(pair.root / "run/miao/opened", (1_000_000, 1_000_000))
        make_work(how)
        moments["old"] = (pair.root / "run/miao/opened").stat().st_mtime
    monkeypatch.setattr(cleanroomsteps, "make_work", quiet)
    backed_up(capfd)
    assert moments["old"] == 1_000_000 and (pair.root / "run/miao/opened").stat().st_mtime > 1_000_000


def test_the_command_log_is_moved_off_the_work_disk_before_anyone_is_asked_whether_it_still_writes(pair, capfd, monkeypatch):
    """Found by trying it on a real machine: auditd writes in /data/work/log until the command log is moved, and the run was refused for it."""
    import shutil

    from servertools import cleanroomsteps
    pair.program(1485, "auditd", "/data/work/log/audit/audit.log", "0102001", "system.slice/auditd.service")
    move = cleanroomsteps.log_to

    def moved(folder):
        move(folder)
        shutil.rmtree(pair.root / "proc/1485", ignore_errors=True)           # auditd opens its file in the new place
    monkeypatch.setattr(cleanroomsteps, "log_to", moved)
    lines, err = backed_up(capfd)
    assert err == "" and "/data/work is read-only until the next start" in lines


def test_adopt_refuses_a_drive_that_was_opened_as_a_main_drive_of_its_own(pair, capfd):
    """gardener's reading of 47a72d1: such a drive was written over after two typed codes."""
    (pair.root / MARK).unlink()
    pair.write(f"{COPY}/cleanroom/code", "c08\n")
    refused(pair, capfd, "c08 was opened as a main drive of its own (its cleanroom/code says c08), so it may hold work of its own: --adopt does not write over such a drive; "
                         "if it is truly to become the backup of c07, empty it first, by hand", args=("--adopt",))


def test_adopt_refuses_the_backup_of_another_drive_that_lost_its_mark(pair, capfd):
    """gardener, 26 December 2026: the copy brings the main drive's cleanroom/code along, so such a backup says whose it is; it was written over with --delete."""
    (pair.root / MARK).unlink()
    pair.write(f"{COPY}/cleanroom/code", "c01\n")
    refused(pair, capfd, "c08 is the backup of c01, or was opened as c01 (its cleanroom/code says c01): --adopt does not write over it as the backup of c07. If it is c01's backup and lost its mark, bring it up to date from c01: "
                         f"{typed.line('cleanroom', 'backup', 'c01', 'c08', '--adopt')}; if it is truly to become the backup of c07, empty it first, by hand", args=("--adopt",))
