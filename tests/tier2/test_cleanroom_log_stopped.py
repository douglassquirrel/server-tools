"""Tier 2: a command log that stopped in a session is said at its end (gardener, 30 December 2026, 07:38Z; PLAN.md, 375). On a full drive auditd drops what it cannot write, runs on and counts nothing as lost (seen with 4.1.2 on
Ubuntu 26.04): so a line of our own is sent and looked for, and the journal is asked for what auditd said meanwhile."""
import os
from types import SimpleNamespace

import pytest
from test_cleanroom_backup import COPY, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_close import CLOSED, close, private  # noqa: F401
from test_cleanroom_open import HELD, ready  # noqa: F401

from servertools import cleanroomlog

FULL = "Audit daemon has no space left on logging partition\n"
waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture(autouse=True)
def no_time_passes(monkeypatch):
    monkeypatch.setattr(cleanroomlog, "sleep", lambda _seconds: None)


def drops(box, *lines):  # noqa: F811
    """auditd writes nothing more; what it wrote before."""
    (box.folder / "auditctl.drops").touch()
    return "".join(f"type=SYSCALL msg=audit({at}.250:7): arch=c000003e syscall=59\n" for at in lines)


@waits
def test_close_says_that_the_log_stopped_and_when_and_closes_all_the_same(private, capfd):  # noqa: F811
    private.write(f"{HELD[1:]}/log/audit/audit.log", drops(private, 1798615560, 1798615570))
    lines, err = close(capfd, left=1)
    said = "NOT OK: the command log stopped before the end: its last line is of 2026-12-30 07:26:10Z, so what was run after that is not in it"
    assert said in lines and lines.index(said) < lines.index("the command log is in memory now, until the next start")
    assert err == "" and lines[-1] == CLOSED[-1]


@waits
def test_a_log_with_no_line_at_all_is_said_too(private, capfd):  # noqa: F811
    drops(private)
    lines, _ = close(capfd, left=1)
    assert "NOT OK: the command log stopped before the end: it holds no line, so nothing that was run is in it" in lines


@waits
def test_a_full_drive_is_named_as_the_cause(private, capfd, monkeypatch):  # noqa: F811
    private.write(f"{HELD[1:]}/log/audit/audit.log", drops(private, 1798615570))
    monkeypatch.setattr("os.statvfs", lambda path: SimpleNamespace(f_bavail=0, f_bfree=0, f_blocks=100, f_frsize=1024))
    lines, _ = close(capfd, left=1)
    assert any(line.endswith("is not in it: its disk is full") for line in lines)


@waits
def test_a_gap_in_the_midst_is_told_by_the_journal(private, capfd):  # noqa: F811
    (private.folder / "journal").write_text(FULL, encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "NOT OK: the command log has a gap: its disk was full for a time (journalctl -t auditd says when), and what was run then is not in it" in lines


@waits
def test_a_journal_that_does_not_answer_is_not_known(private, capfd):  # noqa: F811
    (private.folder / "journal.code").write_text("1\n", encoding="utf-8")
    lines, _ = close(capfd, left=1)
    assert "note: whether the command log is whole is not known (journalctl: journalctl: for the test)" in lines


@waits
def test_a_fault_of_our_own_in_the_look_keeps_no_drive_open(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomlog, "_gap", lambda: {}["no such thing"])
    lines, err = close(capfd, left=1)
    assert err == "" and lines[-1] == CLOSED[-1] and any(line.startswith("note: whether the command log is whole is not known") for line in lines)


def test_a_log_that_goes_on_is_passed_over(private, capfd):  # noqa: F811
    lines, _ = close(capfd)
    assert not any("the command log stopped" in line or "gap" in line for line in lines)


@waits
def test_backup_says_it_too(pair, capfd):  # noqa: F811
    pair.write(f"{COPY}/.cleanroom-backup-log/audit/audit.log", drops(pair, 1798615570))
    lines, err = backed_up(capfd, left=1)
    assert err == "" and any(line.startswith("NOT OK: the command log stopped before the end: its last line is of 2026-12-30 07:26:10Z") for line in lines)
    assert lines[-1].startswith("c07 and c08 are closed and locked")


@waits
def test_the_line_that_is_looked_for_is_of_its_own_each_time_and_is_no_word_of_the_drives(private, capfd):  # noqa: F811
    """A line of an earlier closing is no proof."""
    close(capfd)
    private.write("run/miao/audit/audit.log", "")
    log = private.read(f"{HELD[1:]}/log/audit/audit.log")
    assert log.count("server-tools-proof-") == 1 and "c07" not in log and os.path.basename(HELD) not in log
