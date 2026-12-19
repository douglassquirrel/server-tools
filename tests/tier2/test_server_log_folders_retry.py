"""Tier 2: log-folders makes auditd try again until /data/work is there. Tried on Lima, 19 December 2026: at the start of a machine whose disk is mounted
a moment after auditd starts (not by a systemd mount unit), auditd said 'Could not open dir /data/work/log/audit', exited 6 and, after five quick tries,
was not started again: the audit log of the whole run was lost. With these lines it came up on its second try."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from test_server_log_folders import Machine, run

from servertools import serverlogfolders

OLD_DROPIN = ("# server-tools log-folders: the audit log is on /data/work, so wait for it, but never fail without it.\n"
              "[Unit]\nAfter=data-work.mount\nWants=data-work.mount\n")
NEW_DROPIN = ("# server-tools log-folders: the audit log is on /data/work: wait for the disk, try again until it is there, never fail the box without it.\n"
              "[Unit]\nAfter=data-work.mount\nWants=data-work.mount\nStartLimitIntervalSec=0\n"
              "[Service]\nRestart=always\nRestartSec=2\nRestartPreventExitStatus=\n")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def test_the_dropin_makes_auditd_try_again_every_two_seconds_without_end(machine):
    run()
    assert machine.text(serverlogfolders.AUDIT_DROPIN) == NEW_DROPIN


def test_a_machine_done_with_the_old_dropin_is_mended_by_running_it_again(machine, capfd):
    run()
    machine.path(serverlogfolders.AUDIT_DROPIN).write_text(OLD_DROPIN, encoding="utf-8")
    machine.calls.clear()
    capfd.readouterr()
    assert run() == 0
    assert machine.text(serverlogfolders.AUDIT_DROPIN) == NEW_DROPIN
    assert ["systemctl", "daemon-reload"] in machine.calls
    assert capfd.readouterr().out.splitlines()[-1] == "server-setup: here: log-folders: done: the log is kept on /data/work"


def test_run_again_after_that_it_changes_nothing(machine, capfd):
    run()
    machine.calls.clear()
    capfd.readouterr()
    assert run() == 0
    assert machine.calls == []
    assert capfd.readouterr().out == "server-setup: here: log-folders: nothing to do: the log is kept on /data/work already\n"
