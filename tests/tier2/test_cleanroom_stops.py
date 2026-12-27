"""Tier 2: cleanroom stopped by hand, killed, or its window closed, at any moment (gardener's Request 54, point 3): what is said at the end agrees with what is unlocked, and nothing is left half done. The signals are
real ones, sent to this process as each step ends; the programs are stand-ins, as in test_cleanroom_open.py."""
import os
import signal
import subprocess
import sys
import threading
import time

import pytest
from conftest import STUBS
from test_cleanroom_backup import STEPS, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_close import CLOSED, close, job, private, queue  # noqa: F401
from test_cleanroom_open import OPENING, PAGE, active, calls, ready  # noqa: F401

from servertools import cleanroomclose, cleanroomsteps, stops, typed

STOPS = [signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT]


def stop(number=signal.SIGINT):
    assert signal.getsignal(number) != signal.SIG_DFL, "not heard: it would end Python at once, and pytest with it"
    os.kill(os.getpid(), number)


def stop_after(monkeypatch, beginning, number=signal.SIGINT, step="run"):
    """The signal comes just after the first call of a program that begins like this."""
    real, sent = getattr(cleanroomsteps, step), []

    def stepped(*argv):
        found = real(*argv)
        if not sent and " ".join(map(str, argv)).replace(os.environ["CLEANROOM_TEST_DIR"] + "/root", "").startswith(beginning):
            sent.append(argv)
            stop(number)
        return found
    monkeypatch.setattr(cleanroomsteps, step, stepped)
    return sent


def unlocked(box):  # noqa: F811
    return sorted(path.name for path in box.root.glob("dev/mapper/*"))


def ended(capfd):
    return capfd.readouterr().err


# open

@pytest.mark.parametrize("number", STOPS)
def test_a_stop_just_after_the_unlocking_locks_it_again(ready, capfd, monkeypatch, number):  # noqa: F811
    before = [signal.getsignal(one) for one in STOPS]
    stop_after(monkeypatch, "", number, step="unlock")
    assert cleanroom("open", "c07") == 3
    assert unlocked(ready) == [] and ended(capfd) == "cleanroom: stopped by hand; c07 is locked, and all is as it was\n"
    assert [signal.getsignal(one) for one in STOPS] == before


def test_a_stop_at_the_passphrase_asks_cryptsetup_and_says_that_nothing_was_changed(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *_args: stop())
    assert cleanroom("open", "c07") == 3
    assert "cryptsetup status c07" in calls(ready) and ended(capfd) == "cleanroom: c07 was not unlocked; nothing was changed\n"


def test_an_unlocking_cut_off_that_nobody_can_tell_the_end_of_is_said_to_be_not_locked(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *_args: stop())
    (ready.folder / "fails").write_text("cryptsetup status\n", encoding="utf-8")
    assert cleanroom("open", "c07") == 4
    assert "c07 is NOT locked" in ended(capfd)


@pytest.mark.parametrize("call", [step for step in OPENING if not step.startswith("cryptsetup")])
def test_a_closed_window_at_each_step_of_open_puts_all_back(ready, capfd, monkeypatch, call):  # noqa: F811
    sent = stop_after(monkeypatch, call, signal.SIGHUP)
    assert cleanroom("open", "c07") == 3
    assert sent and unlocked(ready) == [] and PAGE in active(ready) and ended(capfd).endswith("c07 is locked, and all is as it was\n")


# close

@pytest.mark.parametrize("number", STOPS)
@pytest.mark.parametrize("call", ["systemctl stop", "systemctl restart auditd", "umount", "cryptsetup close"])
def test_once_it_locks_no_stop_cuts_a_closing_off(private, capfd, monkeypatch, call, number):  # noqa: F811
    sent = stop_after(monkeypatch, call, number)
    lines, err = close(capfd)
    assert sent and err == "" and unlocked(private) == [] and lines[-1] == CLOSED[-1]


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_while_it_waits_leaves_the_drive_open_and_says_so(private, capfd, monkeypatch, number):  # noqa: F811
    queue(private, job(7, "running"))
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: stop(number))
    _, err = close(capfd, "--when-done", left=3)
    assert err.startswith("cleanroom: c07 stays open: stopped by hand") and unlocked(private) == ["c07"] and not (private.root / "run/miao/closing").exists()


def test_a_terminal_that_is_gone_cuts_nothing_off(private, monkeypatch):  # noqa: F811
    class Gone:
        def write(self, _text):
            raise OSError(5, "Input/output error")

        def flush(self):
            raise OSError(5, "Input/output error")
    monkeypatch.setattr(sys, "stdout", Gone())
    monkeypatch.setattr(sys, "stderr", Gone())
    assert cleanroom("close") == 0 and unlocked(private) == []


# backup

def test_a_stop_just_after_the_second_drive_was_unlocked_locks_both(pair, capfd, monkeypatch):  # noqa: F811
    real, asked = cleanroomsteps.unlock, []

    def second(device, code):
        found = real(device, code)
        asked.append(code)
        if code == "c08":
            stop()
        return found
    monkeypatch.setattr(cleanroomsteps, "unlock", second)
    _, err = backed_up(capfd, left=3)
    assert asked == ["c07", "c08"] and unlocked(pair) == [] and err == "cleanroom: stopped by hand; c08 and c07 are locked, and all is as it was\n"


@pytest.mark.parametrize("call", [step for step in STEPS[2:STEPS.index("mount -o remount,ro /data/work") + 1] if not step.startswith("rsync")])
def test_a_closed_window_at_each_step_before_the_copy_puts_all_back(pair, capfd, monkeypatch, call):  # noqa: F811
    sent = stop_after(monkeypatch, call, signal.SIGHUP)
    _, err = backed_up(capfd, left=3)
    assert sent and unlocked(pair) == [] and err.endswith("c08 and c07 are locked, and all is as it was\n")


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_while_it_copies_locks_both_and_one_that_cannot_be_locked_is_named(pair, capfd, monkeypatch, number):  # noqa: F811
    from servertools import cleanroombackuprun
    monkeypatch.setattr(cleanroombackuprun._Run, "copy", lambda self: stop(number))
    (pair.folder / "fails").write_text("cryptsetup close c08\n", encoding="utf-8")
    _, err = backed_up(capfd, left=4)
    assert unlocked(pair) == ["c08"] and "the copy stopped half way" in err and f"c08 is NOT locked: do not unplug it: run {typed.line('cleanroom', 'close')}" in err


@pytest.mark.parametrize("call", ["umount", "cryptsetup close"])
def test_once_it_locks_no_stop_cuts_a_backup_off(pair, capfd, monkeypatch, call):  # noqa: F811
    sent = stop_after(monkeypatch, call, signal.SIGHUP)
    lines, err = backed_up(capfd)
    assert sent and err == "" and unlocked(pair) == [] and lines[-1].startswith("c07 and c08 are closed and locked")


# A stop while cryptsetup runs (seen on 27 December 2026 on a real machine: killed half way through the unlocking, and `cryptsetup status` knew nothing of the drive then)

@pytest.fixture
def cryptsetup(tmp_path, monkeypatch):
    """cryptsetup at its prompt, and a kill of this process alone once it is there."""
    monkeypatch.setenv("UNLOCKING_TEST", str(tmp_path))
    monkeypatch.setenv("PATH", f"{STUBS / 'unlocking'}:/usr/bin:/bin")

    def kill_once_it_asks():
        while not (tmp_path / "begun").exists():
            time.sleep(0.01)
        os.kill(os.getpid(), signal.SIGTERM)

    def stopped_there():
        killing = threading.Thread(target=kill_once_it_asks)
        with pytest.raises(KeyboardInterrupt), stops.stopping_once():
            killing.start()
            cleanroomsteps.unlock("/dev/x", "c07")
        killing.join()
    return stopped_there


def runs(tmp_path):
    try:
        os.kill(int((tmp_path / "begun").read_text(encoding="ascii")), 0)
    except ProcessLookupError:
        return False
    return True


def test_a_stop_asks_cryptsetup_to_end_and_does_not_cut_it_off(cryptsetup, tmp_path):
    cryptsetup()
    assert (tmp_path / "heard").read_text(encoding="ascii") == "TERM\n" and not runs(tmp_path)


def test_a_cryptsetup_that_does_not_end_is_killed(cryptsetup, tmp_path, monkeypatch):
    monkeypatch.setattr(cleanroomsteps, "ENDS_WITHIN", 0.2, raising=False)
    (tmp_path / "deaf").touch()
    cryptsetup()
    assert not runs(tmp_path)


def test_a_stop_in_the_instant_in_which_it_is_started_leaves_none_at_its_prompt(cryptsetup, tmp_path, monkeypatch):
    real = subprocess.Popen

    def started_and_stopped(*args, **more):
        run = real(*args, **more)
        while not (tmp_path / "begun").exists():
            time.sleep(0.01)
        signal.raise_signal(signal.SIGTERM)
        return run
    monkeypatch.setattr(cleanroomsteps.subprocess, "Popen", started_and_stopped)
    with pytest.raises(KeyboardInterrupt), stops.stopping_once():
        cleanroomsteps.unlock("/dev/x", "c07")
    left = runs(tmp_path)
    if left:
        os.kill(int((tmp_path / "begun").read_text(encoding="ascii")), signal.SIGKILL)
    assert not left


# rsync's own children live a moment longer than rsync (seen on a real machine on 27 December 2026: "target is busy", and the backup stayed unlocked until `close`)

@pytest.fixture
def busy(monkeypatch):
    """A mount that is in use for the first so many tries; what is waited between them."""
    slept, left = [], {}

    class Mounted:
        mounts = (("/dev/mapper/c08", "/copy", "ext4", ("rw",)),)

    def umount(place):
        left["tries"] = left.get("tries", 0) + 1
        if left["tries"] <= left["busy"]:
            raise cleanroomsteps.Failed(f"umount: {place}: target is busy.")
        Mounted.mounts = ()

    def once_free(tries):
        left["busy"] = tries
        cleanroomsteps.umount_if_mounted("c08", "/copy")
        return left["tries"], slept
    monkeypatch.setattr(cleanroomsteps, "Machine", Mounted)
    monkeypatch.setattr(cleanroomsteps, "umount", umount)
    monkeypatch.setattr(cleanroomsteps, "sleep", slept.append)
    return once_free


def test_the_way_back_waits_for_what_is_just_ending_on_the_drive(busy):
    assert busy(3) == (4, [0.5, 0.5, 0.5])


def test_the_way_back_does_not_wait_for_ever(busy):
    with pytest.raises(cleanroomsteps.Failed, match="target is busy"):
        busy(1000)


def test_the_way_back_unmounts_at_once_what_nobody_uses(busy):
    assert busy(0) == (1, [])


def in_use(monkeypatch, tries):
    """Each of the two drives is in use for its first so many tries to unmount it; what is waited."""
    real, left, slept = cleanroomsteps.run, {"main": tries, "copy": tries}, []

    def run(*argv):
        name = str(argv[-1]).rpartition("/")[2]
        if argv[0] == "umount" and left.get(name):
            left[name] -= 1
            raise cleanroomsteps.Failed(f"umount: {name}: target is busy.")
        return real(*argv)
    monkeypatch.setattr(cleanroomsteps, "run", run)
    monkeypatch.setattr(cleanroomsteps, "sleep", slept.append)
    return slept


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_while_it_copies_waits_for_what_is_just_ending_on_the_drives(pair, capfd, monkeypatch, number):  # noqa: F811
    from servertools import cleanroombackuprun
    slept = in_use(monkeypatch, 2)
    monkeypatch.setattr(cleanroombackuprun._Run, "copy", lambda self: stop(number))
    _, err = backed_up(capfd, left=4)
    assert unlocked(pair) == [] and slept == [0.5] * 4
    assert err == ("cleanroom: stopped by hand; both drives are locked; the copy stopped half way: the main drive is unharmed, and c08 holds some of it: restart the machine, and run once more: "
                   f"{typed.line('cleanroom', 'backup', 'c07', 'c08')}\n")


def test_a_drive_that_cannot_be_unmounted_after_the_copy_is_tried_again(pair, capfd, monkeypatch):  # noqa: F811
    in_use(monkeypatch, 1)
    _, err = backed_up(capfd, left=4)
    assert unlocked(pair) == [] and err == "cleanroom: umount: copy: target is busy.; both drives are locked; restart the machine\n"


# A closed window and Ctrl-\\ go to every program of the terminal, and cryptsetup hears only Ctrl-C and a kill: the others would end it at once, in the midst of the unlocking (gardener, 27 December 2026)

@pytest.mark.parametrize("number", [signal.SIGHUP, signal.SIGQUIT])
def test_a_closed_window_does_not_cut_cryptsetup_off(cryptsetup, tmp_path, monkeypatch, number):
    real = os.kill

    def to_all(process, sent):
        if process == os.getpid() and sent == signal.SIGTERM:
            real(int((tmp_path / "begun").read_text(encoding="ascii")), number)
        real(process, sent)
    monkeypatch.setattr(os, "kill", to_all)
    cryptsetup()
    assert (tmp_path / "heard").read_text(encoding="ascii") == "TERM\n" and not runs(tmp_path)


def test_what_we_hear_ourselves_is_as_it_was_after_cryptsetup_was_started(tmp_path, monkeypatch):
    monkeypatch.setenv("UNLOCKING_TEST", str(tmp_path))
    monkeypatch.setenv("PATH", "/no such folder")
    before = [signal.getsignal(one) for one in STOPS]
    with pytest.raises(cleanroomsteps.Failed):
        cleanroomsteps.unlock("/dev/x", "c07")
    assert [signal.getsignal(one) for one in STOPS] == before


# cryptsetup's exit code does not say that a drive is not unlocked: a signal just as it unlocks can give both (gardener, 27 December 2026)

def unlocked_and_failed(monkeypatch, code):
    """cryptsetup unlocks this drive, and does not end with 0."""
    real = cleanroomsteps.unlock
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda device, one: real(device, one) and one != code)


def test_a_drive_that_is_unlocked_though_cryptsetup_failed_is_locked(ready, capfd, monkeypatch):  # noqa: F811
    unlocked_and_failed(monkeypatch, "c07")
    assert cleanroom("open", "c07") == 3
    assert unlocked(ready) == [] and ended(capfd) == "cleanroom: c07 was not unlocked; c07 is locked, and all is as it was\n"


@pytest.mark.parametrize("code, locked", [("c07", "c07 is"), ("c08", "c08 and c07 are")])
def test_a_backups_drive_that_is_unlocked_though_cryptsetup_failed_is_locked(pair, capfd, monkeypatch, code, locked):  # noqa: F811
    unlocked_and_failed(monkeypatch, code)
    _, err = backed_up(capfd, left=3)
    assert unlocked(pair) == [] and err == f"cleanroom: {code} was not unlocked; {locked} locked, and all is as it was\n"


def test_a_failed_unlocking_that_nobody_can_tell_the_end_of_is_said_to_be_not_locked(ready, capfd):  # noqa: F811
    (ready.folder / "fails").write_text("cryptsetup open\ncryptsetup status\n", encoding="utf-8")
    assert cleanroom("open", "c07") == 4
    assert "c07 is NOT locked" in ended(capfd)


# systemd starts a unit five times in ten seconds and not once more (seen with auditd on 27 December 2026): an opening that fails restarts it up to three times, and a second one straight after it as often again

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_log_that_systemd_will_not_start_so_soon_again_is_started_all_the_same(private, capfd):  # noqa: F811
    (private.folder / "fails-once").write_text("systemctl restart auditd\n", encoding="utf-8")
    lines, err = close(capfd)
    assert err == "" and lines[-1] == CLOSED[-1] and unlocked(private) == []
    made = [call for call in calls(private) if call.endswith("auditd") and "is-active" not in call]
    assert made == ["systemctl restart auditd", "systemctl reset-failed auditd", "systemctl restart auditd"]
