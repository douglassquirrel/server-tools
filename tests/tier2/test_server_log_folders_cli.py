"""Tier 2: the flags of server-setup log-folders (open question 113; Settled 165), handed to serverlogfolders, with no settings file read."""
import pytest

from servertools import serverbox, serverlogfolders, serversetup


@pytest.fixture
def calls(site, monkeypatch):
    found = []
    monkeypatch.setattr(serverlogfolders, "log_folders", lambda *args: found.append(args) or 250)
    site.settings.unlink()
    return found


def log_folders(*args):
    return serversetup.main(["log-folders", *args])


def test_the_flags_are_handed_over_and_the_exit_code_comes_back(calls):
    assert [log_folders("--here"), log_folders("--here", "--dry-run"), log_folders("--here", "--work-on-the-system-disk")] == [250] * 3
    assert calls == [(False, False), (True, False), (False, True)]


def test_without_here_it_is_refused(calls, capfd):
    assert log_folders("--dry-run") == 2
    assert capfd.readouterr() == ("", "server-setup: log-folders runs at the machine itself: add --here there\n")
    assert calls == []


@pytest.mark.parametrize("flags", [["--server", "gex"], ["--settings", "x.conf"]])
def test_a_server_or_settings_is_refused_with_here(calls, capfd, flags):
    assert serversetup.main([*flags, "log-folders", "--here"]) == 2
    assert capfd.readouterr() == ("", "server-setup: --here is this machine: it takes no --server and no --settings\n")
    assert calls == []


@pytest.mark.parametrize("flag", ["--dry", "--work-on", "--work-on-the-system"])
def test_a_shortened_flag_is_refused(calls, capfd, flag):
    assert log_folders("--here", flag) == 2
    assert "unrecognized arguments" in capfd.readouterr().err
    assert calls == []


def test_the_help_says_the_verb_and_its_exit_codes():
    assert "\nserver-setup log-folders --here [--dry-run] [--work-on-the-system-disk]\n" in serverbox.USAGE
    assert (
        "\n  249  log-folders: refused: nothing was changed\n"
        "  250  log-folders: the change failed, as it says: what was done before it is kept; run it again\n") in serverbox.EXIT_CODES
    assert "log-folders" in serverbox.VERBS


# --log-group GROUP (Request 22, the survey; fix (d)): the group that may read the command log. Waiting for Miao (task 171).

import os

waiting_for_miao = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")


@waiting_for_miao
def test_a_log_group_is_handed_over_as_a_keyword_and_without_it_the_call_is_as_before(site, monkeypatch):
    found = []
    monkeypatch.setattr(serverlogfolders, "log_folders", lambda *args, **kw: found.append((args, kw)) or 250)
    site.settings.unlink()
    assert [log_folders("--here", "--log-group", "miao-logs"), log_folders("--here")] == [250, 250]
    assert found == [((False, False), {"log_group": "miao-logs"}), ((False, False), {})]


@waiting_for_miao
@pytest.mark.parametrize("name", ["A B", "", "miao;ls", "$X", "-x"])
def test_a_log_group_that_is_not_a_name_is_refused_with_2(calls, capfd, name):
    assert log_folders("--here", f"--log-group={name}") == 2
    assert capfd.readouterr().err == f"server-setup: --log-group {name}: give a group name (a-z, 0-9, _ and -)\n" and calls == []


@waiting_for_miao
def test_log_group_is_for_log_folders_changes_not_for_its_status(calls, capfd):
    assert log_folders("status", "--here", "--log-group", "miao-logs") == 2
    assert capfd.readouterr().err == "server-setup: --log-group is for log-folders, not for its status\n" and calls == []
