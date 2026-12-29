"""Tier 2: an opening of a private drive that is undone after programs were started beside it (PLAN.md, Settled 351). They may have read of it, and kept something in memory or in /tmp: so the machine ends as after a closing, with the leak check made, the mark
kept that a drive was open, and nothing started, until the restart. Stand-ins as in test_cleanroom_open.py; the signals are real ones."""
import os

import pytest
from test_cleanroom_checks import DRIVE, box, cleanroom, status  # noqa: F401
from test_cleanroom_more_trouble import NOT_OFF, stands_still, waits
from test_cleanroom_open import LOWER, PAGE, PLACE, active, calls, ready  # noqa: F401
from test_cleanroom_stops import STOPS, stop_after, unlocked

from servertools import cleanroomsteps, leakcheck, typed

WHY = "stopped by hand, when programs had been started beside the drive"
RESTART = "Restart the machine before any other work: sudo reboot"
CLEAN = "cleanroom: leak check: nothing was written to the machine's own disks while c07 was open"


@pytest.fixture
def looked(ready, monkeypatch):  # noqa: F811
    """A machine that is ready, whose leak check finds what is put in this list; each time it was made is in `made`: whether the drive was locked then, and whether the mark was there."""
    found, made = [], []

    def written_since(_since, _private):
        made.append((unlocked(ready), (ready.root / "run/miao/opened").exists()))
        return found, []
    monkeypatch.setattr(leakcheck, "written_since", written_since)
    monkeypatch.setattr(leakcheck, "not_told", lambda _private: ([], []))
    ready.found, ready.made = found, made
    return ready


def undone(box, capfd, monkeypatch, left=4):  # noqa: F811
    """What an opening says on both screens that is stopped by hand just after its programs were started."""
    sent = stop_after(monkeypatch, f"systemctl start {PAGE}")
    capfd.readouterr()
    assert cleanroom("open", "c07") == left
    assert sent
    return capfd.readouterr()


def test_it_says_that_the_machine_is_to_be_restarted(looked, capfd, monkeypatch):
    heard = undone(looked, capfd, monkeypatch)
    assert heard.err == f"cleanroom: {WHY}: c07 is closed and locked: you can unplug it. {RESTART}\n"
    assert heard.out.splitlines()[-1] == CLEAN


def test_the_leak_check_is_made_once_the_drive_is_locked_and_while_its_mark_is_there(looked, capfd, monkeypatch):
    undone(looked, capfd, monkeypatch)
    assert looked.made == [([], True)]


def test_what_the_leak_check_finds_is_said(looked, capfd, monkeypatch):
    looked.found.append("/tmp/kept")
    monkeypatch.setattr(leakcheck, "written_lines", lambda found, _unread: [f"  {path}" for path in found])
    assert undone(looked, capfd, monkeypatch).out.splitlines()[-2:] == ["cleanroom: leak check: NOT OK: written to the machine's own disks while c07 was open:", "cleanroom:   /tmp/kept"]


def test_another_drive_waits_for_the_restart(looked, capfd, monkeypatch):
    undone(looked, capfd, monkeypatch)
    assert status(capfd)[1][0] == "cleanroom: no private drive is open; c07 was, since the start: restart the machine before another is opened\n"
    looked.drives({**DRIVE, "label": "c08"})
    assert cleanroom("open", "c08", "--dry-run") == 3


def test_the_programs_are_stopped_all_is_written_out_and_the_drive_locked_and_nothing_after_it(looked, capfd, monkeypatch):
    undone(looked, capfd, monkeypatch)
    those = calls(looked)
    assert those[those.index(f"systemctl start {PAGE}") + 1:] == [f"systemctl stop {PAGE}", "systemctl daemon-reload", "umount /data/work", f"umount {LOWER}", "systemctl restart auditd", f"syncfs {PLACE}", f"umount {PLACE}", "cryptsetup close c07"]
    assert PAGE not in active(looked) and unlocked(looked) == []


def test_the_marks_of_an_open_drive_go_and_the_work_disk_and_the_journal_stay_as_a_closing_leaves_them(looked, capfd, monkeypatch):
    undone(looked, capfd, monkeypatch)
    assert sorted(path.name for path in (looked.root / "run/miao").iterdir() if path.name in ("open", "client", "opened", "closing", "programs")) == ["opened", "programs"]
    assert " /data/work ext4 ro" in looked.read("proc/mounts") and (looked.root / "etc/systemd/journald.conf.d/zz-cleanroom.conf").exists()


def test_what_did_not_reach_the_drive_is_said(looked, capfd, monkeypatch):
    real = cleanroomsteps.syncfs

    def fails(place):
        real(place)
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(cleanroomsteps, "syncfs", fails)
    heard = undone(looked, capfd, monkeypatch)
    assert "cleanroom: NOT all that was written reached c07 (Input/output error): look at its files when it is open again" in heard.out.splitlines()
    assert heard.err == (f"cleanroom: {WHY}: c07 is closed and locked, but NOT all that was written reached it: restart the machine before any other work (sudo reboot), "
                         "then look at its files again, before any backup\n")


def test_what_could_not_be_undone_is_said_too(looked, capfd, monkeypatch):
    (looked.folder / "fails").write_text(f"umount {LOWER}\n", encoding="utf-8")
    assert undone(looked, capfd, monkeypatch).err == f"cleanroom: {WHY}, and not all could be undone (umount: for the test): c07 is closed and locked: you can unplug it. {RESTART}\n"


def test_a_drive_that_cannot_be_locked_then_keeps_its_marks(looked, capfd, monkeypatch):
    """As before: no word of a drive that is locked, and the leak check is `close`'s to make. (A control.)"""
    (looked.folder / "fails").write_text(f"umount {PLACE}\n", encoding="utf-8")
    heard = undone(looked, capfd, monkeypatch)
    assert heard.err.startswith("cleanroom: stopped by hand; c07 is NOT locked, and not all could be put back (umount: for the test") and looked.made == []
    assert (looked.root / "run/miao/open").exists() and unlocked(looked) == ["c07"]


def test_a_stop_before_any_program_is_started_leaves_all_as_it_was(looked, capfd, monkeypatch):
    """(A control.)"""
    stop_after(monkeypatch, "systemctl daemon-reload")
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == "cleanroom: stopped by hand; c07 is locked, and all is as it was\n"
    assert looked.made == [] and not (looked.root / "run/miao/opened").exists() and PAGE in active(looked)


# A drive that somebody opened by hand, under its own code, and that `close` locks

def by_hand(box, code, disk="/dev/sda"):  # noqa: F811
    box.write(f"dev/mapper/{code}", f"{disk}\n")


def test_a_drive_opened_by_hand_is_noted_as_opened_once_close_has_locked_it(looked, capfd):
    by_hand(looked, "c07")
    assert cleanroom("close") == 1
    assert "cleanroom: leak check: NOT made: /run/miao/opened cannot be read (No such file or directory), so it is not known since when to look" in capfd.readouterr().out.splitlines()
    assert status(capfd)[1][0] == "cleanroom: no private drive is open; c07 was, since the start: restart the machine before another is opened\n"
    looked.drives({**DRIVE, "label": "c08"})
    assert cleanroom("open", "c08", "--dry-run") == 3


def test_a_backup_drive_of_the_ordinary_work_is_not_noted(looked, capfd):
    """work-backup's own: nothing private is on it. (A control.)"""
    looked.drives({**DRIVE, "label": "b01"})
    by_hand(looked, "b01")
    cleanroom("close")
    assert unlocked(looked) == [] and not (looked.root / "run/miao/opened").exists()


def test_the_drive_that_was_noted_before_stays_noted(looked, capfd):
    """Its time is what a leak check goes by. (A control.)"""
    looked.write("run/miao/opened", "c08\n")
    by_hand(looked, "c07")
    cleanroom("close")
    assert looked.read("run/miao/opened") == "c08\n"


# What gardener's reading of e93b33e found (29 December 2026)

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
TWO_WERE = "cleanroom: no private drive is open; c08 and c07 were, since the start: restart the machine before another is opened\n"


@pytest.mark.parametrize("number", STOPS)
def test_every_kind_of_stop_once_a_program_has_started_ends_so(looked, capfd, monkeypatch, number):
    """A closed window and a kill too. (A control.)"""
    stop_after(monkeypatch, f"systemctl start {PAGE}", number)
    assert cleanroom("open", "c07") == 4
    assert capfd.readouterr().err == f"cleanroom: {WHY}: c07 is closed and locked: you can unplug it. {RESTART}\n"
    assert unlocked(looked) == [] and PAGE not in active(looked)


@WAITING
def test_while_the_programs_are_stopped_a_long_step_says_not_to_switch_off(looked, capfd, monkeypatch):
    """What they wrote may wait in memory still."""
    stands_still(monkeypatch)(cleanroomsteps, "stop_programs")
    assert waits(undone(looked, capfd, monkeypatch).out.replace("cleanroom: ", "").splitlines()) == [NOT_OFF]


@WAITING
def test_a_long_leak_check_says_nothing_of_switching_off(looked, capfd, monkeypatch):
    """The drive is locked by then: what takes long is the walk over the machine's own disks, and whoever switched off would never get its word."""
    stands_still(monkeypatch, within=0.5)(leakcheck, "written_since")
    heard = undone(looked, capfd, monkeypatch)
    assert waits(heard.out.replace("cleanroom: ", "").splitlines()) == [] and heard.out.splitlines()[-1] == CLEAN


@WAITING
def test_where_the_drive_cannot_be_locked_then_close_is_what_is_to_be_run(looked, capfd, monkeypatch):
    """`close` locks it and makes the leak check; after a mere restart nobody would."""
    (looked.folder / "fails").write_text(f"umount {PLACE}\n", encoding="utf-8")
    err = undone(looked, capfd, monkeypatch).err
    assert err.startswith(f"cleanroom: {WHY}; c07 is NOT locked, and not all could be undone (umount: for the test")
    assert f"): do not unplug it: run {typed.line('cleanroom', 'close')}, then restart the machine (until then the marks of an open drive stay" in err


@WAITING
def test_a_second_drive_opened_by_hand_is_noted_beside_the_first_whose_time_stays(looked, capfd):
    """c08's session is over; what c07 left in memory or in /tmp is there still. A leak check goes by the time of the first."""
    looked.write("run/miao/opened", "c08\n")
    os.utime(looked.root / "run/miao/opened", (1_800_000_000, 1_800_000_000))
    by_hand(looked, "c07")
    cleanroom("close")
    assert status(capfd)[1][0] == TWO_WERE and (looked.root / "run/miao/opened").stat().st_mtime == 1_800_000_000
    for code in ("c07", "c08"):
        looked.drives({**DRIVE, "label": code})
        assert cleanroom("open", code, "--dry-run") == 3
        assert "private drives since the start: c08 and c07: restart the machine first" in capfd.readouterr().out


@WAITING
def test_of_two_opened_by_hand_both_are_noted(looked, capfd):
    looked.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    by_hand(looked, "c08", "/dev/sdb")
    by_hand(looked, "c07")
    cleanroom("close")
    assert unlocked(looked) == [] and "c07 and c08 were, since the start" in status(capfd)[1][0]


@WAITING
def test_of_two_opened_by_hand_the_one_that_is_locked_is_noted_though_the_other_stays_open(looked, capfd):
    """And the leak check of the other, once it is closed, does not go by the time of that note: nobody knows since when it was open."""
    looked.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    by_hand(looked, "c08", "/dev/sdb")
    by_hand(looked, "c07")
    (looked.folder / "fails-once").write_text("cryptsetup close c08\n", encoding="utf-8")
    assert cleanroom("close") == 4
    assert unlocked(looked) == ["c08"] and looked.read("run/miao/opened").startswith("c07")
    capfd.readouterr()
    assert cleanroom("close") == 1
    assert "cleanroom: leak check: NOT made: c08 was not opened by cleanroom, so it is not known since when to look" in capfd.readouterr().out.splitlines()
    assert unlocked(looked) == [] and "c07 and c08 were, since the start" in status(capfd)[1][0]


@WAITING
def test_status_says_to_close_the_session_before_the_restart_that_a_drive_opened_by_hand_wants(looked, capfd):
    assert cleanroom("open", "c07") == 0
    looked.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    looked.write("dev/mapper/old-c08", "/dev/sdb\n")
    code, (_, err) = status(capfd)
    assert code == 3 and err.startswith(f"cleanroom: c07 is open at {PLACE}: close it first: {typed.line('cleanroom', 'close')}; c08 is open under another name, old-c08, not by cleanroom: ")
