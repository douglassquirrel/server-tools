"""Tier 2: what gardener's reading of d83a309 found on 25 December 2026: close says "do not switch the machine off" until all is written out; a drive with a label that is no text, an lsblk that fails and a queue of card's that
cannot be read keep no private drive open without a way on; a backup copies by content, as it compares; its mark is there whole or not at all; and a fault that nobody expected has an exit code of its own.
Stand-ins as in test_cleanroom_open.py."""
import fcntl
import json
import os
import threading

import pytest
from test_cleanroom_backup import (  # noqa: F401
    COPY,
    MAIN,
    MARK,
    backed_up,
    pair,
    refused,
)
from test_cleanroom_checks import DRIVE, box, cleanroom, job, status  # noqa: F401
from test_cleanroom_close import (  # noqa: F401
    CLOSED,
    STATE,
    UNASKED,
    close,
    private,
    queue,
)
from test_cleanroom_drive_in_trouble import PULLED
from test_cleanroom_edges import marks, odd
from test_cleanroom_open import (  # noqa: F401
    PLACE,
    a_drive_with,
    calls,
    ready,
    refused_backup,
)
from test_cleanroom_stops import stop, unlocked

from servertools import (
    cardapart,
    cleanroomclose,
    cleanroomlog,
    cleanroomquiet,
    cleanroomsteps,
    typed,
)

SYNCFS = f"syncfs {PLACE}"
OVER_A_MINUTE = "this has taken over a minute: "
NOT_OFF = (f"{OVER_A_MINUTE}not all that was written may be on c07 yet, and a slow drive takes long: do not switch the machine off, and do not unplug it. "
           "If nothing comes for an hour, it does not answer: switch the machine off then, and look at its files when it is open again")
OFF = f"{OVER_A_MINUTE}the drive may not be answering."
AGAIN = f"run once more: {typed.line('cleanroom', 'backup', 'c07', 'c08', '--adopt')}"


# 1. Written out first, and nobody is told to switch off before it is

def stands_still(monkeypatch, within=10, passes=0):
    """What has a step, the first time after so many passes, stand still until cleanroom has said that it waits, or for `within` seconds; no other step takes a minute."""
    said, watched = threading.Event(), []
    put, enter = cleanroomquiet.put, cleanroomquiet.Quiet.__enter__
    monkeypatch.setattr(cleanroomquiet, "put", lambda words, screen: (put(words, screen), said.set() if OVER_A_MINUTE in words else None))
    monkeypatch.setattr(cleanroomquiet.Quiet, "__enter__", lambda self: (watched.append(self), enter(self))[1])

    def stand_still(module, name):
        work, stood = getattr(module, name), []

        def still(*args, **more):
            stood.append(1)
            if len(stood) == passes + 1:
                monkeypatch.setattr(cleanroomquiet, "LIMIT", 0.01)
                watched[-1].heard()                 # its minute begins now, and is a short one
                said.wait(within)
                monkeypatch.setattr(cleanroomquiet, "LIMIT", 60)
            return work(*args, **more)
        monkeypatch.setattr(module, name, still)
    return stand_still


@pytest.fixture
def slow(private, monkeypatch):  # noqa: F811
    private.stand_still = stands_still(monkeypatch)
    return private


def waits(lines):
    return [line for line in lines if line.startswith(OVER_A_MINUTE)]


def test_all_is_written_out_before_anything_else_is_done_and_once_more_before_the_unmounting(private, capfd):  # noqa: F811
    close(capfd)
    did = calls(private)
    assert did[0] == SYNCFS and did.count(SYNCFS) == 2 and did[did.index("umount /data/work") - 1] == SYNCFS


@pytest.mark.parametrize("module, step", [(cardapart, "stop_services"), (cleanroomsteps, "write_out")])
def test_until_all_is_written_out_a_long_step_says_not_to_switch_off(slow, capfd, module, step):
    slow.stand_still(module, step)
    lines, err = close(capfd)
    assert err == "" and waits(lines) == [NOT_OFF]


def test_once_all_is_written_out_a_long_look_at_the_files_may_be_ended_by_switching_off(slow, capfd):
    slow.stand_still(cleanroomsteps, "changed_in_session")
    lines, _ = close(capfd)
    assert [line.startswith(OFF) for line in waits(lines)] == [True] and calls(slow)[0] == SYNCFS


def test_what_did_not_reach_the_drive_is_said_once(private, capfd):  # noqa: F811
    (private.folder / "fails").write_text(f"{SYNCFS}\n", encoding="utf-8")
    lines, err = close(capfd, left=1)
    assert err == "" and unlocked(private) == []
    assert [line for line in lines if line.startswith("NOT all")] == ["NOT all that was written reached c07 (Input/output error): look at its files when it is open again"]


def test_of_a_drive_that_was_pulled_out_a_long_look_says_nothing_of_unplugging_or_of_opening_it_as_before(slow, capfd):
    slow.drives()
    slow.stand_still(cleanroomclose.leakcheck, "written_since")
    lines, _ = close(capfd, left=1)
    assert PULLED in lines and waits(lines) == [f"{OVER_A_MINUTE}c07 is there no more, and what is left to do goes on: wait for the last line"]


# 2. The copy goes by content, as the comparing does

def test_a_file_that_differs_only_in_its_content_is_copied_too(pair, capfd):  # noqa: F811
    """rsync passes over a file of the same size and time unless it is told to look at the content (-c): a block that a failed write left wrong was found by the comparing each time, and never mended."""
    backed_up(capfd)
    copying = [call for call in calls(pair) if call.startswith("rsync -") and not call.startswith("rsync -aHAXnci ")]
    assert len(copying) == 1 and copying[0].startswith("rsync -aHAXc --delete ")


# 3. The mark is whole or not there

def new_backup(pair, mark=None):  # noqa: F811
    """A backup drive with no mark, or with this one, and the two codes ready to be typed."""
    (pair.root / MARK).unlink()
    if mark is not None:
        pair.write(MARK, mark)
    pair.answers = ["c07 c08"]


def test_the_mark_is_on_the_drive_itself_before_the_two_are_called_the_same(pair, capfd, monkeypatch):  # noqa: F811
    new_backup(pair)
    flushed, real = [], cleanroomsteps.flush
    monkeypatch.setattr(cleanroomsteps, "flush", lambda path: (flushed.append((os.fspath(path).replace(str(pair.root), ""), "the two are the same" in capfd.readouterr().out)), real(path)))
    backed_up(capfd, "--adopt")
    assert flushed == [(f"/{COPY}/.cleanroom-backup-log/pair.new", False), (f"/{COPY}", False)] and pair.read(MARK) == "MAIN=c07 BACKUP=c08\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_mark_that_cannot_be_written_whole_is_not_there_at_all(pair, capfd, monkeypatch):  # noqa: F811
    new_backup(pair)

    def full(*_args):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(cleanroomsteps, "flush", full)
    lines, err = backed_up(capfd, "--adopt", left=4)
    assert not (pair.root / MARK).exists() and unlocked(pair) == [] and not any("the same" in line for line in lines)
    assert err.startswith("cleanroom: the mark cannot be written on c08: No space left on device; both drives are locked; the copy is whole, but without its mark c08 is not taken as the backup of c07 yet: "
                          "take away on c07 what is no longer needed, or take a larger drive as the backup: delete nothing on c08; restart the machine, and run once more: ")
    assert "half way" not in err and err.rstrip().endswith("backup c07 c08 --adopt")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_too_full_for_its_mark_has_the_command_log_looked_at(pair, capfd, monkeypatch):  # noqa: F811
    """It stops for the same want of room (seen on a real machine, 31 December 2026)."""
    new_backup(pair)
    monkeypatch.setattr(cleanroomlog, "sleep", lambda _seconds: None)
    (pair.folder / "auditctl.drops").touch()

    def full(*_args):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(cleanroomsteps, "keep_whole", full)
    lines, _ = backed_up(capfd, "--adopt", left=4)
    assert any(line.startswith("NOT OK: the command log stopped before the end") for line in lines)


@pytest.mark.parametrize("mark", ["", "\n"])
def test_an_empty_mark_counts_as_none_for_adopt(pair, capfd, mark):  # noqa: F811
    new_backup(pair, mark)
    lines, err = backed_up(capfd, "--adopt")
    assert err == "" and "copied, and compared: the two are the same" in lines and pair.read(MARK) == "MAIN=c07 BACKUP=c08\n"


def test_an_empty_mark_without_adopt_is_refused_as_no_mark_is(pair, capfd):  # noqa: F811
    pair.write(MARK, "")
    refused(pair, capfd, "c08 has no backup mark, so it is not known to be the backup of c07: if it is, give --adopt")


def test_a_drive_with_an_empty_mark_is_never_copied_from(pair, capfd):  # noqa: F811
    """It is a backup whose first run was cut off: copied onto its main drive, it could put older files over newer ones."""
    new_backup(pair)
    pair.write(f"{MAIN}/.cleanroom-pair", "")
    refused(pair, capfd, "c07 carries an empty backup mark: a first backup onto it was cut off, so it cannot be copied from", args=("--adopt",))


def test_open_refuses_a_drive_with_an_empty_mark_and_says_the_ways_on(ready, capfd):  # noqa: F811
    a_drive_with(ready, "c08", "")
    refused_backup(ready, capfd, "c08", "c08 carries an empty backup mark: a first backup onto it was cut off: open its main drive instead, and run that backup again with --adopt "
                                        f"(if the main drive is lost or broken: {typed.line('cleanroom', 'open', 'c08', '--the-main-drive-is-lost')})")


def test_a_drive_with_an_empty_mark_can_be_opened_when_the_main_drive_is_lost(ready, capfd):  # noqa: F811
    a_drive_with(ready, "c08", "")
    capfd.readouterr()
    assert cleanroom("open", "c08", "--the-main-drive-is-lost") == 0
    assert f"cleanroom: c08 was the backup of another drive and is the main drive now: it needs a backup of its own ({typed.line('cleanroom', 'backup', 'c08', 'NEWCODE', '--adopt')})\n" in capfd.readouterr().out
    assert not (ready.root / "mnt/client/c08/.cleanroom-pair").exists() and (ready.root / "mnt/client/c08/cleanroom/was-a-backup").exists()


def test_run_it_again_says_adopt_where_it_was_given(pair, capfd):  # noqa: F811
    new_backup(pair)
    (pair.folder / "rsync-dry-2").write_text(">fc.t...... changed.txt\n", encoding="utf-8")
    lines, _ = backed_up(capfd, "--adopt", left=1)
    assert f"NOT the same after the copy: changed.txt: after the restart, {AGAIN}" in lines


def test_run_it_again_says_adopt_also_after_a_copy_that_stopped_half_way(pair, capfd):  # noqa: F811
    new_backup(pair)
    (pair.folder / "fails").write_text("rsync -aHAXc --delete\nrsync -aHAX --delete\n", encoding="utf-8")
    _, err = backed_up(capfd, "--adopt", left=4)
    assert err.endswith(f"restart the machine, and {AGAIN}\n")


# 4. What lsblk says keeps no drive open

def test_a_stick_whose_label_is_no_text_keeps_no_drive_open(private, capfd):  # noqa: F811
    private.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "M@ller", "fstype": "vfat"})
    path = private.folder / "lsblk.json"
    path.write_bytes(path.read_bytes().replace(b"M@ller", b"M\xfcller"))
    assert close(capfd) == (CLOSED, "")


def test_an_lsblk_that_fails_each_time_does_not_refuse_the_closing_and_forbids_the_unplugging(private, capfd):  # noqa: F811
    (private.folder / "lsblk-fails").touch()
    lines, err = close(capfd, left=3)
    assert unlocked(private) == [] and "open" in marks(private)          # what cannot be told is not "none is open": the marks stay until the restart, which is asked for, and no everyday page starts (Settled 325)
    assert lines == ["whether c07 is still plugged in cannot be told (lsblk: for the test): it is closed as if it were", *CLOSED[:3], "c07 is closed and locked"]
    assert err == "cleanroom: whether a private drive is open under another name cannot be told (lsblk: for the test): do not unplug anything before the restart. Whether a stop of the machine is planned was not looked at\n"


# 5. A queue of card's that cannot be read: said, and it keeps no drive open (until 25 December 2026, 22:41Z, it did)

@pytest.mark.parametrize("way", [(), ("--when-done",), ("--stop-now",)])
def test_a_queue_that_cannot_be_read_is_said_and_the_drive_is_closed(private, capfd, way):  # noqa: F811
    private.write(STATE, "{")
    lines, err = close(capfd, *way, left=1)
    assert err == "" and unlocked(private) == [] and lines[-1] == UNASKED
    assert any(line.startswith("/data/work/card-queue/state.json cannot be read: move it aside") for line in lines)


# 6. What nobody expected

FAULT = f"a fault in cleanroom itself (ValueError: odd): do not unplug anything: {typed.line('cleanroom', 'status')} says what is open; if that fails too, shut the machine down: once it is off, every drive is locked"


@pytest.mark.parametrize("args, name", [(("close",), "servertools.cleanroomclose._close_all"), (("status",), "servertools.cleanroomchecks.all_open"), (("open", "c07", "--dry-run"), "servertools.cleanroom._look")])
def test_a_fault_that_nobody_expected_has_an_exit_code_of_its_own_and_no_traceback(box, capfd, monkeypatch, args, name):  # noqa: F811
    monkeypatch.setattr(name, odd)
    capfd.readouterr()
    assert cleanroom(*args) == 6
    assert capfd.readouterr() == ("", f"cleanroom: {FAULT}\n")


def test_the_help_names_the_exit_code_for_it(capfd):
    assert cleanroom("--help") == 0
    assert "\n  6  a fault in cleanroom itself: do not unplug anything, and ask cleanroom status what is open\n" in capfd.readouterr().out


def test_a_mount_point_whose_name_is_no_text_is_in_nobodys_way(private, capfd):  # noqa: F811
    path = private.root / "proc/mounts"
    path.write_bytes(path.read_bytes() + b"/dev/sdz1 /media/M\xfcller vfat rw 0 0\n")
    assert status(capfd) == (0, (f"cleanroom: c07 is open at {PLACE}\n", ""))
    assert close(capfd) == (CLOSED, "")


# Two to improve: a wait that no stop ended, and the machine's own disk

def test_a_card_process_that_stands_still_with_cards_lock_does_not_hold_cleanroom_for_ever(private, capfd, monkeypatch):  # noqa: F811
    """Paused with Ctrl-Z just then, say. The timer ends the old code's endless wait; it must not be what ends this one."""
    queue(private, job(7, "running"))
    held, freed = [], []

    def free():
        freed.append(1)
        fcntl.flock(held[0], fcntl.LOCK_UN)
    timer = threading.Timer(5, free)

    def wait(_seconds):
        if not held:
            held.append(os.open(private.root / "data/work/card-queue/lock", os.O_RDONLY))
            fcntl.flock(held[0], fcntl.LOCK_EX)
            timer.start()
            stop()
    monkeypatch.setattr(cleanroomclose, "sleep", wait)
    lines, err = close(capfd, "--when-done", left=3)
    timer.cancel()
    os.close(held[0])
    assert not freed and err == "cleanroom: c07 stays open: stopped by hand\n" and "closing" not in marks(private)
    assert lines[-1] == f"the card is still reserved on c07, for 24 hours at most: {typed.card('/data/work/card-queue', 'release')} frees it"
    assert json.loads(private.read(STATE))["reservation"] is not None


def test_a_drive_that_is_pulled_out_as_the_last_place_is_unmounted_leaves_the_machines_own_disk_alone(private, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.umount

    def pulled(place):
        if place == PLACE:
            private.drives()
            raise cleanroomsteps.Failed("umount: for the test")
        real(place)
    monkeypatch.setattr(cleanroomsteps, "umount", pulled)
    lines, _ = close(capfd, left=1)
    assert PULLED in lines and [call for call in calls(private) if call.startswith("umount -l")] == [f"umount -l {PLACE}"]
    assert " /data/work ext4 ro" in private.read("proc/mounts")
