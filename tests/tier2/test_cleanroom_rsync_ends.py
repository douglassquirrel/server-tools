"""Tier 2: nothing of rsync outlives the step of cleanroom backup that ran it (PLAN.md, Settled 373). On 29 December 2026, on a real machine, Ctrl-C while the two drives were compared ended rsync, and a process of
its own went on reading the backup, which then could not be unmounted and stayed unlocked. Real processes and real signals here; the drives are the invented ones of test_cleanroom_backup.py."""
import os
import signal
import subprocess
import threading
import time

import pytest
from conftest import STUBS
from test_cleanroom_backup import COPY, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_stops import in_use, unlocked

from servertools import cleanroombackuprun, cleanroomsteps, typed

HALF_WAY = {"look": 3, "copy": 4, "compare": 4}          # the exit code, by whether anything was copied


class Clinging:
    def __init__(self, pair, monkeypatch):  # noqa: F811
        self.pair, self.folder, self.monkeypatch, self.at_umount = pair, pair.folder, monkeypatch, []
        monkeypatch.setenv("PATH", f"{STUBS / 'clinging'}:{os.environ['PATH']}")
        monkeypatch.setattr("servertools.cleanroombackuprun.RSYNC_ENDS_WITHIN", 0.3, raising=False)
        umount = cleanroomsteps.umount

        def umounted(place):
            self.at_umount.append(self.lives())
            umount(place)
        monkeypatch.setattr(cleanroomsteps, "umount", umounted)

    def clings(self, phase, how):
        (self.folder / "clings").write_text(f"{phase} {how}\n", encoding="ascii")

    def number(self):
        return int((self.folder / "child").read_text(encoding="ascii"))

    def lives(self):
        """Whether rsync's process runs: one that has ended and was not cleared away yet does not."""
        if not (self.folder / "child").exists():
            return False
        said = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(self.number())], capture_output=True, text=True, check=False).stdout.strip()
        return bool(said) and not said.startswith("Z")

    def stopped(self, number, capfd, left):
        """The backup, stopped by this signal once rsync's process is there; what was said, and what went wrong."""
        def stop():
            until = time.monotonic() + 20
            while not (self.folder / "child").exists() and time.monotonic() < until:
                time.sleep(0.01)
            os.kill(os.getpid(), number)
        stopping = threading.Thread(target=stop)
        stopping.start()
        try:
            return backed_up(capfd, left=left)
        finally:
            stopping.join()


@pytest.fixture
def clinging(pair, monkeypatch):  # noqa: F811
    found = Clinging(pair, monkeypatch)
    yield found
    if found.lives():
        os.kill(found.number(), signal.SIGKILL)


@pytest.mark.parametrize("phase", HALF_WAY)
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP], ids=["Ctrl-C", "TERM", "the window closed"])
def test_a_stop_ends_rsyncs_own_processes_before_a_drive_is_unmounted(clinging, capfd, number, phase):
    clinging.clings(phase, "deaf")
    _, err = clinging.stopped(number, capfd, HALF_WAY[phase])
    assert clinging.at_umount == [False, False] and unlocked(clinging.pair) == []
    assert err.startswith("cleanroom: stopped by hand; ") and "NOT locked" not in err


def test_it_is_asked_first_so_that_it_takes_its_half_written_file_away(clinging, capfd, monkeypatch):
    """Killed at once it would leave .NAME.XXXXXX on the backup, and the next look would count that among the files to be deleted."""
    monkeypatch.setattr("servertools.cleanroombackuprun.RSYNC_ENDS_WITHIN", 10, raising=False)
    clinging.clings("copy", "tidy")
    (clinging.folder / "half-written").touch()
    clinging.stopped(signal.SIGTERM, capfd, 4)
    assert not (clinging.folder / "half-written").exists() and not clinging.lives()


def test_what_an_rsync_that_failed_leaves_is_ended_too(clinging, capfd):
    clinging.clings("copy", "left")
    _, err = backed_up(capfd, left=4)
    assert clinging.at_umount == [False, False] and err.startswith("cleanroom: rsync: for the test; both drives are locked; ")


def test_a_stop_in_the_instant_in_which_rsync_is_started_leaves_nothing_of_it(clinging, capfd, monkeypatch):
    clinging.clings("look", "deaf")
    real = subprocess.Popen

    def started_and_stopped(argv, **more):
        run = real(argv, **more)
        if argv[0] == "rsync":
            while not (clinging.folder / "child").exists():
                time.sleep(0.01)
            signal.raise_signal(signal.SIGTERM)
        return run
    monkeypatch.setattr(subprocess, "Popen", started_and_stopped)
    backed_up(capfd, left=3)
    assert clinging.at_umount == [False, False] and not clinging.lives()


def test_one_that_not_even_a_kill_ends_is_named_with_its_drive_and_not_waited_for_without_end(clinging, capfd, monkeypatch):
    """As on a drive that hangs: the kernel lets go of no process that waits for it."""
    clinging.clings("compare", "deaf")
    in_use(monkeypatch, 1_000_000)
    sent, killpg = [], os.killpg

    def not_heard(group, number):
        if number == 0:          # it is asked whether there is such a group: nothing is sent
            return killpg(group, number)
        if not sent:
            clinging.pair.program(clinging.number(), "rsync", f"/{COPY}/film.mov")
        sent.append((group, number))
    monkeypatch.setattr(os, "killpg", not_heard)
    lines, err = clinging.stopped(signal.SIGINT, capfd, 4)
    killpg(sent[0][0], signal.SIGKILL)
    assert [number for _, number in sent] == [signal.SIGTERM, signal.SIGKILL]
    assert f"rsync was asked to end, then killed, and still runs: c08 is in use by it (process {clinging.number()}), and cannot be locked before it has ended" in lines
    assert f"c08 and c07 are NOT locked: do not unplug them: run {typed.line('cleanroom', 'close')}" in err.replace("c07 and c08", "c08 and c07")


def test_and_where_its_drive_cannot_be_told_both_may_be_in_use(clinging, capfd, monkeypatch):
    clinging.clings("compare", "deaf")
    in_use(monkeypatch, 1_000_000)
    sent, killpg = [], os.killpg
    monkeypatch.setattr(os, "killpg", lambda group, number: sent.append(group) if number else killpg(group, number))
    lines, _ = clinging.stopped(signal.SIGINT, capfd, 4)
    killpg(sent[0], signal.SIGKILL)
    said = next(line for line in lines if line.startswith("rsync"))
    assert said.startswith("rsync was asked to end, then killed, and still runs: c07 or c08 may be in use by it (process") and str(clinging.number()) in said


def test_a_group_that_has_gone_is_sent_nothing_as_its_number_may_be_anybodys(pair, capfd, monkeypatch):  # noqa: F811
    sent, killpg = [], os.killpg
    monkeypatch.setattr(os, "killpg", lambda group, number: sent.append(number) if number else killpg(group, number))
    lines, err = backed_up(capfd)
    assert err == "" and sent == [] and lines[-1].startswith("c07 and c08 are closed and locked")


# What could not be undone after a copy that was stopped is said, and the command log is moved there as it is everywhere (gardener's Request 138, point 1)

def test_after_a_stopped_copy_it_says_why_a_drive_is_not_locked(pair, capfd, monkeypatch):  # noqa: F811
    in_use(monkeypatch, 1_000_000)
    monkeypatch.setattr(cleanroombackuprun._Run, "copy", lambda self: os.kill(os.getpid(), signal.SIGINT))
    _, err = backed_up(capfd, left=4)
    assert (f"are NOT locked: do not unplug them: run {typed.line('cleanroom', 'close')} "
            "(umount: copy: target is busy.; umount: main: target is busy.; cryptsetup: Device c08 is still in use.; cryptsetup: Device c07 is still in use.); the copy stopped half way") in err


def no_settings(box, monkeypatch):  # noqa: F811
    """From the copy on auditd's settings cannot be written."""
    real = cleanroomsteps.write

    def write(path, text):
        if path == cleanroomsteps.AUDIT_CONF:
            raise cleanroomsteps.Failed(f"{path} cannot be written: No space left on device")
        real(path, text)

    def begin(*_args):
        monkeypatch.setattr(cleanroomsteps, "write", write)
        os.kill(os.getpid(), signal.SIGINT)
    return begin


NOT_MOVED = "note: the command log cannot be moved off the drive (/etc/audit/auditd.conf cannot be written: No space left on device): auditd is stopped, so no program is written down until the restart"


def test_after_a_stopped_copy_a_command_log_that_cannot_be_moved_is_said_and_holds_no_drive(pair, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroombackuprun._Run, "copy", no_settings(pair, monkeypatch))
    lines, err = backed_up(capfd, left=4)
    assert NOT_MOVED in lines and "auditd" not in (pair.folder / "active").read_text(encoding="utf-8").split()
    assert unlocked(pair) == [] and "; both drives are locked; the copy stopped half way" in err


def test_and_before_the_copy_too(pair, capfd, monkeypatch):  # noqa: F811
    """The way back of `open` is the same one."""
    monkeypatch.setattr(cleanroomsteps.OnceLocked, "close_work", no_settings(pair, monkeypatch))
    lines, err = backed_up(capfd, left=4)
    assert NOT_MOVED in lines and unlocked(pair) == []
    assert "not all could be put back (/etc/audit/auditd.conf cannot be written: No space left on device): restart the machine before anything else" in err


def test_on_the_way_back_nothing_says_that_the_log_stays_in_memory(pair, capfd, monkeypatch):  # noqa: F811
    """It goes back to where it was a moment later."""
    monkeypatch.setattr(cleanroomsteps.OnceLocked, "close_work", lambda self: os.kill(os.getpid(), signal.SIGINT))
    lines, err = backed_up(capfd, left=3)
    assert err == "cleanroom: stopped by hand; c08 and c07 are locked, and all is as it was\n" and not any("until the next start" in line for line in lines)


def test_a_drive_that_was_locked_before_the_other_failed_is_not_said_to_have_failed(pair, capfd, monkeypatch):  # noqa: F811
    """The first try locks the backup and fails at the main drive; the way back has the main drive left."""
    (pair.folder / "fails-once").write_text("cryptsetup close c07", encoding="utf-8")
    _, err = backed_up(capfd, left=4)
    assert err == "cleanroom: cryptsetup: for the test; both drives are locked; restart the machine\n" and unlocked(pair) == []
