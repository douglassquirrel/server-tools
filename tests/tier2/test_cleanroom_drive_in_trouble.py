"""Tier 2: cleanroom with a private drive that is in trouble (a third reading, 25 December 2026): one that is full, that is pulled out while a closing waits or unmounts, that is slow or fails while it is written out, or
that holds a name which is no text. What is said last agrees with what is so, a backup is called whole only once it is on the backup drive, and a stop is heard also while card is asked. Stand-ins as in test_cleanroom_open.py."""
import fcntl
import json
import os

import pytest
from test_cleanroom_backup import (  # noqa: F401
    COPY,
    DRY,
    MARK,
    REAL,
    backed_up,
    pair,
)
from test_cleanroom_checks import DRIVE, box, cleanroom, job, status  # noqa: F401
from test_cleanroom_close import (  # noqa: F401
    CLOSED,
    COPIES,
    STATE,
    close,
    cut_off,
    ends,
    private,
    queue,
    state,
)
from test_cleanroom_edges import at_work, marks, odd
from test_cleanroom_open import LOWER, PLACE, calls, opened, ready  # noqa: F401
from test_cleanroom_stops import STOPS, stop, unlocked

from servertools import (
    card,
    cardbase,
    cleanroomclose,
    cleanroomlock,
    cleanroomquiet,
    cleanroomsteps,
    typed,
)

NOTES = "card's notes on c07 could not be written (Is a directory)"
SYNC = f"syncfs {PLACE}"
SYNC_COPY = f"syncfs /{COPY}"


@pytest.fixture(autouse=True)
def card_never_waits_by_itself(monkeypatch):
    """The waiting is cleanroom's own, which hears a stop: card's, for a job's end, hears none."""
    def waits(_clock, _seconds):
        raise AssertionError("card waits, and hears no stop")
    monkeypatch.setattr(cardbase.Clock, "sleep", waits)


def full(box):  # noqa: F811
    """The drive is full: card can write its state no more. (A folder stands where it writes: the same OSError from the same place, and no other.)"""
    (box.root / f"{STATE}.new").mkdir()


# A full drive: card's own notes never decide whether a drive is locked

def test_a_stop_while_it_waits_for_the_job_that_filled_the_drive_says_that_it_stays_open(private, capfd, monkeypatch):  # noqa: F811
    queue(private, job(7, "running"))
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: (full(private), stop()))
    lines, err = close(capfd, "--when-done", left=3)
    assert err == "cleanroom: c07 stays open: stopped by hand\n" and unlocked(private) == ["c07"] and "closing" not in marks(private)
    assert lines[-2:] == [NOTES, f"the card is still reserved on c07, for 24 hours at most: {typed.card('/data/work/card-queue', 'release')} frees it"]


def test_when_done_closes_a_full_drive_once_its_job_has_ended(private, capfd, monkeypatch):  # noqa: F811
    queue(private, job(7, "running"), job(8, "waiting"))
    full(private)
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: ends(private, 7))
    lines, err = close(capfd, "--when-done")
    assert err == "" and unlocked(private) == []
    assert lines == [NOTES, "job 8 (film) was waiting, and card cannot take it off its queue: it is passed over", "waiting for job 7 (film) to end; Ctrl-C leaves the drive open", *CLOSED]


def test_stop_now_on_a_full_drive_says_that_the_job_cannot_be_asked_to_stop(private, capfd):  # noqa: F811
    queue(private, job(7, "running"))
    full(private)
    _, err = close(capfd, "--stop-now", left=3)
    assert err == "cleanroom: c07 stays open: job 7 (film) runs, and card cannot ask it to stop: end it by hand, and close again, or shut the machine down: once it is off, the drive is locked\n" and "closing" not in marks(private)


def test_a_service_is_stopped_on_a_full_drive_and_the_drive_is_locked(private, capfd):  # noqa: F811
    services = private.root / "data/work/services"
    services.mkdir()
    private.write("data/work/services/talk.conf", "START=true\nSTOP=true\nHEALTH=true\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    private.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")
    full(private)
    lines, err = close(capfd)
    assert err == "" and lines == ["talk was stopped, but card's notes could not be written (Is a directory)", "stopped: the card's service talk, in-house-tools/page", *CLOSED[1:]]


def test_a_way_back_with_a_fault_does_not_hide_that_the_drive_stays_open(private, capfd, monkeypatch):  # noqa: F811
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    monkeypatch.setattr(cleanroomclose._Closing, "let_card_go", odd)
    lines, err = close(capfd, "--stop-now", left=3)
    assert err.startswith("cleanroom: c07 stays open: in use by less (812)") and "closing" not in marks(private)
    assert lines[-1] == "not all could be put back: a fault in cleanroom itself (ValueError: odd)"


def test_a_fault_of_our_own_at_one_drive_does_not_keep_the_other_open(cut_off, capfd, monkeypatch):  # noqa: F811
    real = cleanroomclose._close_one
    monkeypatch.setattr(cleanroomclose, "_close_one", lambda code, *more: odd() if code == "c07" else real(code, *more))
    _, err = close(capfd, left=3)
    assert unlocked(cut_off) == ["c07"] and err == "cleanroom: c07 stays open: a fault in cleanroom itself (ValueError: odd); if it says the same again, shut the machine down: once it is off, the drive is locked. Whether a stop of the machine is planned was not looked at\n"


def test_a_drive_that_will_not_be_locked_comes_with_the_lines_to_do_it_by_hand(private, capfd):  # noqa: F811
    (private.folder / "fails").write_text("umount /data/work\n", encoding="utf-8")
    _, err = close(capfd, left=4)
    assert err == (f"cleanroom: umount: for the test; c07 is NOT locked yet, it is still open: close it again ({typed.line('cleanroom', 'close')}), and do not unplug it; if it says the same again: sudo umount /data/work; sudo umount {LOWER}; "
                   f"sudo umount {PLACE}; sudo cryptsetup close c07; or shut the machine down: once it is off, the drive is locked\n")


# A stop is heard also while card is asked, and while a job is being stopped

@pytest.mark.parametrize("number", STOPS)
def test_a_stop_while_a_job_is_being_stopped_leaves_the_drive_open(private, capfd, monkeypatch, number):  # noqa: F811
    queue(private, job(7, "running"))
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: stop(number))
    _, err = close(capfd, "--stop-now", left=3)
    assert err == "cleanroom: c07 stays open: stopped by hand\n" and unlocked(private) == ["c07"]
    assert state(private)["jobs"][0]["stop"] is True and state(private)["reservation"] is None


@pytest.mark.parametrize("number", STOPS[:3])          # Ctrl-\ was heard before
def test_a_stop_while_card_is_asked_is_heard(private, capfd, monkeypatch, number):  # noqa: F811
    monkeypatch.setitem(card.VERBS, "reserve", lambda *_args: stop(number) or 0)
    _, err = close(capfd, "--when-done", left=3)
    assert err == "cleanroom: c07 stays open: stopped by hand\n" and unlocked(private) == ["c07"]


# Pulled out: asked by status, while a closing waits, and at its end

PULLED = "c07 was pulled out while it was open: what was written in its last moments may be lost"


@pytest.mark.parametrize("back", [(), ({**DRIVE, "path": "/dev/sdc"},)])
def test_status_says_that_a_drive_was_pulled_out(private, capfd, back):  # noqa: F811
    private.drives(*back)
    assert status(capfd) == (3, ("", f"cleanroom: c07 was pulled out while it was open: what is written there now is lost: do no more work; run {typed.line('cleanroom', 'close')}, and restart\n"))


def test_pulled_out_while_a_closing_waits_it_is_let_go_at_once(private, capfd, monkeypatch):  # noqa: F811
    queue(private, job(7, "running"))
    turns = iter([private.drives])          # a second turn would be waiting for a drive that is gone
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: next(turns)())
    lines, err = close(capfd, "--when-done", left=1)
    assert err == "" and PULLED in lines and lines[-1].startswith("c07 is let go") and unlocked(private) == [] and marks(private) == []


@pytest.mark.parametrize("fails", [False, True])
def test_pulled_out_while_it_is_unmounted_it_is_not_called_closed(private, capfd, monkeypatch, fails):  # noqa: F811
    """The kernel unmounts a drive that is gone without a word: what waited to be written is lost. Or the unmounting fails."""
    real = cleanroomsteps.umount

    def pulled(place):
        if place == PLACE:
            private.drives()
            if fails:
                raise cleanroomsteps.Failed("umount: for the test")
        real(place)
    monkeypatch.setattr(cleanroomsteps, "umount", pulled)
    lines, err = close(capfd, left=1)
    assert err == "" and PULLED in lines and lines[-1].startswith("c07 is let go") and unlocked(private) == [] and marks(private) == []
    assert not any("closed and locked" in line for line in lines) and lines.count(CLOSED[1]) == 1


# Written out before it is said to be

def test_close_writes_out_what_is_left_before_it_unmounts(private, capfd):  # noqa: F811
    assert close(capfd) == (CLOSED, "")
    assert calls(private)[calls(private).index("umount /data/work") - 1] == SYNC


def test_what_did_not_reach_the_drive_is_said_and_it_is_locked_all_the_same(private, capfd):  # noqa: F811
    (private.folder / "fails-once").write_text(SYNC, encoding="utf-8")
    lines, err = close(capfd, left=1)
    assert err == "" and unlocked(private) == [] and lines[-1].startswith("c07 is closed and locked, but NOT all that was written reached it: ")
    assert "NOT all that was written reached c07 (Input/output error): look at its files when it is open again" in lines


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_backup_is_written_out_before_it_is_compared_and_once_more_before_it_is_unmounted(pair, capfd):  # noqa: F811
    lines, _ = backed_up(capfd)
    did = calls(pair)
    assert did[did.index(REAL):did.index(f"umount /{COPY}")] == [REAL, SYNC_COPY, DRY, "systemctl restart auditd", SYNC_COPY]
    at = lines.index("copying c07 onto c08 ...")
    assert lines[at + 1:at + 4] == ["writing it out to c08: this may take some minutes, and Ctrl-C is heard once it has ended", "comparing the two, both read anew from the drives: this may take as long as the copy", "copied, and compared: the two are the same"]


def test_a_copy_that_did_not_reach_the_backup_is_not_called_the_same_and_leaves_no_mark(pair, capfd):  # noqa: F811
    (pair.root / MARK).unlink()
    pair.answers = ["c07 c08"]
    (pair.folder / "fails-once").write_text(SYNC_COPY, encoding="utf-8")
    lines, err = backed_up(capfd, "--adopt", left=4)
    assert err.startswith("cleanroom: what was copied did not reach c08 (Input/output error); both drives are locked; the copy stopped half way: the main drive is unharmed, and c08 holds some of it")
    assert unlocked(pair) == [] and not (pair.root / MARK).exists() and not any("the same" in line for line in lines)


def test_a_backup_pulled_out_while_it_is_written_out_is_not_called_the_same(pair, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomsteps, "syncfs", lambda _place: pair.drives({**DRIVE, "path": "/dev/sda"}))
    lines, err = backed_up(capfd, left=4)
    assert err.startswith("cleanroom: c08 was pulled out; both drives are locked; the copy stopped half way") and unlocked(pair) == [] and not any("the same" in line for line in lines)


def test_a_backup_pulled_out_after_the_comparing_is_not_called_closed_well(pair, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.umount
    monkeypatch.setattr(cleanroomsteps, "umount", lambda place: (pair.drives({**DRIVE, "path": "/dev/sda"}), real(place)))
    lines, err = backed_up(capfd, left=4)
    assert err.startswith("cleanroom: c08 was pulled out before it was locked") and unlocked(pair) == [] and not any("you can unplug" in line for line in lines)


# After a backup that stopped half way, the leak check is made too

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_a_backup_that_stopped_half_way_the_leak_check_is_made(pair, capfd):  # noqa: F811
    (pair.folder / "fails").write_text(f"{REAL}\n", encoding="utf-8")
    lines, err = backed_up(capfd, left=4)
    assert "the copy stopped half way" in err and lines[-1] == "leak check: nothing was written to the machine's own disks while c07 and c08 were open"
    assert not (pair.root / "run/miao/backup").exists()


def test_a_close_after_a_backup_killed_just_after_its_locks_makes_the_leak_check(private, capfd):  # noqa: F811
    close(capfd)
    private.write("run/miao/backup", "c07\n")
    lines, _ = close(capfd, left=1)
    assert lines[:2] == ["no private drive is open, but c07 was not closed to the end: what was left is done now", CLOSED[2]] and not (private.root / "run/miao/backup").exists()


# A name that is no text, and a fault in what only tells

def test_a_file_name_that_is_no_text_is_written_out_and_the_drive_is_locked(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomsteps, "changed_in_session", lambda *_args: (["caf\udce9.txt"], []))
    lines, err = close(capfd)
    assert err == "" and unlocked(private) == [] and any(line.endswith(": caf\\udce9.txt (changed)") for line in lines)


@pytest.mark.parametrize("fault, words", [(ValueError("odd"), "a fault in cleanroom itself (ValueError: odd)"), (OSError(5, "Input/output error"), "[Errno 5] Input/output error")])
def test_what_only_tells_never_keeps_a_drive_open(private, capfd, monkeypatch, fault, words):  # noqa: F811
    def fails(*_args):
        raise fault
    monkeypatch.setattr(cleanroomsteps, "changed_in_session", fails)
    lines, err = close(capfd)
    assert err == "" and lines == [*CLOSED[:2], f"which of the machine's own files this session changed cannot be told: {words}", *CLOSED[2:]]


# A stop at the very last moment of open

def test_a_stop_as_the_last_step_of_open_ends_does_not_leave_the_drive_open_unsaid(ready, capfd, monkeypatch):  # noqa: F811
    real = cleanroomquiet.Quiet.__exit__
    monkeypatch.setattr(cleanroomquiet.Quiet, "__exit__", lambda self, *why: (stop(), real(self, *why))[1])
    try:
        lines, err = opened(capfd)
    except KeyboardInterrupt:
        pytest.fail("the stop went past everything")
    assert err == "" and lines[-1].startswith("c07 is open at ") and unlocked(ready) == ["c07"]


# status beside a command that is at work, and the lock

def test_status_beside_a_backup_at_work_does_not_call_it_cut_off(cut_off, capfd):  # noqa: F811
    with at_work(cut_off):
        assert status(capfd) == (3, ("", f"cleanroom: c07 is open at {COPIES}/main; c08 is open at {COPIES}/copy: a cleanroom or work-backup is at work on them just now, in another window: wait for its end\n"))


def test_a_look_at_the_same_moment_does_not_refuse_a_close(private, capfd, monkeypatch):  # noqa: F811
    held = os.open(private.root / "run/miao/lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(held, fcntl.LOCK_SH)
    try:
        assert "at work" not in str(status(capfd))
        monkeypatch.setattr(cleanroomlock, "sleep", lambda _seconds: fcntl.flock(held, fcntl.LOCK_UN), raising=False)
        assert close(capfd) == (CLOSED, "")
    finally:
        os.close(held)


def test_the_state_card_leaves_behind_is_whole_after_a_stop(private, capfd, monkeypatch):  # noqa: F811
    """stop_after comes just after the reservation is written: it is taken back, though the closing was stopped there."""
    real = card.VERBS["reserve"]
    monkeypatch.setitem(card.VERBS, "reserve", lambda *args: (real(*args), stop())[0])
    close(capfd, "--when-done", left=3)
    assert json.loads(private.read(STATE))["reservation"] is None
