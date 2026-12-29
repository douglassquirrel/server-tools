"""Tier 2: server-setup log-folders status: a read-only look at whether the command log and the journal are kept on /data/work as log-folders leaves them
(Settled 165 and 166). The machine is the invented one of the log-folders tests, made by running log-folders itself; systemctl is replaced by a recorder."""

import os
import shutil

import pytest
from conftest import STUBS
from test_server_log_folders import AUDIT_AFTER, PLAIN, Machine, run

from servertools import serverlogfolders, serverlogstatus

PREFIX = "server-setup: here: log-folders status: "
AUDIT_PLACE = "/data/work/log/audit/audit.log"
DROPINS = ("/etc/systemd/system/auditd.service.d/server-tools-work.conf, /etc/systemd/journald.conf.d/server-tools-keep.conf, "
           "/etc/systemd/system/systemd-journal-flush.service.d/server-tools-work.conf")
OK_LINES = [
    f"ok: the audit log's place: {AUDIT_PLACE} (expected {AUDIT_PLACE})",
    "ok: auditd on a full or failing disk: ignore (expected ignore)",
    "ok: the audit log's ceiling: 10 files of 200 MB, ROTATE (expected 10 files of 200 MB, ROTATE)",
    "ok: the journal's place: a link to /data/work/log/journal (expected a link to /data/work/log/journal)",
    "ok: the drop-ins: all three as written (expected all three as written)",
    "ok: auditd and journald: both running (expected both running)",
    "ok: /data/work: /dev/nvme1n1p1 (expected a disk of its own)",
    "ok: the folders of the logs: root's alone (expected root's alone)",
]


class Box(Machine):
    """The machine of the log-folders tests, with systemctl is-active answered from a set of services that are not running."""

    def __init__(self, folder, monkeypatch):
        super().__init__(folder, monkeypatch)
        self.not_running = set()
        self.asked = []
        monkeypatch.setattr(serverlogstatus, "ROOT", self.root)
        monkeypatch.setattr(serverlogstatus, "run_command", self.is_active)
        monkeypatch.setenv("CLEANROOM_TEST_DIR", str(folder))
        monkeypatch.setenv("PATH", f"{STUBS / 'cleanroom'}:{os.environ['PATH']}")          # its auditctl

    def is_active(self, argv):
        self.asked.append(list(argv))
        return 3 if argv[-1] in self.not_running else 0

    def files(self):
        return {str(path): path.read_bytes() for path in self.root.rglob("*") if path.is_file() and not path.is_symlink()}


@pytest.fixture
def box(tmp_path, monkeypatch):
    return Box(tmp_path, monkeypatch)


def said(*lines):
    return "".join(f"{PREFIX}{line}\n" for line in lines)


def status():
    return serverlogstatus.status()


def test_a_machine_log_folders_has_done_passes(box, capfd):
    run()
    capfd.readouterr()
    assert status() == 0
    assert capfd.readouterr() == (said(*OK_LINES, "to note: kept there: audit log 2 files, 32 bytes; journal 1 file, 14 bytes",
                                       "log-folders status passed: 8 ok, 1 to note"), "")


def test_a_machine_log_folders_has_not_been_run_on_does_not(box, capfd):
    assert status() == 251
    assert capfd.readouterr() == (said(
        f"NOT OK: the audit log's place: /var/log/audit/audit.log (expected {AUDIT_PLACE})",
        "NOT OK: auditd on a full or failing disk: disk_full_action SUSPEND, disk_error_action SUSPEND, space_left_action SYSLOG, "
        "admin_space_left_action SUSPEND (expected ignore)",
        OK_LINES[2],
        "NOT OK: the journal's place: a folder on the system disk (expected a link to /data/work/log/journal)",
        f"NOT OK: the drop-ins: missing or changed: {DROPINS} (expected all three as written)",
        OK_LINES[5], OK_LINES[6], "to note: the folders of the logs: not there yet: /data/work/log, /data/work/log/audit, /data/work/log/journal", "to note: kept there: nothing yet",
        "log-folders status NOT passed: 4 not ok, 3 ok, 2 to note"), "")


def test_a_folder_of_the_logs_that_is_gone_is_said(box, capfd):
    run()
    shutil.rmtree(box.path("data/work/log/audit"))
    capfd.readouterr()
    status()
    assert f"{PREFIX}to note: the folders of the logs: not there yet: /data/work/log/audit\n" in capfd.readouterr().out


@pytest.mark.parametrize("folder", ["data/work","data/work/log", "data/work/log/audit", "data/work/log/journal"])
def test_a_folder_of_the_logs_that_another_account_could_change_is_said(box, capfd, folder):
    run()
    box.path(folder).chmod(0o775)
    capfd.readouterr()
    assert status() == 251
    [line] = [line for line in capfd.readouterr().out.splitlines() if "NOT OK" in line]
    assert line.startswith(f"{PREFIX}NOT OK: the folders of the logs: /{folder} can be changed by another account than root (") and line.endswith(f"sudo chmod go-w /{folder} (expected root's alone)")


@pytest.mark.parametrize("down,words", [({"auditd"}, "auditd is not running"), ({"systemd-journald"}, "systemd-journald is not running"),
                                        ({"auditd", "systemd-journald"}, "auditd and systemd-journald are not running")])
def test_a_service_that_is_not_running_is_not_ok(box, capfd, down, words):
    run()
    capfd.readouterr()
    box.not_running = down
    assert status() == 251
    assert f"{PREFIX}NOT OK: auditd and journald: {words} (expected both running)\n" in capfd.readouterr().out
    assert box.asked == [["systemctl", "is-active", "--quiet", "auditd"], ["systemctl", "is-active", "--quiet", "systemd-journald"]]


RULE = "our rule, by which programs are written down"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_that_our_rule_is_loaded_is_a_line_of_its_own(box, capfd):
    run()
    capfd.readouterr()
    assert status() == 0
    assert f"{PREFIX}ok: {RULE}: loaded (expected loaded)\n" in capfd.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("code,said,words", [
    (0, "No rules", "our rule (key server-tools-exec) is not loaded, so no program is written down: sudo augenrules --load loads it, and systemctl status audit-rules says why it was not; where it was never set up, that is done from the Mac before the network is closed, by server-setup's log on"),
    (4, "You must be root to run this program.", "whether our rule is loaded cannot be told (auditctl -l ended with exit 4: You must be root to run this program.)")])
def test_auditd_that_runs_without_our_rule_is_not_ok(box, tmp_path, capfd, code, said, words):
    """The rules are loaded by a unit of their own, which may fail by itself (gardener's Request 117, point 3)."""
    run()
    capfd.readouterr()
    (tmp_path / ("auditctl.code" if code else "auditctl")).write_text(f"{code}\n{said}\n" if code else f"{said}\n", encoding="utf-8")
    assert status() == 251
    out = capfd.readouterr().out
    assert f"{PREFIX}NOT OK: {RULE}: {words} (expected loaded)\n" in out and "ok: auditd and journald: both running" in out


def test_work_on_the_system_disk_is_not_ok(box, capfd):
    run()
    capfd.readouterr()
    box.mounts(PLAIN)
    assert status() == 251
    assert f"{PREFIX}NOT OK: /data/work: the system disk (expected a disk of its own)\n" in capfd.readouterr().out


def test_a_changed_dropin_is_named(box, capfd):
    run()
    capfd.readouterr()
    box.path(serverlogfolders.AUDIT_DROPIN).write_text("[Unit]\n", encoding="utf-8")
    assert status() == 251
    assert (f"{PREFIX}NOT OK: the drop-ins: missing or changed: {serverlogfolders.AUDIT_DROPIN} (expected all three as written)\n"
            in capfd.readouterr().out)


def test_a_ceiling_that_is_not_ours_is_not_ok(box, capfd):
    run()
    capfd.readouterr()
    box.path("etc/audit/auditd.conf").write_text(AUDIT_AFTER.replace("num_logs = 10", "num_logs = 5"), encoding="utf-8")
    assert status() == 251
    assert f"{PREFIX}NOT OK: the audit log's ceiling: 5 files of 200 MB, ROTATE (expected 10 files of 200 MB, ROTATE)\n" in capfd.readouterr().out


def test_a_journal_link_to_somewhere_else_is_not_ok(box, capfd):
    run()
    capfd.readouterr()
    link = box.path("var/log/journal")
    link.unlink()
    os.symlink("/elsewhere", link)
    assert status() == 251
    assert (f"{PREFIX}NOT OK: the journal's place: a link to /elsewhere (expected a link to /data/work/log/journal)\n"
            in capfd.readouterr().out)


def test_auditd_settings_that_cannot_be_read_are_said(box, capfd):
    run()
    capfd.readouterr()
    box.path("etc/audit/auditd.conf").unlink()
    assert status() == 251
    out = capfd.readouterr().out
    for looked, expected in (("the audit log's place", AUDIT_PLACE), ("auditd on a full or failing disk", "ignore"),
                             ("the audit log's ceiling", "10 files of 200 MB, ROTATE")):
        assert f"{PREFIX}NOT OK: {looked}: auditd's settings cannot be read (expected {expected})\n" in out


def test_without_root_it_says_so_and_looks_at_nothing(box, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert status() == 251
    assert capfd.readouterr() == ("", f"{PREFIX}{serverlogstatus.NEEDS_ROOT}\n")
    assert box.asked == []


def test_it_changes_nothing(box, capfd):
    run()
    before, box.asked = box.files(), []
    assert status() == 0
    assert box.files() == before
    assert all(call[:3] == ["systemctl", "is-active", "--quiet"] for call in box.asked)
    assert [path.name for path in box.path("/data/work/log/audit").iterdir()] == sorted(["audit.log", "audit.log.1"])
