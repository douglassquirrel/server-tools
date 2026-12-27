"""Tier 2: a drive that was pulled out keeps its marks for as long as it, or another, is unlocked, and what could not be let go is said; and card that was not asked is never "none" and never 0 (gardener's reading of 7be9521, 27 December 2026, A M2 and M3; PLAN.md, Settled 322 and 323). An everyday page that goes
by /run/miao/open started beside programs that held private material. That its last writes may be lost is kept until the restart (its reading of 37e7aa6, the same day; Settled 325). Stand-ins as in test_cleanroom_open.py."""
import os

import pytest
from test_cleanroom_card_gives_no_answer import SILENT, silent  # noqa: F401
from test_cleanroom_checks import box, look  # noqa: F401
from test_cleanroom_close import CLOSED, UNASKED, close, cut_off, private  # noqa: F401
from test_cleanroom_edges import marks
from test_cleanroom_open import LOWER, PLACE, calls, ready  # noqa: F401
from test_cleanroom_stops import unlocked

from servertools import cleanroomsteps
from servertools.cleanroomclose import NOT_ASKED

EARLIER = "NOT all that was written reached c07: cleanroom found that before, since the machine was started: look at its files when it is open again"
RUN_ON = "Card's services may still run with what they read: restart the machine now, before anybody uses it: sudo reboot"
NOT_WELL = "c07 is closed and locked, but NOT all that was written reached it: restart the machine before any other work (sudo reboot), then look at its files again, before any backup"
NOT_WELL_NOR_CARD = NOT_WELL.replace("restart the machine before any other work", "card's services may still run with what they read: restart the machine now, before anybody uses it")
STAY = "the marks of an open drive stay until it is locked, or the restart, so that nothing starts beside it"
RESTART = "Restart the machine now, before anything else: sudo reboot; then open c07 again and look at its files"


def cannot(box, *lines):  # noqa: F811
    (box.folder / "fails").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def works_again(box):  # noqa: F811
    (box.folder / "fails").unlink()


# Pulled out while a program has a file of it open: cryptsetup says that it is in use

def test_a_drive_pulled_out_that_is_still_unlocked_keeps_its_marks(private, capfd):  # noqa: F811
    private.drives()
    cannot(private, "cryptsetup close")
    lines, err = close(capfd, left=1)
    assert err == "" and unlocked(private) == ["c07"] and marks(private) == ["open", "client"]
    assert lines[-2:] == [f"not all could be let go: cryptsetup: for the test; {STAY}", f"c07 is let go, but it is still unlocked until the restart. {RESTART}"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_closed_again_once_nothing_uses_it_the_marks_go(private, capfd):  # noqa: F811
    private.drives()
    cannot(private, "cryptsetup close")
    close(capfd, left=1)
    works_again(private)
    lines, err = close(capfd, left=1)
    assert (lines, err) == ([EARLIER, CLOSED[2], NOT_WELL_NOR_CARD], "") and unlocked(private) == [] and marks(private) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_each_close_after_that_says_so_until_the_restart(private, capfd):  # noqa: F811
    """After it was let go whole, "nothing to do" with 0 followed (gardener's reading of 37e7aa6, 27 December 2026)."""
    private.drives()
    close(capfd, left=1)
    assert unlocked(private) == [] and marks(private) == []
    assert close(capfd, left=1) == ([EARLIER, "no private drive is open", RUN_ON], "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_card_whose_services_were_stopped_before_the_drive_was_pulled_out_is_not_said_to_run_on(private, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.umount

    def pulled(place):
        if place == PLACE:
            private.drives()
        real(place)
    monkeypatch.setattr(cleanroomsteps, "umount", pulled)
    cannot(private, "cryptsetup close")
    close(capfd, left=1)
    works_again(private)
    assert close(capfd, left=1)[0] == [EARLIER, CLOSED[2], NOT_WELL]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_is_a_backups_drive_as_the_backup_stopped_them_itself(cut_off, capfd):  # noqa: F811
    cut_off.drives()
    cannot(cut_off, "cryptsetup close c07", "cryptsetup close c08")
    close(capfd, left=1)
    works_again(cut_off)
    lines, _ = close(capfd, left=1)
    assert lines[-1] == ("c07 and c08 are closed and locked, but NOT all that was written reached c07 and c08: restart the machine before any other work (sudo reboot), then look at their files again, before any backup")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_that_is_mounted_still_is_no_disk_of_the_machines_to_the_leak_check(private, capfd):  # noqa: F811
    """What was written on it is encrypted; its names were listed as written to the machine's own disks."""
    private.drives()
    cannot(private, f"umount -l {PLACE}", "cryptsetup close")
    private.write(f"{PLACE.lstrip('/')}/letter.txt", "words\n")
    private.write("proc/self/mountinfo", private.read("proc/self/mountinfo") + f"70 49 252:0 / {PLACE} rw shared:99 - ext4 /dev/mapper/c07 rw\n")
    os.utime(private.root / "run/miao/opened", (os.lstat(private.root / PLACE.lstrip("/")).st_ctime - 1,) * 2)
    lines, _ = close(capfd, left=1)
    assert not any("letter.txt" in line for line in lines)


def test_a_program_that_cannot_be_stopped_does_not_keep_the_command_log_on_the_dead_drive(private, capfd):  # noqa: F811
    private.drives()
    cannot(private, "systemctl stop")
    lines, _ = close(capfd, left=1)
    assert "log_file = /run/miao/audit/audit.log" in private.read("etc/audit/auditd.conf") and CLOSED[1] in lines
    assert lines[-2:] == ["not all could be let go: systemctl: for the test", f"c07 is let go, but not all of it, as said above. {RESTART}"]
    assert unlocked(private) == [] and marks(private) == []


def test_a_layer_that_stays_over_the_work_disk_is_said(private, capfd):  # noqa: F811
    private.drives()
    cannot(private, "umount -l /data/work", "cryptsetup close")
    lines, _ = close(capfd, left=1)
    assert f"not all could be let go: umount: for the test; cryptsetup: for the test; {STAY}" in lines and marks(private) == ["open", "client"]


def test_after_a_backup_the_marks_stay_while_the_other_drive_is_open(cut_off, capfd):  # noqa: F811
    """The one is pulled out and let go; the other cannot be locked."""
    cut_off.write("run/miao/backup", "c08\n")
    disk = {"path": "/dev/sdb", "fstype": "crypto_LUKS", "label": "c08", "model": "PSSD T7", "serial": "S5TXNS0T222222A"}
    cut_off.drives(disk)
    cannot(cut_off, "cryptsetup close c08")
    _, err = close(capfd, left=4)
    assert "c08 is NOT locked yet" in err and unlocked(cut_off) == ["c08"] and "open" in marks(cut_off) and (cut_off.root / "run/miao/backup").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_once_the_other_is_closed_they_stay_for_the_one_that_was_pulled_out(cut_off, capfd):  # noqa: F811
    cut_off.write("run/miao/backup", "c08\n")
    cut_off.drives({"path": "/dev/sdb", "fstype": "crypto_LUKS", "label": "c08", "model": "PSSD T7", "serial": "S5TXNS0T222222A"})
    cannot(cut_off, "cryptsetup close c07")
    close(capfd, left=1)
    assert unlocked(cut_off) == ["c07"] and (cut_off.root / "run/miao/backup").exists()
    works_again(cut_off)
    close(capfd, left=1)
    assert unlocked(cut_off) == [] and not (cut_off.root / "run/miao/backup").exists()


# Card that was not asked

SETTINGS = "etc/cleanroom.conf"
NO_CARD = "no CARD line of /etc/cleanroom.conf names card's folder"


def without_card(box):  # noqa: F811
    box.write(SETTINGS, "".join(line for line in box.read(SETTINGS).splitlines(True) if not line.startswith("CARD=")))


def test_with_no_card_line_open_notes_that_card_was_not_asked(box, capfd):  # noqa: F811
    without_card(box)
    left, said = look(capfd)
    assert left == 0 and not any(line.startswith("ok: the card's jobs") for line in said)
    assert f"to note: the card's jobs: {NO_CARD}, so card was not asked, and none of its services is stopped: one that runs goes on beside the drive" in said


def test_with_no_card_line_a_closing_says_so_and_is_never_0(private, capfd):  # noqa: F811
    without_card(private)
    lines, err = close(capfd, left=1)
    assert err == "" and f"{NO_CARD}: {NOT_ASKED}" in lines and lines[-1] == UNASKED and unlocked(private) == []


@pytest.mark.parametrize("step", ["cryptsetup close c07", f"umount {PLACE}"])
def test_a_second_closing_still_says_that_card_was_not_asked_in_the_first(private, capfd, silent, step):  # noqa: F811
    """The first took the drive's layer off /data/work and then could not lock it: the second finds no session, and called itself well."""
    silent("jobs")
    (private.folder / "fails-once").write_text(step, encoding="utf-8")
    first, _ = close(capfd, left=4)
    assert f"{SILENT}: {NOT_ASKED}" in first
    lines, err = close(capfd, left=1)
    assert err == "" and lines[-1] == UNASKED and unlocked(private) == []


def test_and_so_does_one_that_finds_the_drive_locked_already(private, capfd, silent):  # noqa: F811
    """Killed between the locking and the leak check."""
    silent("jobs")
    close(capfd, left=1)
    private.write("run/miao/closing", "c07\n")
    lines, _ = close(capfd, left=1)
    assert lines[-1] == "Card's services may still run with what they read: restart the machine now, before anybody uses it: sudo reboot"


def test_a_backup_that_was_cut_off_asks_no_card_and_is_well(cut_off, capfd):  # noqa: F811
    """Its queue in force is the machine's own, and the backup itself stopped the services."""
    lines, _ = close(capfd)
    assert lines[-1].endswith("you can unplug them. Restart the machine before any other work: sudo reboot")
