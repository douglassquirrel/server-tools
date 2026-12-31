"""Tier 2: cleanroom at the edges that a second reading found (25 December 2026): a stop during the leak check, two drives of which one cannot be closed, a fault half way, a drive opened under another name or pulled out and
put back in, two commands at once, and a page that starts again beside the drive. What is said last agrees with what is unlocked. Stand-ins as in test_cleanroom_open.py; the signals are real ones."""
import contextlib
import fcntl
import os
import signal
import threading

import pytest
from test_cleanroom_backup import backed_up, drives, pair, refused  # noqa: F401
from test_cleanroom_checks import DRIVE, box, cleanroom, status  # noqa: F401
from test_cleanroom_close import AGAIN, CLOSED, CLOSING, COPIES, close, cut_off, private  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    HELD,
    PAGE,
    PLACE,
    active,
    calls,
    kept_on_the_drive,
    not_opened,
    opened,
    ready,
)
from test_cleanroom_pages import CONF, EVERYDAY, VOICE, WOULD_START
from test_cleanroom_stops import STOPS, stop, stop_after, unlocked

from servertools import cleanroombackuprun, cleanroomclose, cleanroomopen, cleanroomsteps, typed

real_ask = cleanroombackuprun.ask
MARKS = ("open", "client", "closing")


def marks(machine):
    return [name for name in MARKS if (machine.root / "run/miao" / name).exists()]


# A stop once the last drive is locked: the leak check is made all the same, and the marks go

@pytest.mark.parametrize("number", STOPS)
def test_a_stop_during_the_leak_check_does_not_cut_it_off(private, capfd, monkeypatch, number):  # noqa: F811
    real, sent = cleanroomclose.leakcheck.written_since, []
    monkeypatch.setattr(cleanroomclose.leakcheck, "written_since", lambda *args: (sent.append(stop(number)), real(*args))[1])
    lines, err = close(capfd)
    assert sent and (lines, err, marks(private)) == (CLOSED, "", [])


def test_a_stop_just_after_a_drive_that_was_only_unlocked_is_locked_does_not_cut_the_rest_off(private, capfd, monkeypatch):  # noqa: F811
    private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if "/dev/mapper/" not in line))
    private.write("run/miao/log-word", "")          # as a closing leaves it that looked at the log, unmounted, and could not lock
    sent = stop_after(monkeypatch, "cryptsetup close")
    lines, err = close(capfd)
    assert sent and err == "" and lines[-1] == CLOSED[-1] and marks(private) == []


def test_a_drive_that_was_unmounted_by_hand_is_locked_and_nobody_looked_at_its_log(private, capfd):  # noqa: F811
    private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if "/dev/mapper/" not in line))
    lines, err = close(capfd, left=1)
    assert err == "" and "note: whether the command log is whole was not looked at before it was moved off the drive" in lines and unlocked(private) == []


def test_letting_go_of_a_drive_that_was_pulled_out_is_not_cut_off(private, capfd, monkeypatch):  # noqa: F811
    private.drives()
    sent = stop_after(monkeypatch, "umount -l")
    lines, err = close(capfd, left=1)
    assert sent and err == "" and lines[-1].startswith("c07 is let go") and unlocked(private) == [] and marks(private) == []


def test_a_close_that_finds_the_marks_of_one_cut_off_makes_the_leak_check_and_takes_them_away(private, capfd):  # noqa: F811
    close(capfd)
    for name in MARKS:
        private.write(f"run/miao/{name}", "c07\n")
    lines, err = close(capfd, left=1)
    assert (lines, err, marks(private)) == (["no private drive is open, but c07 was not closed to the end: what was left is done now", CLOSED[2], "Restart the machine before any other work: sudo reboot"], "", [])
    assert close(capfd) == (["no private drive is open: nothing to do"], "")


@pytest.mark.parametrize("why, words", [(cleanroomclose.leakcheck.Refused("/proc/self/mountinfo cannot be read"), "/proc/self/mountinfo cannot be read"), (ValueError("odd"), "a fault in cleanroom itself (ValueError: odd)")])
def test_a_leak_check_that_is_refused_or_has_a_fault_is_said_not_to_be_made(private, capfd, monkeypatch, why, words):  # noqa: F811
    def refuse(*_args):
        raise why
    monkeypatch.setattr(cleanroomclose.leakcheck, "written_since", refuse)
    lines, err = close(capfd, left=1)
    assert err == "" and f"leak check: NOT made: {words}" in lines and lines[-1] == CLOSED[-1] and marks(private) == []


# Two drives are open, and one of them cannot be closed

def test_when_the_first_cannot_be_unmounted_the_second_is_closed_and_the_first_is_named(cut_off, capfd):  # noqa: F811
    (cut_off.folder / "fails").write_text(f"umount {COPIES}/main\n", encoding="utf-8")
    lines, err = close(capfd, left=4)
    assert unlocked(cut_off) == ["c07"] and "c08 is closed and locked, but c07 is still open: do not unplug anything yet" in lines
    assert err.startswith(f"cleanroom: umount: for the test; c07 is NOT locked yet, it is still open: close it again ({typed.line('cleanroom', 'close')}), and do not unplug it; if it says the same again: sudo umount {COPIES}/main; sudo cryptsetup close c07; ")
    assert not any("you can unplug" in line for line in lines) and marks(cut_off)


def test_when_both_are_in_use_both_are_named(cut_off, capfd):  # noqa: F811
    cut_off.program(812, "rsync", f"{COPIES}/main/letter.txt", "0100000")
    os.symlink(f"{COPIES}/copy/letter.txt", cut_off.root / "proc/812/fd/4")
    _, err = close(capfd, left=3)
    assert unlocked(cut_off) == ["c07", "c08"]
    assert err == (f"cleanroom: c07 stays open: in use by rsync (812): {COPIES}/main/letter.txt: {AGAIN}; c08 stays open: in use by rsync (812): {COPIES}/copy/letter.txt: {AGAIN}: "
                   "do not unplug anything. Whether a stop of the machine is planned was not looked at\n")


def test_stopped_by_hand_at_the_first_the_second_is_not_begun_and_is_named(cut_off, capfd, monkeypatch):  # noqa: F811
    cut_off.program(812, "rsync", f"{COPIES}/main/letter.txt", "0100000")
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: stop())
    _, err = close(capfd, "--when-done", left=3)
    assert unlocked(cut_off) == ["c07", "c08"] and err == f"cleanroom: c07 stays open: stopped by hand; c08 is open at {COPIES}/copy: do not unplug anything. Whether a stop of the machine is planned was not looked at\n"


# A fault half way: no traceback, and the drives are locked

def test_the_end_of_the_input_at_the_question_is_no_yes(pair, capfd, monkeypatch):  # noqa: F811
    def ended(_question):
        raise EOFError
    monkeypatch.setattr(cleanroombackuprun, "ask", real_ask)
    monkeypatch.setattr("builtins.input", ended)
    refused(pair, capfd, "not copied: yes was not typed")


def test_a_second_drive_pulled_out_during_the_first_passphrase_is_said(pair, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.unlock

    def pulled(device, code):
        pair.drives({**DRIVE, "path": "/dev/sda", "label": "c07"})
        return real(device, code)
    monkeypatch.setattr(cleanroomsteps, "unlock", pulled)
    refused(pair, capfd, "c08 is not there any more: was it pulled out?", locked=("c07",))


def test_a_drive_pulled_out_between_the_look_and_the_passphrase_is_said(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr("servertools.cleanroom._look", lambda *_args: ready.drives() or True)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == "cleanroom: c07 is not there any more: was it pulled out?; nothing was changed\n" and calls(ready) == []


def test_a_name_on_the_drive_that_is_no_text_is_refused_and_the_drive_is_locked(ready, capfd):  # noqa: F811
    kept_on_the_drive(ready, "code", "")
    (ready.root / HELD.lstrip("/") / "code").write_bytes(b"\xff\xfe")
    not_opened(ready, capfd, "the drive's name on it cannot be read: it is not text")


FAULT = "a fault in cleanroom itself (ValueError: odd)"


def odd(*_args):
    raise ValueError("odd")


def test_a_fault_of_our_own_in_open_locks_the_drive_and_is_said_in_words(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomopen._Opening, "_overlay", odd)
    not_opened(ready, capfd, FAULT)


def test_a_way_back_that_has_a_fault_does_not_keep_the_drive_from_being_locked(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomopen._Opening, "_overlay", odd)
    monkeypatch.setattr(cleanroomsteps, "journal_as_before", odd)
    assert cleanroom("open", "c07") == 4
    assert unlocked(ready) == [] and capfd.readouterr().err == f"cleanroom: {FAULT}; and not all could be put back ({FAULT}): restart the machine before anything else\n"


def test_a_fault_of_our_own_before_the_copy_locks_both(pair, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroombackuprun._Run, "_look", odd)
    refused(pair, capfd, FAULT)


@pytest.mark.parametrize("step", ["copy", "write_record", "shut"])
def test_a_fault_of_our_own_after_the_word_is_given_locks_both(pair, capfd, monkeypatch, step):  # noqa: F811
    monkeypatch.setattr(cleanroombackuprun._Run, step, odd)
    _, err = backed_up(capfd, left=4)
    assert unlocked(pair) == [] and err.startswith(f"cleanroom: {FAULT}") and err.endswith(("both drives are locked; restart the machine\n", f"run once more: {typed.line('cleanroom', 'backup', 'c07', 'c08')}\n"))


def test_a_backup_whose_leak_check_cannot_be_made_says_so(pair, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.lock
    monkeypatch.setattr(cleanroomsteps, "lock", lambda code: (real(code), (pair.root / "run/miao/opened").unlink(missing_ok=True)))
    lines, _ = backed_up(capfd, left=1)
    assert "leak check: NOT made: /run/miao/opened cannot be read (No such file or directory), so it is not known since when to look" in lines


# A private drive opened by hand, under another name than its own

BY_HAND = "c07 is open under another name, old-c07, not by cleanroom: lock it by hand (sudo cryptsetup close old-c07), do not unplug it before, and restart the machine then: sudo reboot"
BY_HAND_AT = "c07 is open at /mnt/x under another name, old-c07, not by cleanroom: lock it by hand (sudo umount /mnt/x; sudo cryptsetup close old-c07), do not unplug it before, and restart the machine then: sudo reboot"


def opened_by_hand(box, at=None):  # noqa: F811
    box.write("dev/mapper/old-c07", "/dev/sda\n")
    if at:
        box.write("proc/mounts", box.read("proc/mounts") + f"/dev/mapper/old-c07 {at} ext4 rw 0 0\n")


@pytest.mark.parametrize("place, words", [(None, BY_HAND), ("/mnt/x", BY_HAND_AT)])
def test_status_and_close_and_open_name_a_drive_opened_under_another_name(box, capfd, place, words):  # noqa: F811
    opened_by_hand(box, place)
    assert status(capfd) == (3, ("", f"cleanroom: {words}\n"))
    assert close(capfd, left=3) == ([], f"cleanroom: {words}. Whether a stop of the machine is planned was not looked at\n")
    capfd.readouterr()
    assert cleanroom("open", "c08", "--dry-run") == 3
    assert capfd.readouterr() == ("", f"cleanroom: {words}; nothing was changed\n") and calls(box) == [] and unlocked(box) == ["old-c07"]


def test_the_session_beside_it_is_closed_and_unplug_is_not_said(private, capfd):  # noqa: F811
    private.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    private.write("dev/mapper/luks-c08", "/dev/sdb\n")
    lines, err = close(capfd, left=3)
    assert unlocked(private) == ["luks-c08"] and lines == [*CLOSED[:3], "c07 is closed and locked"]
    assert err == "cleanroom: c08 is open under another name, luks-c08, not by cleanroom: lock it by hand (sudo cryptsetup close luks-c08), do not unplug it before, and restart the machine then: sudo reboot. Whether a stop of the machine is planned was not looked at\n"


def test_the_marks_stay_while_a_drive_is_open_by_hand_and_go_with_the_next_close(private, capfd):  # noqa: F811
    """An everyday page starts as soon as they are gone (gardener's reading of 37e7aa6, 27 December 2026)."""
    private.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    private.write("dev/mapper/luks-c08", "/dev/sdb\n")
    close(capfd, left=3)
    assert "open" in marks(private)
    (private.root / "dev/mapper/luks-c08").unlink()
    lines, _ = close(capfd, left=1)
    assert lines[-1] == "Restart the machine before any other work: sudo reboot" and marks(private) == []


def test_an_encrypted_disk_that_is_no_private_drive_is_nobodys_business(box, capfd):  # noqa: F811
    box.drives({**DRIVE, "label": "photos"})
    opened_by_hand(box)
    assert status(capfd)[0] == 0


# Whether a drive was pulled out is asked of what lies under its mapping, not of its label

def test_a_drive_pulled_out_and_put_back_in_is_let_go_and_what_was_lost_is_said(private, capfd):  # noqa: F811
    private.drives({**DRIVE, "path": "/dev/sdc"})
    lines, err = close(capfd, left=1)
    assert err == "" and f"umount -l {PLACE}" in calls(private)
    assert lines[0] == "c07 was pulled out while it was open, and put back in: nothing that was written after that is on it, and what was written just before may be lost"
    assert lines[-1].startswith("c07 is let go. Restart the machine now")


def test_a_drive_that_is_there_with_another_label_is_closed_as_any_other_and_never_by_force(private, capfd):  # noqa: F811
    private.drives({**DRIVE, "label": "photos"})
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    _, err = close(capfd, left=3)
    assert err.startswith("cleanroom: c07 stays open: in use by less (812)") and calls(private) == [] and unlocked(private) == ["c07"]


# Two commands at once

BUSY = "another cleanroom or work-backup is at work on this machine, in another window (pgrep -af 'cleanroom|work-backup' names it): wait for its end, or stop it there; if none is found, shut the machine down: once it is off, every drive is locked"


@contextlib.contextmanager
def at_work(box):  # noqa: F811
    folder = box.root / "run/miao"
    folder.mkdir(parents=True, exist_ok=True)
    held = os.open(folder / "lock", os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(held, fcntl.LOCK_EX)
    try:
        yield
    finally:
        os.close(held)


@pytest.mark.parametrize("args", [("open", "c07"), ("close",), ("close", "--stop-now"), ("backup", "c07", "c08")])
def test_while_one_is_at_work_another_is_refused(pair, capfd, args):  # noqa: F811
    with at_work(pair):
        capfd.readouterr()
        assert cleanroom(*args) == 3
    assert capfd.readouterr() == ("", f"cleanroom: {BUSY}; nothing was changed\n") and calls(pair) == [] and pair.asked == []


def test_a_look_is_not_kept_waiting_and_status_says_that_one_is_at_work(box, capfd):  # noqa: F811
    with at_work(box):
        assert cleanroom("open", "c07", "--dry-run") == 0
        assert status(capfd) == (0, ("cleanroom: no private drive is open, and none has been since the start\ncleanroom: a cleanroom or work-backup is at work just now, in another window\n", ""))


def test_a_second_open_while_the_first_waits_at_its_passphrase_is_refused(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomclose, "leak_check", lambda *_args: True)
    real, second = cleanroomsteps.unlock, []

    def asked(device, code):
        ready.drives({**DRIVE, "label": "c08", "path": "/dev/sdb"}, DRIVE)
        second.append(cleanroom("open", "c08"))
        return real(device, code)
    monkeypatch.setattr(cleanroomsteps, "unlock", asked)
    assert cleanroom("open", "c07") == 0
    assert second == [3] and BUSY in capfd.readouterr().err and unlocked(ready) == ["c07"]
    monkeypatch.setattr(cleanroomsteps, "unlock", real)
    close(capfd)
    assert cleanroom("open", "c07") == 0                 # once they have ended, the next is free


# A page that is started again beside the drive

def test_a_page_known_only_by_its_file_that_starts_again_beside_the_drive_keeps_it_shut(ready, capfd, monkeypatch):  # noqa: F811
    """Between two tries of systemd the file holds the number of a process that has ended, so the first look finds no page."""
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    ready.write(f"etc/systemd/system/{PAGE}", "# server-boot {}\n[Service]\n")
    ready.write(VOICE.lstrip("/"), "811\n")
    (ready.folder / "active").write_text("auditd\nsystemd-journald\n", encoding="utf-8")
    (ready.folder / "activating").write_text(f"{PAGE}\n", encoding="utf-8")
    start = cleanroomsteps.start_programs

    def started(units):
        if not (ready.root / "proc/812").exists():
            ready.program(812, "python3", "/run/x", group=f"system.slice/{PAGE}")
            ready.write(VOICE.lstrip("/"), "812\n")
        return start(units)
    monkeypatch.setattr(cleanroomsteps, "start_programs", started)
    assert cleanroom("open", "c07") == 4
    assert unlocked(ready) == [] and not (ready.root / "run/miao/open").exists()
    assert capfd.readouterr().err == f"cleanroom: a page that must not run while a private drive is open runs: python3 (812), of {VOICE}: {WOULD_START}, when programs had been started beside the drive: c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot\n"


def test_a_program_started_again_with_no_condition_is_named_to_be_looked_at(ready, capfd):  # noqa: F811
    other = "server-boot-in-house-tools.other.service"
    ready.write(f"etc/systemd/system/{other}", EVERYDAY.format("/run/miao/open").replace("not_if", "only_if").replace("Exists=!", "Exists="))
    lines, err = opened(capfd)
    said = "beside the drive, as added with no condition on one (--only-if-exists or --not-if-exists /run/miao/open): in-house-tools/page"
    assert err == "" and lines[lines.index("started again, with their output on the drive: in-house-tools/other, in-house-tools/page") + 1] == said
    assert {other, PAGE} <= set(active(ready))


# A stop while /data/work is made read-only

@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGHUP])
def test_a_stop_while_the_work_disk_is_made_read_only_makes_it_writable_again(ready, capfd, monkeypatch, number):  # noqa: F811
    before = ready.read("proc/mounts")
    sent = stop_after(monkeypatch, "mount -o remount,ro /data/work", number)
    assert cleanroom("open", "c07") == 3
    assert sent and ready.read("proc/mounts") == before and capfd.readouterr().err == "cleanroom: stopped by hand; c07 is locked, and all is as it was\n"


# The marks and the folder of the closing, seen by status

@pytest.mark.parametrize("gone", ["run/miao/open", "overlay"])
def test_status_does_not_call_a_half_made_opening_open(private, capfd, gone):  # noqa: F811
    if gone == "overlay":
        private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if not line.startswith("overlay /data/work")))
    else:
        (private.root / gone).unlink()
    assert status(capfd) == (3, ("", f"cleanroom: c07 is at {PLACE}, but it is only half open: an opening or a closing of it was cut off: do no private work; run {typed.line('cleanroom', 'close')}, and restart\n"))


def test_a_close_with_the_mark_gone_locks_it(private, capfd):  # noqa: F811
    (private.root / "run/miao/open").unlink()
    close(capfd)
    assert unlocked(private) == [] and calls(private)[-1] == CLOSING[-1]


# Pages beside a backup; a settings file that close cannot use; a step that stands still

@pytest.mark.parametrize("late", [False, True])
def test_a_page_that_must_not_run_keeps_a_backup_from_being_made(pair, capfd, monkeypatch, late):  # noqa: F811
    pair.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")

    def begins(*_args):
        pair.write(VOICE.lstrip("/"), "812\n")
        pair.program(812, "python3", "/run/x")
        return "yes"
    if late:
        monkeypatch.setattr(cleanroombackuprun, "ask", begins)
    else:
        begins()
    said, _ = f"python3 (812), of {VOICE}: end it first", capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    heard = capfd.readouterr()
    assert said in (heard.err if late else heard.out) and unlocked(pair) == [] and (late or calls(pair) == [])


def test_a_close_whose_settings_cannot_be_used_says_what_it_did_not_look_at(private, capfd):  # noqa: F811
    private.write("etc/cleanroom.conf", "nonsense\n")
    lines, _ = close(capfd, left=1)
    assert lines[0] == "/etc/cleanroom.conf: line 1: not KEY=value: 'nonsense': so card's jobs were not looked at, and none of its services was stopped"


def test_an_opening_and_a_backup_whose_step_stands_still_say_so(ready, capfd, monkeypatch):  # noqa: F811
    from servertools import cleanroomquiet
    said = threading.Event()
    monkeypatch.setattr(cleanroomquiet, "LIMIT", 0.01)
    monkeypatch.setattr(cleanroomquiet, "print", lambda *words, **where: (print(*words, **where), said.set()), raising=False)
    real = cleanroomsteps.remount
    monkeypatch.setattr(cleanroomsteps, "remount", lambda *args: (said.wait(10), real(*args))[-1])
    lines, err = opened(capfd)
    assert err == "" and any(line.startswith("this has taken over a minute") and line.endswith("Ctrl-C is heard once this step has ended") for line in lines)


def test_a_page_that_must_not_run_is_not_offered_to_be_started(ready, capfd):  # noqa: F811
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE=in-house-tools/page\n")
    lines, _ = opened(capfd, more=("--pages-stopped",))
    assert "left stopped, as told: in-house-tools/page" in lines and not any("to start one" in line for line in lines)


# A page that is being stopped runs still (gardener's reading of the stand-ins, 27 December 2026, 6; PLAN.md, Settled 332)

def says(box, word):  # noqa: F811
    (box.folder / "unit-says").write_text(f"{PAGE} {word}\n", encoding="utf-8")


@pytest.mark.parametrize("word, runs", [("active", True), ("activating", True), ("reloading", True), ("inactive", False), ("failed", False), ("unknown", False)])
def test_whether_a_program_runs_or_will(ready, word, runs):  # noqa: F811
    says(ready, word)
    assert cleanroomsteps.runs_or_will(PAGE) is runs


def test_one_that_is_being_stopped_runs_still(ready):  # noqa: F811
    says(ready, "deactivating")
    assert cleanroomsteps.runs_or_will(PAGE) is True


def test_a_systemd_that_says_nothing_never_means_that_it_does_not_run(ready):  # noqa: F811
    says(ready, "")
    with pytest.raises(cleanroomsteps.Failed, match=f"systemctl does not say whether {PAGE} runs"):
        cleanroomsteps.runs_or_will(PAGE)


@pytest.mark.parametrize("word, words", [("deactivating", "in-house-tools/page"), ("", "systemctl does not say whether")])
def test_a_drive_is_not_opened_beside_a_page_that_is_being_stopped(ready, capfd, monkeypatch, word, words):  # noqa: F811
    """Its stop was asked for, and it had not ended: the last look before the drive is there goes by the same words."""
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE=in-house-tools/page\n")
    monkeypatch.setattr(cleanroomsteps, "stop_programs", lambda _units: says(ready, word))
    assert cleanroom("open", "c07", "--pages-stopped") == 4          # the invented page does not run again either, once the opening is undone
    assert words in capfd.readouterr().err and unlocked(ready) == []
