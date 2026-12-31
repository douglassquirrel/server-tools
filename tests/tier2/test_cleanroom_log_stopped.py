"""Tier 2: a command log that stopped in a session is said at its end (gardener, 30 December 2026, 07:38Z; PLAN.md, 375). On a full drive auditd drops what it cannot write, runs on and counts nothing as lost (seen with 4.1.2 on
Ubuntu 26.04): so a line of our own is sent and looked for, and the journal is asked for what auditd said meanwhile."""
import os
import re
import subprocess
from types import SimpleNamespace

import pytest
from test_cleanroom_backup import COPY, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_close import CLOSED, close, private  # noqa: F401
from test_cleanroom_open import HELD, PAGE, ready  # noqa: F401
from test_cleanroom_stops import stop_after

from servertools import cleanroomlog, cleanroomsteps

FULL = "Audit daemon has no space left on logging partition\n"


@pytest.fixture(autouse=True)
def no_time_passes(monkeypatch):
    monkeypatch.setattr(cleanroomlog, "sleep", lambda _seconds: None)


def drops(box, *lines):  # noqa: F811
    """auditd writes nothing more; what it wrote before."""
    (box.folder / "auditctl.drops").touch()
    return "".join(f"type=SYSCALL msg=audit({at}.250:7): arch=c000003e syscall=59\n" for at in lines)


def test_close_says_that_the_log_stopped_and_when_and_closes_all_the_same(private, capfd):  # noqa: F811
    private.write(f"{HELD[1:]}/log/audit/audit.log", drops(private, 1798615560, 1798615570))
    lines, err = close(capfd, left=1)
    said = "NOT OK: the command log stopped before the end: its last line is of 2026-12-30 07:26:10Z, so what was run after that is not in it"
    assert said in lines and lines.index(said) < lines.index("the command log is in memory now, until the next start")
    assert err == "" and lines[-1] == CLOSED[-1]


def test_a_log_with_no_line_at_all_is_said_too(private, capfd):  # noqa: F811
    drops(private)
    lines, _ = close(capfd, left=1)
    assert "NOT OK: the command log stopped before the end: it holds no line, so nothing that was run is in it" in lines


def test_a_full_drive_is_named_as_the_cause(private, capfd, monkeypatch):  # noqa: F811
    private.write(f"{HELD[1:]}/log/audit/audit.log", drops(private, 1798615570))
    monkeypatch.setattr("os.statvfs", lambda path: SimpleNamespace(f_bavail=0, f_bfree=4096, f_blocks=180_000, f_frsize=1024))          # ext4 keeps some blocks that nobody gets: seen on a full drive
    lines, _ = close(capfd, left=1)
    assert any(line.endswith("is not in it: its disk is full") for line in lines)


def test_a_gap_in_the_midst_is_told_by_the_journal(private, capfd):  # noqa: F811
    (private.folder / "journal").write_text(FULL, encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "NOT OK: the command log has a gap: its disk was full for a time (journalctl -t auditd says when), and what was run then is not in it" in lines


def test_a_journal_that_does_not_answer_is_not_known(private, capfd):  # noqa: F811
    (private.folder / "journal.code").write_text("1\n", encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "note: whether the command log is whole is not known (journalctl: journalctl: for the test)" in lines


def test_a_fault_of_our_own_in_the_look_keeps_no_drive_open(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomlog, "_gap", lambda: {}["no such thing"])
    lines, err = close(capfd, left=1)
    assert err == "" and lines[-1] == CLOSED[-1] and any(line.startswith("note: whether the command log is whole is not known") for line in lines)


def test_a_log_that_goes_on_is_passed_over(private, capfd):  # noqa: F811
    lines, _ = close(capfd)
    assert not any("the command log stopped" in line or "gap" in line for line in lines)


def test_backup_says_it_too(pair, capfd):  # noqa: F811
    pair.write(f"{COPY}/.cleanroom-backup-log/audit/audit.log", drops(pair, 1798615570))
    lines, err = backed_up(capfd, left=1)
    assert err == "" and any(line.startswith("NOT OK: the command log stopped before the end: its last line is of 2026-12-30 07:26:10Z") for line in lines)
    assert lines[-1].startswith("c07 and c08 are closed and locked")


def test_the_line_that_is_looked_for_is_of_its_own_each_time_and_is_no_word_of_the_drives(private, capfd):  # noqa: F811
    """A line of an earlier closing is no proof."""
    close(capfd)
    private.write("run/miao/audit/audit.log", "")
    log = private.read(f"{HELD[1:]}/log/audit/audit.log")
    assert len(set(re.findall(r"server-tools-proof-\w+", log))) == 1 and "c07" not in log and os.path.basename(HELD) not in log


# What a proof line alone did not show (gardener's reading of fc5e797, 31 December 2026, mend 1): each case tried with the real auditd 4.1.2 that day

AWAY = "NOT OK: the command log has a gap: auditd was started anew while the drive was open, and what was run while it was away is not in it"


def test_an_auditd_that_died_and_came_back_is_a_gap(private, capfd):  # noqa: F811
    (private.folder / "auditd.again").touch()
    lines, err = close(capfd, left=1)
    assert err == "" and AWAY in lines and lines[-1] == CLOSED[-1]


def test_backup_says_that_auditd_came_back_too(pair, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomsteps, "read_anew", (pair.folder / "auditd.again").touch)          # in the midst: before the comparing
    lines, _ = backed_up(capfd, left=1)
    assert AWAY in lines


def test_a_line_that_our_rule_did_not_write_is_no_proof(private, capfd):  # noqa: F811
    """auditctl -m writes a line of its own also where no program is written down any more."""
    (private.folder / "auditctl.no-programs").touch()
    (private.folder / "auditctl").write_text("No rules\n", encoding="utf-8")
    lines, err = close(capfd, left=1)
    said, = (line for line in lines if line.startswith("NOT OK: the command log"))
    assert said.startswith("NOT OK: the command log takes no program down, though auditd runs: our rule (key server-tools-exec) is not loaded")
    assert err == "" and lines[-1] == CLOSED[-1]


def test_a_program_that_is_not_there_though_the_rule_is_is_said(private, capfd):  # noqa: F811
    (private.folder / "auditctl.no-programs").touch()
    lines, _ = close(capfd, left=1)
    assert "NOT OK: the command log takes no program down, though auditd runs: the program that we ran to see it is not in it, though our rule is loaded" in lines


def test_a_caller_whom_the_rule_passes_over_is_no_fault_of_the_log(private, capfd):  # noqa: F811
    """A closing by a unit of systemd's has no login, and the rule is for those that have one: then the rule itself is asked."""
    (private.folder / "auditctl.no-programs").touch()
    (private.folder / "auditctl.no-login").touch()
    lines, _ = close(capfd)
    assert not any("command log takes" in line for line in lines)


def test_the_journal_is_asked_from_the_moment_before_the_log_was_moved(monkeypatch, capfd, request):
    """auditd says once that it has no room, and may say it before the drive's mark is made."""
    monkeypatch.setattr(cleanroomsteps, "now", lambda: 1_798_615_000.7)
    held = request.getfixturevalue("private")          # opened only now
    assert held.read("run/miao/log-since").split()[0] == "1798615000"
    close(capfd)
    asked = (held.folder / "journal.asked").read_text(encoding="utf-8")
    assert "--since @1798615000 " in asked


def test_a_session_whose_beginning_is_not_noted_is_not_known(private, capfd):  # noqa: F811
    (private.root / "run/miao/log-since").unlink()
    lines, err = close(capfd, left=1)
    assert err == "" and any(line.startswith("note: whether the command log is whole is not known (when the log was moved onto the drive is not noted") for line in lines)


def test_a_journal_that_cannot_even_be_killed_holds_nothing_up(monkeypatch):
    """It may wait for a disk that hangs: then its end is not waited for, as the drive is still unlocked."""
    killed = []

    class Hangs:
        def __init__(self, *_args, **_more):
            pass

        def communicate(self, timeout):
            assert timeout == cleanroomlog.WITHIN and not killed
            raise subprocess.TimeoutExpired("journalctl", timeout)

        def kill(self):
            killed.append(1)
    monkeypatch.setattr(cleanroomlog.subprocess, "Popen", Hangs)
    with pytest.raises(cleanroomlog.Failed, match="journalctl: no answer in 30 seconds"):
        cleanroomlog._ask("journalctl")
    assert killed == [1]


def test_a_second_closing_keeps_the_word_of_the_first(private, capfd):  # noqa: F811
    """The log is off the drive by then, and says nothing of what was wrong with it."""
    (private.folder / "auditd.again").touch()
    (private.folder / "fails-once").write_text("cryptsetup close c07\n", encoding="utf-8")
    lines, _ = close(capfd, left=4)
    assert AWAY in lines
    lines, err = close(capfd, left=1)
    assert err == "" and lines.count(AWAY) == 1 and lines[-1] == CLOSED[-1]


def test_a_second_closing_after_a_whole_log_says_nothing_of_it(private, capfd):  # noqa: F811
    (private.folder / "fails-once").write_text("cryptsetup close c07\n", encoding="utf-8")
    close(capfd, left=4)
    lines, _ = close(capfd)
    assert not any("command log has" in line or "command log is whole" in line for line in lines)


def test_a_copy_that_ran_out_of_room_says_what_that_did_to_the_log(pair, capfd):  # noqa: F811
    pair.write(f"{COPY}/.cleanroom-backup-log/audit/audit.log", drops(pair, 1798615570))
    (pair.folder / "rsync-err-copy").write_text("rsync: [receiver] write failed on \"/x\": No space left on device (28)\nrsync error: error in file IO (code 11)\n", encoding="utf-8")
    lines, err = backed_up(capfd, left=4)
    said, = (at for at, line in enumerate(lines) if line.startswith("NOT OK: the command log stopped before the end"))
    assert said < lines.index("the command log is in memory now, until the next start") and "the copy stopped half way" in err


def test_a_copy_that_failed_otherwise_asks_nothing_of_a_drive_that_may_hang(pair, capfd):  # noqa: F811
    drops(pair)
    (pair.folder / "rsync-err-copy").write_text("rsync error: received SIGTERM (code 20)\n", encoding="utf-8")
    lines, _ = backed_up(capfd, left=4)
    assert not any("the command log stopped" in line for line in lines)


# A word that is missing is no good word (gardener's improvement 1 of 31 December 2026, 14:50Z)

NOT_LOOKED_AT = "note: whether the command log is whole was not looked at before it was moved off the drive"


def test_a_copy_that_failed_otherwise_and_left_a_drive_unlocked_has_its_closing_say_that_nobody_looked(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-err-copy").write_text("rsync error: received SIGTERM (code 20)\n", encoding="utf-8")
    (pair.folder / "fails").write_text("cryptsetup close c08\n", encoding="utf-8")
    _, err = backed_up(capfd, left=4)
    assert "c08 is NOT locked" in err
    (pair.folder / "fails").unlink()
    lines, err = close(capfd, left=1)
    assert err == "" and lines.count(NOT_LOOKED_AT) == 1


def test_the_word_stands_from_the_opening_until_the_look(private, capfd):  # noqa: F811
    word = private.root / "run/miao/log-word"
    assert word.read_text(encoding="utf-8") == NOT_LOOKED_AT
    close(capfd)
    assert word.read_text(encoding="utf-8") == ""


def test_an_opening_that_is_put_back_leaves_no_word(ready, capfd):  # noqa: F811
    (ready.folder / "fails-once").write_text("systemctl restart systemd-journald\n", encoding="utf-8")
    assert cleanroom("open", "c07") == 3
    assert not (ready.root / "run/miao/log-word").exists()


# What the kernel itself dropped (gardener's improvement 4 of its reading of fc5e797)

def lost(box, count):  # noqa: F811
    (box.folder / "auditctl.status").write_text(f"enabled 1\nfailure 1\npid 597\nlost {count}\nbacklog 0\n", encoding="utf-8")


def test_lines_that_the_kernel_dropped_in_the_session_are_a_gap(private, capfd):  # noqa: F811
    lost(private, 12)
    lines, err = close(capfd, left=1)
    assert err == "" and "NOT OK: the command log has a gap: the kernel dropped 12 of its lines, as more came at once than auditd took down" in lines


def test_what_was_dropped_before_the_drive_was_opened_is_no_gap(ready, capfd, request):  # noqa: F811
    lost(ready, 12)
    held = request.getfixturevalue("private")          # opened only now
    assert held.read("run/miao/log-since").split()[2] == "12"
    close(capfd)


def test_a_count_that_is_not_told_is_not_known(private, capfd):  # noqa: F811
    (private.folder / "auditctl.status").write_text("enabled 1\n", encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "note: whether the command log is whole is not known (auditctl -s does not say how many lines the kernel dropped)" in lines


def test_systemd_is_given_a_time_to_say_when_auditd_started(monkeypatch):
    """It is asked while the drive is unlocked."""
    def hangs(argv, **more):
        raise subprocess.TimeoutExpired(argv, more["timeout"])
    monkeypatch.setattr(cleanroomsteps.subprocess, "run", hangs)
    with pytest.raises(cleanroomsteps.Failed, match="systemctl: no answer in 30 seconds"):
        cleanroomsteps.audit_started()


# Each end that has not looked says so (gardener's second reading of 64d48bc, 31 December 2026, I2), and a journal that says nothing is no good word (I3)

waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


@waits
def test_a_copy_that_failed_says_itself_that_nobody_looked_and_so_does_each_close_until_the_restart(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-err-copy").write_text("rsync error: received SIGTERM (code 20)\n", encoding="utf-8")
    lines, _ = backed_up(capfd, left=4)
    assert lines.count(NOT_LOOKED_AT) == 1
    for _ in range(2):
        assert close(capfd, left=1) == ([NOT_LOOKED_AT, "no private drive is open", "Restart the machine before any other work: sudo reboot"], "")


@waits
def test_a_drive_that_was_pulled_out_says_that_nobody_looked(private, capfd):  # noqa: F811
    private.drives()
    lines, _ = close(capfd, left=1)
    assert lines.count(NOT_LOOKED_AT) == 1 and lines[-1].startswith("c07 is let go")


@waits
def test_an_opening_that_ends_as_a_closing_does_says_that_nobody_looked(ready, capfd, monkeypatch):  # noqa: F811
    stop_after(monkeypatch, f"systemctl start {PAGE}")
    assert cleanroom("open", "c07") == 4
    assert capfd.readouterr().out.count(f"cleanroom: {NOT_LOOKED_AT}\n") == 1


def test_a_backup_that_looked_and_then_could_not_lock_says_its_word_once(pair, capfd):  # noqa: F811
    (pair.folder / "fails").write_text("cryptsetup close c08\n", encoding="utf-8")
    lines, _ = backed_up(capfd, left=4)
    assert not any("command log is whole" in line for line in lines)


@waits
def test_a_journal_without_auditds_own_start_is_not_known(private, capfd):  # noqa: F811
    """Cleared, or full in memory after days: auditd writes that line each time it starts, and it is started anew as the log is moved."""
    (private.folder / "journal").write_text("", encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "note: whether the command log is whole is not known (the journal does not hold what auditd said since the log was moved onto the drive)" in lines
