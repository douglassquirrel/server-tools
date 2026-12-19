"""Tier 2: log-folders makes the journal's flush wait for /data/work. Tried on Lima with /data/work mounted from fstab, 19 December 2026: systemd does
not follow the link /var/log/journal when it orders mounts, so systemd-journal-flush ran at 1.6 s and the disk was mounted at 2.6 s: the boot's journal
stayed in memory and was lost at the next restart. With RequiresMountsFor=/data/work on the flush service the disk came first and the whole boot was kept."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from test_server_log_folders import Machine, run

FLUSH_DROPIN = "/etc/systemd/system/systemd-journal-flush.service.d/server-tools-work.conf"
FLUSH_TEXT = ("# server-tools log-folders: flush the journal to /data/work only once the disk is mounted (systemd does not follow the link "
              "/var/log/journal when it orders mounts).\n[Unit]\nRequiresMountsFor=/data/work\n")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def test_the_journals_flush_waits_for_the_disk(machine):
    run()
    assert machine.text(FLUSH_DROPIN) == FLUSH_TEXT


def test_a_machine_done_without_it_is_mended_by_running_it_again(machine, capfd):
    run()
    machine.path(FLUSH_DROPIN).unlink(missing_ok=True)
    machine.calls.clear()
    capfd.readouterr()
    assert run() == 0
    assert machine.text(FLUSH_DROPIN) == FLUSH_TEXT
    assert ["systemctl", "daemon-reload"] in machine.calls
    assert capfd.readouterr().out.splitlines()[-1] == "server-setup: here: log-folders: done: the log is kept on /data/work"


def test_run_again_after_that_it_changes_nothing(machine, capfd):
    run()
    machine.calls.clear()
    capfd.readouterr()
    assert run() == 0
    assert machine.calls == []
    assert capfd.readouterr().out == "server-setup: here: log-folders: nothing to do: the log is kept on /data/work already\n"


def test_a_dry_run_writes_nothing_of_it(machine):
    assert run(dry_run=True) == 0
    assert not machine.path(FLUSH_DROPIN).exists()
