"""Tier 2: server-setup log-folders (qiang's mail of 19 December 2026, 12:33Z; Squirrel: the command log is kept; Settled 165): the audit log and the
journal (tlog's recordings) kept on /data/work, so that they last through a restart under the read-only root, and a log that cannot be written never
stops the machine or a job. The machine is an invented /proc, /etc, /var/log and /data under a folder; systemctl is replaced by a recorder."""
import os

import pytest

from servertools import serverlogfolders

PLAIN = "/dev/vda1 / ext4 rw,relatime 0 0\n"
WORK_DISK = "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n"
NOTHING = "; nothing was changed"
NOT_A_DISK = ("/data/work is not a disk of its own: what is written there is in the memory layer, and gone at the next start; mount its disk first "
              "(to go on all the same: --work-on-the-system-disk)")
AUDIT_BEFORE = ("log_file = /var/log/audit/audit.log\nmax_log_file = 200\nnum_logs = 10\nmax_log_file_action = ROTATE\n"
                "disk_full_action = SUSPEND\ndisk_error_action = SUSPEND\nspace_left_action = SYSLOG\nadmin_space_left_action = SUSPEND\n")
AUDIT_AFTER = ("log_file = /data/work/log/audit/audit.log\nmax_log_file = 200\nnum_logs = 10\nmax_log_file_action = ROTATE\n"
               "disk_full_action = ignore\ndisk_error_action = ignore\nspace_left_action = ignore\nadmin_space_left_action = ignore\n")
AUDIT_DROPIN = ("# server-tools log-folders: the audit log is on /data/work: wait for the disk, try again until it is there, never fail the box without it.\n"
                "[Unit]\nAfter=data-work.mount\nWants=data-work.mount\nStartLimitIntervalSec=0\n"
                "[Service]\nRestart=always\nRestartSec=2\nRestartPreventExitStatus=\n")
JOURNAL_CONF = ("# server-tools log-folders: keep the journal, with tlog's recordings, on /data/work.\n"
                "[Journal]\nStorage=persistent\nSystemMaxUse=1G\nSystemMaxFileSize=128M\n")
CALLS = [["systemctl", "stop", "auditd"], ["systemctl", "daemon-reload"], ["systemctl", "start", "auditd"],
         ["journalctl", "--relinquish-var"], ["systemctl", "restart", "systemd-journald"], ["journalctl", "--flush"], ["systemctl", "is-active", "--quiet", "auditd"]]


class Machine:
    def __init__(self, folder, monkeypatch):
        self.root = folder / "root"
        self.calls = []
        self.fail = {}
        for name in ("proc", "data/work", "etc/audit/rules.d", "var/log/audit", "var/log/journal/abc123"):
            self.path(name).mkdir(parents=True)
        self.mounts(PLAIN + WORK_DISK)
        self.path("etc/audit/auditd.conf").write_text(AUDIT_BEFORE, encoding="utf-8")
        self.path("etc/audit/rules.d/60-server-tools.rules").write_text("-a always,exit\n", encoding="utf-8")
        self.path("var/log/audit/audit.log").write_text("type=EXECVE one\n", encoding="utf-8")
        self.path("var/log/audit/audit.log.1").write_text("type=EXECVE old\n", encoding="utf-8")
        self.path("var/log/journal/abc123/system.journal").write_text("journal bytes\n", encoding="utf-8")
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(serverlogfolders, "ROOT", self.root)
        monkeypatch.setattr(serverlogfolders, "run_command", self.run_command)

    def run_command(self, argv):
        self.calls.append(list(argv))
        return self.fail.get(tuple(argv), 0)

    def mounts(self, text):
        self.path("proc/mounts").write_text(text, encoding="utf-8")

    def path(self, name):
        return self.root / name.lstrip("/")

    def text(self, name):
        return self.path(name).read_text(encoding="utf-8")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def run(dry_run=False, work_on_system=False):
    return serverlogfolders.log_folders(dry_run, work_on_system)


def last(capfd):
    return capfd.readouterr().out.splitlines()[-1]


def test_the_logs_are_moved_to_work_and_auditd_and_the_journal_are_pointed_there(machine, capfd):
    assert run() == 0
    assert last(capfd) == "server-setup: here: log-folders: done: the log is kept on /data/work"
    assert (machine.text("/data/work/log/audit/audit.log"), machine.text("/data/work/log/audit/audit.log.1")) == (
        "type=EXECVE one\n", "type=EXECVE old\n")
    assert sorted(path.name for path in machine.path("/var/log/audit").iterdir()) == []
    assert machine.text("/data/work/log/journal/abc123/system.journal") == "journal bytes\n"
    assert os.readlink(machine.path("/var/log/journal")) == "/data/work/log/journal"
    assert oct(machine.path("/data/work/log/audit").stat().st_mode & 0o7777) == "0o750"
    assert oct(machine.path("/data/work/log/journal").stat().st_mode & 0o7777) == "0o2755"


def test_auditd_is_set_never_to_stop_the_machine_and_to_wait_for_the_disk(machine):
    run()
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER
    assert machine.text(serverlogfolders.AUDIT_DROPIN) == AUDIT_DROPIN
    assert machine.text(serverlogfolders.JOURNAL_CONF) == JOURNAL_CONF


def test_auditd_settings_missing_from_the_file_are_added_at_its_end(machine):
    machine.path("etc/audit/auditd.conf").write_text("log_file = /var/log/audit/audit.log\nnum_logs = 10\n", encoding="utf-8")
    run()
    assert machine.text("/etc/audit/auditd.conf") == (
        "log_file = /data/work/log/audit/audit.log\nnum_logs = 10\ndisk_full_action = ignore\ndisk_error_action = ignore\n"
        "space_left_action = ignore\nadmin_space_left_action = ignore\n")


def test_the_services_are_stopped_and_started_in_order(machine):
    run()
    assert machine.calls == CALLS


def test_run_again_it_changes_nothing_and_calls_nothing(machine, capfd):
    run()
    capfd.readouterr()
    machine.calls.clear()
    assert run() == 0
    assert capfd.readouterr().out == "server-setup: here: log-folders: nothing to do: the log is kept on /data/work already\n"
    assert machine.calls == []
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER


def test_dry_run_says_what_it_would_do_and_changes_nothing(machine, capfd):
    assert run(dry_run=True) == 0
    out = capfd.readouterr().out
    assert out.splitlines()[-1] == "server-setup: here: log-folders: --dry-run: nothing was changed"
    assert "would" in out
    assert machine.calls == []
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_BEFORE
    assert not machine.path("/data/work/log").exists()
    assert machine.path("/var/log/journal").is_dir() and not machine.path("/var/log/journal").is_symlink()


def test_a_user_who_is_not_root_is_refused(machine, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert run() == 249
    assert capfd.readouterr().err == f"server-setup: here: log-folders: not root: log-folders changes the system: run it with sudo{NOTHING}\n"
    assert machine.calls == []


def test_work_that_is_not_a_disk_of_its_own_is_refused(machine, capfd):
    machine.mounts(PLAIN)
    assert run() == 249
    assert capfd.readouterr().err == f"server-setup: here: log-folders: {NOT_A_DISK}{NOTHING}\n"
    assert machine.calls == []


def test_work_on_the_system_disk_is_allowed_when_asked_for(machine):
    machine.mounts(PLAIN)
    assert run(work_on_system=True) == 0


@pytest.mark.parametrize("gone", ["etc/audit/auditd.conf", "etc/audit/rules.d/60-server-tools.rules"])
def test_auditd_not_set_up_by_log_on_is_refused(machine, capfd, gone):
    machine.path(gone).unlink()
    assert run() == 249
    assert capfd.readouterr().err == (
        f"server-setup: here: log-folders: auditd is not set up here: run server-setup log on first{NOTHING}\n")
    assert machine.calls == []


def test_a_journal_link_to_another_place_is_refused(machine, capfd):
    machine.path("var/log/journal/abc123/system.journal").unlink()
    machine.path("var/log/journal/abc123").rmdir()
    machine.path("var/log/journal").rmdir()
    os.symlink("/somewhere/else", machine.path("var/log/journal"))
    assert run() == 249
    assert capfd.readouterr().err == (
        f"server-setup: here: log-folders: /var/log/journal is a link to /somewhere/else, not to /data/work/log/journal: take it away first{NOTHING}\n")


LOGS = ["data/work", "data/work/log", "data/work/log/audit", "data/work/log/journal"]


@pytest.mark.parametrize("done_before", [False, True])
@pytest.mark.parametrize("folder", LOGS)
def test_a_folder_of_the_logs_that_another_account_could_change_is_refused(machine, capfd, folder, done_before):
    """Finding 7 of the table of what runs as root (25 December 2026): whoever could change one of them could read, forge or hide the logs, and lead root's chmod elsewhere by a link. Said also where there is nothing else to do."""
    if done_before:
        assert run() == 0
    machine.path(folder).mkdir(parents=True, exist_ok=True)
    machine.path(folder).chmod(0o775)
    machine.calls.clear()
    before, conf = sorted(machine.root.rglob("*")), machine.text("etc/audit/auditd.conf")
    capfd.readouterr()
    assert run() == 249
    said = capfd.readouterr().err
    assert said.startswith(f"server-setup: here: log-folders: /{folder} can be changed by another account than root (")
    assert said.endswith(f" drwxrwxr-x), who could read, forge or take away the logs there, or lead root elsewhere. Look at what lies in it, then: sudo chown root:root /{folder}; sudo chmod go-w /{folder}; nothing was changed\n")
    assert sorted(machine.root.rglob("*")) == before and machine.calls == [] and machine.text("etc/audit/auditd.conf") == conf


@pytest.mark.parametrize("done_before", [False, True])
def test_nor_where_another_account_could_change_the_folder_above_the_work_folder(machine, capfd, done_before):
    """Whoever could change /data could put another folder in the place of /data/work (gardener's I2 of its reading of da5126d, 26 December 2026)."""
    test_a_folder_of_the_logs_that_another_account_could_change_is_refused(machine, capfd, "data", done_before)


def test_a_link_of_roots_above_the_work_folder_is_followed(machine):
    """Another disk may be mounted elsewhere, and /data lead to it."""
    machine.path("data").rename(machine.path("disk"))
    machine.path("data").symlink_to("disk")
    assert run() == 0


@pytest.mark.parametrize("folder", LOGS[1:])
def test_a_link_in_the_place_of_a_folder_of_the_logs_is_refused(machine, capfd, folder):
    other = machine.path("etc/of the machine")
    other.mkdir(mode=0o700)
    machine.path(folder).parent.mkdir(parents=True, exist_ok=True)
    machine.path(folder).symlink_to(other)
    assert run() == 249
    assert capfd.readouterr().err == f"server-setup: here: log-folders: /{folder} is a link or a file, and no folder: the logs are kept through none: look at it, and take it out of the way; nothing was changed\n"
    assert list(other.iterdir()) == [] and other.stat().st_mode & 0o7777 == 0o700 and machine.calls == []


def test_a_file_that_is_there_already_is_never_written_over(machine, capfd):
    machine.path("data/work/log/audit").mkdir(parents=True)
    machine.path("data/work/log/audit/audit.log").write_text("what was there\n", encoding="utf-8")
    assert run() == 249
    assert capfd.readouterr().err == (
        f"server-setup: here: log-folders: /data/work/log/audit/audit.log is there already: nothing is written over a file{NOTHING}\n")
    assert machine.text("/data/work/log/audit/audit.log") == "what was there\n"
    assert machine.text("/var/log/audit/audit.log") == "type=EXECVE one\n"
    assert machine.calls == []


def test_a_service_that_will_not_start_is_said_and_what_was_done_is_kept(machine, capfd):
    machine.fail[("systemctl", "start", "auditd")] = 1
    assert run() == 250
    assert capfd.readouterr().err == (
        "server-setup: here: log-folders: systemctl start auditd failed (exit 1): what was done before it is kept; run it again; auditd runs\n")
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER


def test_a_service_that_will_not_stop_changes_nothing_after_it(machine, capfd):
    machine.fail[("systemctl", "stop", "auditd")] = 5
    assert run() == 250
    assert capfd.readouterr().err == (
        "server-setup: here: log-folders: systemctl stop auditd failed (exit 5): what was done before it is kept; run it again; auditd runs\n")
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_BEFORE
    assert machine.text("/var/log/audit/audit.log") == "type=EXECVE one\n"


def test_a_state_half_done_is_run_again_and_set_right(machine, capfd):
    run()
    machine.calls.clear()
    machine.path("etc/audit/auditd.conf").write_text(AUDIT_AFTER.replace("disk_full_action = ignore", "disk_full_action = SUSPEND"), encoding="utf-8")
    machine.path("etc/systemd/journald.conf.d/server-tools-keep.conf").write_text("[Journal]\nStorage=volatile\n", encoding="utf-8")
    capfd.readouterr()
    assert run() == 0
    assert last(capfd) == "server-setup: here: log-folders: done: the log is kept on /data/work"
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER
    assert machine.text(serverlogfolders.JOURNAL_CONF) == JOURNAL_CONF
    assert os.readlink(machine.path("/var/log/journal")) == "/data/work/log/journal"
    assert ["systemctl", "start", "auditd"] in machine.calls


# --log-group GROUP (qiang's Request 22, the survey, fix (d); PLAN.md, "The service account miao"): the command log may be read by a group (miao-logs): auditd.conf gets
# `log_group = GROUP` (auditd then makes its files group-readable) and the folder /data/work/log/audit that group and the mode 0750. The journal's folder is not touched.
# The group must be on the machine. Without it nothing changes. Written by Miao (task 170).

@pytest.fixture
def group(monkeypatch):
    import grp
    import types
    found = []
    monkeypatch.setattr(grp, "getgrnam", lambda name: types.SimpleNamespace(gr_name=name, gr_gid=4242) if name == "miao-logs" else (_ for _ in ()).throw(KeyError(name)))
    monkeypatch.setattr(os, "chown", lambda path, uid, gid: found.append((str(path), uid, gid)))
    return found


def test_a_log_group_is_put_in_auditd_conf_and_given_to_the_audit_folder(machine, group, capfd):
    assert serverlogfolders.log_folders(False, False, log_group="miao-logs") == 0
    assert "log_group = miao-logs\n" in machine.text("/etc/audit/auditd.conf")
    assert group == [(str(machine.path("/data/work/log/audit")), -1, 4242)]
    assert oct(machine.path("/data/work/log/audit").stat().st_mode & 0o7777) == "0o750"
    assert oct(machine.path("/data/work/log/journal").stat().st_mode & 0o7777) == "0o2755"
    assert last(capfd) == "server-setup: here: log-folders: done: the log is kept on /data/work"


def test_a_log_group_that_replaces_another_in_auditd_conf(machine, group):
    machine.path("etc/audit/auditd.conf").write_text(AUDIT_BEFORE + "log_group = adm\n", encoding="utf-8")
    serverlogfolders.log_folders(False, False, log_group="miao-logs")
    lines = machine.text("/etc/audit/auditd.conf").splitlines()
    assert lines.count("log_group = miao-logs") == 1 and "log_group = adm" not in lines


def test_a_log_group_that_is_not_there_is_refused_and_nothing_is_changed(machine, group, capfd):
    assert serverlogfolders.log_folders(False, False, log_group="no-such-group") == 249
    assert capfd.readouterr() == ("", "server-setup: here: log-folders: there is no group no-such-group on this machine; nothing was changed\n")
    assert machine.calls == [] and machine.text("/etc/audit/auditd.conf") == AUDIT_BEFORE


def test_without_a_log_group_it_is_as_before(machine, group):
    assert serverlogfolders.log_folders(False, False, log_group=None) == 0
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER and group == []


def test_a_run_again_with_the_same_group_changes_nothing(machine, group, capfd):
    serverlogfolders.log_folders(False, False, log_group="miao-logs")
    capfd.readouterr()
    machine.calls.clear()
    assert serverlogfolders.log_folders(False, False, log_group="miao-logs") == 0
    assert capfd.readouterr().out == "server-setup: here: log-folders: nothing to do: the log is kept on /data/work already\n" and machine.calls == []


def test_a_dry_run_with_a_log_group_changes_nothing(machine, group, capfd):
    assert serverlogfolders.log_folders(True, False, log_group="miao-logs") == 0
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_BEFORE and group == [] and machine.calls == []
