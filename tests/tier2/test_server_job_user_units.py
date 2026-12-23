"""Tier 2: server-job --here run by an account that is not root and has linger on (as `miao` has): the run is a unit in
that account's own systemd manager (`systemd-run --user`), with no sudo and nothing as root (open question 131;
Squirrel, 23 December 2026: "build b)"). An account without linger, root, and --run-as another account go on as before.

The stand-ins are server-job --here's own (tests/stubs/here: sh and sudo); linger is a folder of the test's own, in
place of /var/lib/systemd/linger. The scripts are never run here (they name /data/work): their text is checked, and that
/bin/sh can parse them."""
import os
import pwd
import subprocess

import pytest
from conftest import STUBS
from test_server_job import RUNNING, T0
from test_server_log import Answers

from servertools import serverjob, serverjobcli

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
HERE_STUBS = STUBS / "here"
WHO = ("--who", "in-house-tools", "--name", "direct-t")
ME = pwd.getpwuid(os.geteuid()).pw_name


def calls_in(log):
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


class Here:
    def __init__(self, tmp_path, monkeypatch, linger):
        folder = tmp_path / "sh answers"
        folder.mkdir()
        self.answers = Answers(folder)
        self.sh_log = tmp_path / "sh calls"
        self.sudo_log = tmp_path / "sudo calls"
        self.linger = tmp_path / "linger"
        self.linger.mkdir()
        if linger:
            (self.linger / ME).write_text("", encoding="utf-8")
        monkeypatch.setattr(serverjob, "LINGER", str(self.linger), raising=False)
        monkeypatch.setenv("HERE_TEST_ANSWERS", str(folder))
        monkeypatch.setenv("HERE_TEST_SH_LOG", str(self.sh_log))
        monkeypatch.setenv("HERE_TEST_SUDO_LOG", str(self.sudo_log))
        monkeypatch.setenv("PATH", f"{HERE_STUBS}:{os.environ['PATH']}")

    def sh_calls(self):
        return calls_in(self.sh_log)

    def sudo_calls(self):
        return calls_in(self.sudo_log)


@pytest.fixture
def lingering(site, tmp_path, monkeypatch):
    return Here(tmp_path, monkeypatch, linger=True)


@pytest.fixture
def not_lingering(site, tmp_path, monkeypatch):
    return Here(tmp_path, monkeypatch, linger=False)


def job(*args):
    return serverjobcli.main([str(arg) for arg in args], sleep=lambda seconds: None)


def said(line):
    return f"server-job: this server: in-house-tools/direct-t: {line}\n"


@XFAIL
def test_a_start_by_a_lingering_account_is_a_user_unit_with_no_sudo(site, lingering, capfd):
    lingering.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 0
    assert lingering.sudo_calls() == []
    assert lingering.sh_calls() == [["-s", "in-house-tools", "direct-t", "60", "30", ME, "sleep", "30"]]
    assert lingering.answers.sent(1) == serverjob.START_USER
    assert site.ssh_calls() == []
    assert capfd.readouterr() == (said(f"started {T0}, limit 60s: sleep 30"), "")


@XFAIL
def test_a_stop_by_a_lingering_account_needs_no_sudo(site, lingering, capfd):
    lingering.answers.call(1, out="@@stopped@@\n")
    assert job("--here", "stop", *WHO) == 0
    assert lingering.sudo_calls() == []
    assert lingering.sh_calls() == [["-s", "in-house-tools", "direct-t"]]
    assert lingering.answers.sent(1) == serverjob.STOP
    assert capfd.readouterr() == (said("stopped"), "")


def test_reads_by_a_lingering_account_are_as_before(site, lingering, capfd):
    lingering.answers.call(1, out=RUNNING)
    assert job("--here", "status", *WHO) == 0
    assert lingering.answers.sent(1) == serverjob.STATUS
    assert lingering.sudo_calls() == []
    assert capfd.readouterr() == (said(f"running since {T0}"), "")


def test_an_account_without_linger_goes_through_sudo_as_before(site, not_lingering):
    not_lingering.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 0
    assert not_lingering.sudo_calls() == [["-n", "sh", "-s", "in-house-tools", "direct-t", "60", "30", ME, "sleep",
                                           "30"]]
    assert not_lingering.answers.sent(1) == serverjob.START


def test_run_as_another_account_goes_through_sudo_even_when_lingering(site, lingering):
    lingering.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--run-as", "film", "--", "sleep", "30") == 0
    assert lingering.sudo_calls() == [["-n", "sh", "-s", "in-house-tools", "direct-t", "60", "30", "film", "sleep",
                                       "30"]]
    assert lingering.answers.sent(1) == serverjob.START


def test_root_with_linger_is_still_a_system_unit(site, lingering, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    (lingering.linger / "root").write_text("", encoding="utf-8")
    lingering.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 0
    assert lingering.sudo_calls() == []
    assert lingering.answers.sent(1) == serverjob.START


@XFAIL
def test_a_dry_run_by_a_lingering_account_says_where_the_run_would_go(site, lingering, capfd):
    assert job("--here", "start", *WHO, "--limit", "1m", "--dry-run", "--", "sleep", "30") == 0
    assert lingering.sh_calls() == [] and lingering.sudo_calls() == []
    assert capfd.readouterr() == (said(f"would start, limit 60s, grace 30s, in {ME}'s own systemd manager: sleep 30; "
                                       "nothing was started"), "")


# The scripts' text

@XFAIL
def test_the_user_units_start_has_no_root_step():
    script = serverjob.START_USER
    assert "systemd-run --user " in script
    for word in ("--uid", "chown", "sudo"):
        assert word not in script
    assert 'XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"' in script
    assert '"$dir/$name.user-unit"' in script        # the mark that tells the reads where the run is
    for prop in ("RuntimeMaxSec", "TimeoutStopSec", "KillMode=control-group", "WorkingDirectory", "StandardOutput",
                 "StandardError", "ExecStopPost"):
        assert f"--property={prop}" in script


@XFAIL
@pytest.mark.parametrize("name", ["STATUS", "LIST", "STOP", "START", "START_USER"])
def test_every_script_that_asks_systemd_knows_a_user_units_run(name):
    script = getattr(serverjob, name)
    assert "user-unit" in script
    assert "systemctl --user" in script


@XFAIL
@pytest.mark.parametrize("name", ["STATUS", "LIST", "STOP"])
def test_a_user_units_run_is_asked_of_its_owners_manager_as_root_too(name):
    assert '--machine="$u@"' in getattr(serverjob, name)


@XFAIL
def test_a_new_start_moves_an_old_runs_user_unit_mark_aside_with_its_other_files():
    for name in ("START", "START_USER"):
        assert "for part in log end stopped started user-unit" in getattr(serverjob, name)


@pytest.mark.parametrize("name", ["START", "START_USER", "STATUS", "STOP", "OUTPUT", "LIST"])
def test_every_script_parses(name):
    script = getattr(serverjob, name, None)
    if script is None:
        pytest.xfail("waiting for the code")
    done = subprocess.run(["/bin/sh", "-n"], input=script, capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "")
