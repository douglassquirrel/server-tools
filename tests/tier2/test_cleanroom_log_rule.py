"""Tier 2: `cleanroom open` asks again whether programs are written down, once it has restarted auditd with its log on the drive (gardener, 29 December 2026, 07:54Z, B; PLAN.md, Settled 367). It asked before that restart alone, where the rule could not have been lost
yet. And a kernel whose audit is switched off lists the rule and writes nothing."""
import time

import pytest
from test_cleanroom_checks import box, refused_for  # noqa: F401
from test_cleanroom_open import calls, cleanroom, not_opened, ready  # noqa: F401

from servertools import cleanroomsteps, serverlog

LOST = f"our rule (key server-tools-exec) is not loaded, so no program is written down: sudo augenrules --load loads it, and systemctl status audit-rules says why it was not; {serverlog.NEVER_SET_UP}"
SWITCHED_OFF = "the kernel's audit is switched off, so no program is written down, though our rule is loaded: sudo auditctl -e 1 switches it on"


def test_a_rule_that_is_lost_when_auditd_is_restarted_keeps_the_drive_shut(ready, capfd):  # noqa: F811
    (ready.folder / "auditctl.after").write_text("No rules\n", encoding="utf-8")
    not_opened(ready, capfd, f"the command log is not kept on the drive: auditd runs, but {LOST}")
    assert calls(ready).count("systemctl restart auditd") >= 2          # and it is where it was again


@pytest.fixture(autouse=True)
def no_time_passes(monkeypatch):
    monkeypatch.setattr(cleanroomsteps, "sleep", lambda _seconds: None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_rule_that_comes_some_moments_after_auditd_is_waited_for(ready, capfd):  # noqa: F811
    """On Ubuntu 26.04 a unit of its own loads the rules, after auditd: `systemctl restart auditd` does not wait for it."""
    (ready.folder / "auditctl.late").write_text("no\n" * 4, encoding="utf-8")
    assert cleanroom("open", "c07") == 0
    (ready.folder / "auditctl.late").write_text("no\n" * 4, encoding="utf-8")
    capfd.readouterr()
    cleanroom("close")
    assert "the command log is in memory now, until the next start" in capfd.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_log_that_cannot_be_moved_does_not_keep_the_drive_unlocked(ready, capfd):  # noqa: F811
    """`close` ended with "NOT locked", each time, where nobody could help; an auditd that does not run holds nothing."""
    assert cleanroom("open", "c07") == 0
    (ready.folder / "fails").write_text("systemctl restart auditd\n", encoding="utf-8")
    capfd.readouterr()
    left = cleanroom("close")
    said = capfd.readouterr()
    assert "note: the command log cannot be moved off the drive (systemctl: for the test): auditd is stopped, so no program is written down until the restart" in said.out
    assert left in (0, 1) and "c07 is closed and locked" in said.out and "NOT locked" not in said.err
    did = calls(ready)
    assert did.index("systemctl stop auditd") < did.index("umount /mnt/client/c07") < did.index("cryptsetup close c07")


def test_a_drive_whose_log_is_kept_is_opened(ready):  # noqa: F811
    """(A control.)"""
    assert cleanroom("open", "c07") == 0


@pytest.mark.parametrize("said, wrong", [("enabled 0\nfailure 1\n", SWITCHED_OFF), ("failure 1\n", "whether the kernel's audit is switched on cannot be told (auditctl -s does not say)")])
def test_a_kernel_whose_audit_is_switched_off_writes_nothing_down(box, capfd, said, wrong):  # noqa: F811
    (box.folder / "auditctl.status").write_text(said, encoding="utf-8")
    refused_for(capfd, f"the command log: auditd runs, but {wrong} (expected kept)")


def test_one_that_can_no_longer_be_changed_is_right(box):  # noqa: F811
    (box.folder / "auditctl.status").write_text("enabled 2\n", encoding="utf-8")
    assert serverlog.why_no_rule() == ""


def test_an_auditctl_that_does_not_answer_is_not_waited_for(box, monkeypatch):  # noqa: F811
    (box.folder / "auditctl.hangs").write_text("", encoding="utf-8")
    monkeypatch.setattr(serverlog, "AUDITCTL_WITHIN", 0.3, raising=False)
    began = time.monotonic()
    assert serverlog.why_no_rule() == "whether our rule is loaded cannot be told (auditctl -l did not answer within 0.3 seconds)"
    assert time.monotonic() - began < 2.5


def test_close_locks_the_drive_all_the_same_and_says_that_no_program_is_written_down(ready, capfd):  # noqa: F811
    assert cleanroom("open", "c07") == 0
    (ready.folder / "auditctl").write_text("No rules\n", encoding="utf-8")
    capfd.readouterr()
    cleanroom("close")
    said = capfd.readouterr().out
    assert f"note: the command log is in memory now, but auditd runs, and {LOST}" in said and "c07 is closed and locked" in said
