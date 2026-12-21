"""Tier 2: server-card install --sudo (qiang's Request 22, the survey; Settled 191). On Miao the folder /data/work/server-tools belongs to the service account `miao`, and the
login, who is not it, cannot write there: with --sudo each call the install makes on the server (what current points to, what the server holds, the copy itself) goes
through `sudo -n env TAR_OPTIONS=--no-same-owner sh -c SCRIPT`, so that it is made as root, and the files unpacked are not given the number of the Mac's user (GNU tar,
run as root, would). Without --sudo nothing changes. Waiting for Miao (task 165); sudo is a stand-in (tests/stubs/sudo), on PATH only here."""
import os

import pytest
from conftest import FIRST, STUBS

from servertools import servercard

waiting_for_miao = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")
PREFIX = ["-n", "env", "TAR_OPTIONS=--no-same-owner", "sh", "-c"]


def server_card(*args):
    return servercard.main(["install", *args])


@pytest.fixture
def sudo_log(tmp_path, monkeypatch):
    log = tmp_path / "sudo calls"
    monkeypatch.setenv("INSTALL_TEST_SUDO_LOG", str(log))
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo'}:{os.environ['PATH']}")
    return log


def sudo_calls(log):
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


@waiting_for_miao
def test_sudo_makes_the_install_through_sudo_and_the_release_is_there(site, install, sudo_log, capfd):
    assert servercard.main(["install", "--sudo"]) == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert (install / "releases" / FIRST[:12] / "card").exists()
    calls = sudo_calls(sudo_log)
    assert len(calls) == len(site.ssh_calls()) >= 2
    assert all(call[:5] == PREFIX and len(call) == 6 for call in calls)


@waiting_for_miao
def test_each_call_of_the_install_goes_through_sudo_the_command_the_server_is_given_starts_with_sudo(site, install, sudo_log):
    servercard.main(["install", "--sudo"])
    assert all(call[-1].startswith("sudo -n env TAR_OPTIONS=--no-same-owner sh -c ") for call in site.ssh_calls())


@waiting_for_miao
def test_a_dry_run_with_sudo_asks_what_current_points_to_through_sudo_and_copies_nothing(site, install, sudo_log, capfd):
    assert servercard.main(["install", "--sudo", "--dry-run"]) == 0
    assert capfd.readouterr().out.startswith("server-card: would install server-tools ")
    [call] = sudo_calls(sudo_log)
    assert call[:5] == PREFIX and "readlink" in call[5]
    assert not (install / "releases").exists()


@waiting_for_miao
def test_a_second_install_with_sudo_asks_what_the_server_holds_through_sudo_too(site, install, sudo_log, monkeypatch):
    assert servercard.main(["install", "--sudo"]) == 0
    first = len(sudo_calls(sudo_log))
    monkeypatch.setattr(servercard, "get_commit", lambda checkout, ref=None, own=False: "b" * 40)
    assert servercard.main(["install", "--sudo"]) == 0
    assert len(sudo_calls(sudo_log)) - first >= 2
    assert all(call[:5] == PREFIX for call in sudo_calls(sudo_log))


@waiting_for_miao
def test_without_sudo_nothing_goes_through_it(site, install, sudo_log):
    assert servercard.main(["install"]) == 0
    assert sudo_calls(sudo_log) == []
    assert not any("sudo -n" in call[-1] for call in site.ssh_calls())


@waiting_for_miao
def test_sudo_twice_is_refused_with_2_and_nothing_is_sent(site, install, sudo_log, capfd):
    assert servercard.main(["install", "--sudo", "--sudo"]) == 2
    assert capfd.readouterr().err.startswith("server-card: install takes only")
    assert site.ssh_calls() == [] and sudo_calls(sudo_log) == []


@waiting_for_miao
def test_sudo_belongs_to_install_only(site, install, sudo_log, capfd):
    assert servercard.main(["bundle", "--sudo", "--out", "x"]) != 0
    assert sudo_calls(sudo_log) == []


@waiting_for_miao
def test_help_names_the_sudo_flag(capfd):
    assert servercard.main(["--help"]) == 0
    assert "install [--commit REF] [--sudo] [--dry-run]" in capfd.readouterr().out
