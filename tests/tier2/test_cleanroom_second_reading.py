"""Tier 2: cleanroom, after gardener's reading of 25 December 2026, 16:50Z: a backup that is a true copy of its main drive opens when the main drive is lost (M1); a drive that the kernel has made read-only after a fault is never called closed as if all
were on it (M2), and that is said by each close until the restart (I2); a file that differs in its content alone is not copied over the backup's without a word (M3); and what was copied is compared as it is on the drives, not in memory (I1).
Stand-ins as in test_cleanroom_open.py and test_cleanroom_backup.py."""
import os

import pytest
from test_cleanroom_backup import (  # noqa: F401
    COPY,
    DRY,
    MAIN,
    MARK,
    REAL,
    backed_up,
    calls,
    pair,
)
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_close import close, private  # noqa: F401
from test_cleanroom_open import PLACE, a_drive_with, opened, ready  # noqa: F401
from test_cleanroom_stops import unlocked

from servertools import cleanroombackup, cleanroomsteps, typed

C08 = "mnt/client/c08"
LOST = "--the-main-drive-is-lost"


# M1: the backup of a drive that was in use says its main drive's name

@pytest.mark.parametrize("mark", ["MAIN=c07 BACKUP=c08\n", ""])
def test_a_backup_that_carries_its_main_drives_name_opens_when_the_main_drive_is_lost(ready, capfd, mark):  # noqa: F811
    a_drive_with(ready, "c08", mark)
    ready.write(f"{C08}/cleanroom/code", "c07\n")
    (ready.root / C08 / "cleanroom").chmod(0o700)          # as rsync copied it
    capfd.readouterr()
    assert cleanroom("open", "c08", LOST) == 0
    out = capfd.readouterr().out
    assert "is the main drive now: it needs a backup of its own" in out and "the first time" not in out and "never kept" not in out
    assert ready.read(f"{C08}/cleanroom/code") == "c08\n" and not (ready.root / C08 / ".cleanroom-pair").exists()


def test_a_backup_that_names_a_third_drive_is_still_refused(ready, capfd):  # noqa: F811
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    ready.write(f"{C08}/cleanroom/code", "c05\n")
    (ready.root / C08 / "cleanroom").chmod(0o700)          # as rsync copied it
    capfd.readouterr()
    assert cleanroom("open", "c08", LOST) == 3
    assert "this drive says that it is c05, not c08" in capfd.readouterr().err
    assert ready.read(f"{C08}/cleanroom/code") == "c05\n" and (ready.root / C08 / ".cleanroom-pair").exists()


def test_a_drive_that_is_no_backup_and_says_another_name_is_refused_as_before(ready, capfd):  # noqa: F811
    a_drive_with(ready, "c08", None)
    ready.write(f"{C08}/cleanroom/code", "c07\n")
    (ready.root / C08 / "cleanroom").chmod(0o700)          # as rsync copied it
    capfd.readouterr()
    assert cleanroom("open", "c08", LOST) == 3
    assert "this drive says that it is c07, not c08" in capfd.readouterr().err


# M2: a drive that the kernel stopped writing on

FAULT = "the machine stopped writing on it after a fault"
NOT_ALL = f"NOT all that was written reached c07 ({FAULT}): look at its files when it is open again"
EARLIER = "NOT all that was written reached c07: cleanroom found that before, since the machine was started: look at its files when it is open again"
LOCKED = "c07 is closed and locked, but NOT all that was written reached it: restart the machine before any other work (sudo reboot), then look at its files again, before any backup"


def fault(box, place, how="ro"):  # noqa: F811
    """The kernel gives up writing on the drive that is mounted there: only its options say so."""
    lines = box.read("proc/mounts").splitlines(keepends=True)
    [number] = [number for number, line in enumerate(lines) if f" {place} " in line and line.startswith("/dev/mapper/")]
    fields = lines[number].split(" ")
    assert fields[3].startswith("rw,") and "ro" not in fields[3].split(",")
    fields[3] = fields[3].replace("rw,", "ro,", 1) if how == "ro" else f"{fields[3]},{how}"
    lines[number] = " ".join(fields)
    box.write("proc/mounts", "".join(lines))


@pytest.mark.parametrize("how", ["ro", "emergency_ro", "shutdown"])
def test_close_of_a_drive_that_the_kernel_made_read_only_does_not_say_that_all_is_well(private, capfd, how):  # noqa: F811
    fault(private, PLACE, how)
    lines, _ = close(capfd, left=1)
    assert lines.count(NOT_ALL) == 1 and lines[-1] == LOCKED and unlocked(private) == []


def test_status_says_during_the_session_that_the_drive_takes_no_more(private, capfd):  # noqa: F811
    assert cleanroom("status") == 0
    fault(private, PLACE)
    capfd.readouterr()
    assert cleanroom("status") == 3
    assert capfd.readouterr().err == ("cleanroom: the machine stopped writing on c07 after a fault: what was written last is not on it, and nothing more will be: do no more work; "
                                      f"run {typed.line('cleanroom', 'close')}, and restart\n")


def test_a_drive_that_cleanroom_never_made_writable_is_no_fault(private, capfd):  # noqa: F811
    """As after an opening that was cut off before that: cleanroom mounts it read-only first, and looks at it."""
    (private.root / "run/miao/writable").unlink(missing_ok=True)
    fault(private, PLACE)
    lines, _ = close(capfd)
    assert not any("NOT all" in line for line in lines)


def test_a_backup_drive_that_the_kernel_made_read_only_gets_no_good_word(pair, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.syncfs
    again = []
    monkeypatch.setattr(cleanroomsteps, "syncfs", lambda place: (real(place), again or fault(pair, f"/{COPY}"), again.append(1)))
    lines, err = backed_up(capfd, left=4)
    assert err.startswith(f"cleanroom: what was copied did not reach c08 ({FAULT})") and "copied, and compared: the two are the same" not in lines


# I2: said by each close until the restart

def test_a_close_after_one_that_could_not_lock_the_drive_says_it_again(private, capfd):  # noqa: F811
    fault(private, PLACE)
    (private.folder / "fails-once").write_text("cryptsetup close c07\n", encoding="utf-8")
    lines, err = close(capfd, left=4)
    assert NOT_ALL in lines and f"c07 is NOT locked yet, it is still unlocked, and not all that was written is on it: close it again ({typed.line('cleanroom', 'close')})" in err
    lines, _ = close(capfd, left=1)
    assert EARLIER in lines and lines[-1] == LOCKED


def test_a_close_that_finds_the_drive_still_mounted_says_it_again_and_only_once(private, capfd):  # noqa: F811
    (private.folder / "fails-once").write_text("syncfs\n", encoding="utf-8")
    (private.folder / "fails").write_text(f"umount {PLACE}\n", encoding="utf-8")
    close(capfd, left=4)
    (private.folder / "fails").unlink()
    fault(private, PLACE)
    lines, _ = close(capfd, left=1)
    assert [line for line in lines if line.startswith("NOT all")] == [EARLIER]


def test_the_note_of_it_stays_until_the_restart_and_a_good_close_leaves_none(private, capfd):  # noqa: F811
    close(capfd)
    assert not (private.root / "run/miao/unwritten").exists()


def test_a_backup_that_did_not_reach_its_drive_is_said_by_the_close_that_locks_it(pair, capfd):  # noqa: F811
    (pair.folder / "fails").write_text("syncfs\ncryptsetup close c08\n", encoding="utf-8")
    backed_up(capfd, left=4)
    (pair.folder / "fails").unlink()
    lines, _ = close(capfd, left=1)
    assert EARLIER.replace("c07", "c08") in lines


# M3: the same size and time, and other content

ODD = ">fc.t...... changed.txt\n>fc........ voice.wav\n>fc...p.... notes.txt\n>fcs....... grown.txt\n"
NAMED = ["  the same size and time, but other content: voice.wav", "  the same size and time, but other content: notes.txt"]
RIGHT = "--the-main-drive-is-right"


def test_a_file_that_differs_in_its_content_alone_stops_the_run_and_is_named(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    lines, err = backed_up(capfd, left=3)
    assert "to copy c07 onto c08: 0 new, 2 changed, 0 deleted, 0 only touched, 2 with the same size and time but other content" in lines
    assert [line for line in lines if "same size and time, but" in line] == NAMED
    assert "  changed: changed.txt" in lines and "  changed: grown.txt" in lines and "  changed: voice.wav" not in lines
    assert err == ("cleanroom: stopped, before anything was copied: 2 files have the same size and time on both drives, but other content (named above): one of the two is damaged, and it is not known which: "
                   f"look at them on c07 ({typed.line('cleanroom', 'open', 'c07')}); if c07's are right, {RIGHT} copies them; if they are the damaged ones, the lines above bring the good ones back from c08; c08 and c07 are locked, and all is as it was\n")
    assert REAL not in calls(pair) and pair.asked == []


def test_all_of_them_are_named_however_many_there_are(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text("".join(f">fc........ {number}.wav\n" for number in range(45)), encoding="utf-8")
    lines, _ = backed_up(capfd, left=3)
    assert len([line for line in lines if "same size and time, but" in line]) == 45


def test_to_allow_deletions_does_not_allow_that(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    backed_up(capfd, "--allow-deletions", left=3)
    assert REAL not in calls(pair)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_the_word_that_the_main_drive_is_right_they_are_named_and_copied(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    lines, err = backed_up(capfd, RIGHT)
    assert err == "" and [line for line in lines if "same size and time, but" in line] == NAMED and REAL in calls(pair)
    [record] = [path for path in (pair.root / COPY / ".cleanroom-backup-log").glob("backup-*.txt")]
    assert "  the same size and time, but other content: voice.wav\n" in record.read_text(encoding="utf-8")


def test_too_many_deletions_and_a_damaged_file_are_both_said(pair, capfd):  # noqa: F811
    for number in range(30):
        pair.write(f"{COPY}/{number}.txt", "x")
        os.utime(pair.root / COPY / f"{number}.txt", (1_000_000, 1_000_000))
    (pair.folder / "rsync-dry-1").write_text(">fc........ voice.wav\n" + "".join(f"*deleting   {number}.txt\n" for number in range(30)), encoding="utf-8")
    _, err = backed_up(capfd, left=3)
    assert "files would be deleted: more than 5 in 100 (--allow-deletions goes on all the same); 1 file has the same size and time on both drives, but other content (named above)" in err


def test_one_that_still_differs_so_after_the_copy_is_not_the_same(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-2").write_text(">fc........ voice.wav\n", encoding="utf-8")
    lines, _ = backed_up(capfd, left=1)
    assert any(line.startswith("NOT the same after the copy: voice.wav") for line in lines)


# I1: compared as it is on the drives

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_kernel_lets_go_of_what_it_holds_after_the_writing_out_and_before_the_comparing(pair, capfd, monkeypatch):  # noqa: F811
    done, real = [], cleanroomsteps.read_anew
    monkeypatch.setattr(cleanroomsteps, "read_anew", lambda: (real(), done.append(calls(pair)[-1])))
    lines, _ = backed_up(capfd)
    assert done == [f"syncfs /{COPY}"] and calls(pair)[calls(pair).index(REAL) + 2] == DRY
    assert pair.read("proc/sys/vm/drop_caches") == "3\n"
    assert lines[lines.index("copied, and compared: the two are the same") - 1] == "comparing the two, both read anew from the drives: this may take as long as the copy"


def test_when_the_memory_cannot_be_let_go_the_two_are_not_called_the_same(pair, capfd):  # noqa: F811
    (pair.root / "proc/sys/vm/drop_caches").unlink()
    (pair.root / "proc/sys/vm/drop_caches").mkdir()
    lines, err = backed_up(capfd, left=4)
    assert "copied, and compared: the two are the same" not in lines and "what was copied cannot be read anew from the drives (Is a directory)" in err
    assert (pair.root / MARK).exists() and (pair.root / MAIN).is_dir()


# gardener's three small ones of 25 December 2026, 17:23Z

BACK = ["if c07's are the damaged ones, make no backup; bring the good ones back from c08, by hand, and then run this again:",
        f"  {typed.line('cleanroom', 'open', 'c07')}",
        "  sudo cp -p /run/cleanroom-back/c08/voice.wav /mnt/client/c07/voice.wav; sudo cmp /run/cleanroom-back/c08/voice.wav /mnt/client/c07/voice.wav",
        f"  sudo umount /run/cleanroom-back/c08; sudo cryptsetup close c08; {typed.line('cleanroom', 'close')}"]          # word for word in test_cleanroom_for_the_box.py


def test_how_a_good_file_comes_back_from_the_backup_is_said_where_the_run_stops(pair, capfd):  # noqa: F811
    """At the box there is nobody to ask, and no README."""
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    lines, _ = backed_up(capfd, left=3)
    assert [line for line in lines if line in BACK] == BACK


def test_it_is_not_said_where_the_main_drive_is_right(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    lines, _ = backed_up(capfd, RIGHT)
    assert not set(BACK) & set(lines)


@pytest.mark.parametrize("how", ["emergency_ro", "shutdown"])
def test_what_only_the_kernel_sets_is_a_fault_whoever_made_the_drive_writable(private, capfd, how):  # noqa: F811
    """A drive opened by an older release, or by hand, has no note that it was made writable."""
    (private.root / "run/miao/writable").unlink(missing_ok=True)
    fault(private, PLACE, how)
    lines, _ = close(capfd, left=1)
    assert lines.count(NOT_ALL) == 1


def test_a_drive_that_was_pulled_out_is_noted_as_writable_no_more(private, capfd):  # noqa: F811
    """The same drive opened again without a restart is mounted read-only first, to be looked at: no fault."""
    assert private.read("run/miao/writable") == f"{PLACE}\n"
    private.drives()
    close(capfd, left=1)
    assert not (private.root / "run/miao/writable").exists()


@pytest.mark.parametrize("marks", [True, False])
def test_a_close_after_the_drive_was_locked_by_hand_says_again_that_not_all_reached_it(private, capfd, marks):  # noqa: F811
    fault(private, PLACE)
    close(capfd, left=1)
    if marks:
        private.write("run/miao/open", "c07\n")
    lines, err = close(capfd, left=1)
    assert lines[0] == EARLIER and err == ""


def test_and_with_nothing_else_left_to_do_it_asks_for_the_restart(private, capfd):  # noqa: F811
    """It said "nothing to do" beside that."""
    fault(private, PLACE)
    close(capfd, left=1)
    assert close(capfd, left=1) == ([EARLIER, "no private drive is open", "Restart the machine before any other work: sudo reboot"], "")


def test_an_identity_drives_files_are_brought_back_to_where_it_is_opened():
    assert any(line.startswith("  sudo cp -p /run/cleanroom-back/i02/one.txt /mnt/identity/one.txt; sudo cmp ") for line in cleanroombackup.lines_to_bring_back("i01", "i02", ["one.txt"]))
