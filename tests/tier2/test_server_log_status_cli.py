"""Tier 2: the flags of server-setup log-folders status (Settled 166), handed to serverlogstatus, with no settings file read."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverbox, serverlogfolders, serverlogstatus, serversetup


@pytest.fixture
def calls(site, monkeypatch):
    found = {"status": 0, "log": []}
    monkeypatch.setattr(serverlogstatus, "status", lambda: found.update(status=found["status"] + 1) or 251, raising=False)
    monkeypatch.setattr(serverlogfolders, "log_folders", lambda *args: found["log"].append(args) or 250)
    site.settings.unlink()
    return found


def log_folders(*args):
    return serversetup.main(["log-folders", *args])


def test_status_is_handed_over_and_its_exit_code_comes_back(calls):
    assert log_folders("status", "--here") == 251
    assert calls == {"status": 1, "log": []}


def test_log_folders_without_status_goes_on_as_it_did(calls):
    assert [log_folders("--here"), log_folders("--here", "--dry-run")] == [250, 250]
    assert calls == {"status": 0, "log": [(False, False), (True, False)]}


def test_status_without_here_is_refused(calls, capfd):
    assert log_folders("status") == 2
    assert capfd.readouterr() == ("", "server-setup: log-folders runs at the machine itself: add --here there\n")
    assert calls == {"status": 0, "log": []}


@pytest.mark.parametrize("flags", [["--server", "gex"], ["--settings", "x.conf"]])
def test_a_server_or_settings_is_refused_with_here(calls, capfd, flags):
    assert serversetup.main([*flags, "log-folders", "status", "--here"]) == 2
    assert capfd.readouterr() == ("", "server-setup: --here is this machine: it takes no --server and no --settings\n")
    assert calls == {"status": 0, "log": []}


@pytest.mark.parametrize("flag", ["--dry-run", "--work-on-the-system-disk"])
def test_the_flags_of_the_change_are_refused_with_status(calls, capfd, flag):
    assert log_folders("status", "--here", flag) == 2
    assert capfd.readouterr() == ("", f"server-setup: {flag} is not for log-folders status\n")
    assert calls == {"status": 0, "log": []}


def test_another_action_is_refused(calls, capfd):
    assert log_folders("restart", "--here") == 2
    assert "invalid choice: 'restart'" in capfd.readouterr().err
    assert calls == {"status": 0, "log": []}


def test_the_help_says_the_action_and_its_exit_code():
    assert serverbox.USAGE.endswith("\nserver-setup log-folders --here [--dry-run] [--work-on-the-system-disk]\nserver-setup log-folders status --here")
    assert serverbox.EXIT_CODES.endswith("\n  251  log-folders status: the log is not kept on /data/work as it should be, or it could not be read")
