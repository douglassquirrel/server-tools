"""Tier 2: server-job --here, server-job run on the server itself, with no ssh and no settings file (Miao task 82a;
in-house-tools' Request 20; Settled 118 to 120; PLAN.md "server-job --here"). Each verb's script, the very one it sends
through ssh, is given to a local `sh -s ARG...` on its stdin, with `sudo -n` in front for start and stop when the account
is not root; the run uses the account that runs server-job (Settled 119).

sh and sudo are stand-ins (tests/stubs/here, put first on PATH only here): sh records its arguments and answers each call
in turn from a folder, as the stand-in ssh does; sudo records its arguments and runs the rest. The stand-in ssh is on
PATH too, its log kept, to prove it is never called."""
import os
import pwd
import subprocess

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import STUBS
from test_server_job import EXITED_3, RUNNING, T0
from test_server_log import Answers

from servertools import serverjob, serverjobcli

HERE_STUBS = STUBS / "here"
SERVER_JOB = str(STUBS.parent.parent / "server-job")
WHO = ("--who", "in-house-tools", "--name", "direct-t")
ME = pwd.getpwuid(os.geteuid()).pw_name


def calls_in(log):
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


class Here:
    """The stand-ins' answers and logs for one test."""

    def __init__(self, tmp_path, monkeypatch):
        folder = tmp_path / "sh answers"
        folder.mkdir()
        self.answers = Answers(folder)
        self.sh_log = tmp_path / "sh calls"
        self.sudo_log = tmp_path / "sudo calls"
        monkeypatch.setenv("HERE_TEST_ANSWERS", str(folder))
        monkeypatch.setenv("HERE_TEST_SH_LOG", str(self.sh_log))
        monkeypatch.setenv("HERE_TEST_SUDO_LOG", str(self.sudo_log))
        monkeypatch.setenv("PATH", f"{HERE_STUBS}:{os.environ['PATH']}")

    def sh_calls(self):
        return calls_in(self.sh_log)

    def sudo_calls(self):
        return calls_in(self.sudo_log)


@pytest.fixture
def here(site, tmp_path, monkeypatch):
    return Here(tmp_path, monkeypatch)


def job(*args):
    return serverjobcli.main([str(arg) for arg in args], sleep=lambda seconds: None)


def said(line):
    return f"server-job: this server: in-house-tools/direct-t: {line}\n"


# Each verb gives its own script to a local sh, with no ssh

@pytest.mark.parametrize("argv, script, args", [
    (("status", *WHO), "STATUS", ["in-house-tools", "direct-t"]),
    (("output", *WHO, "--lines", "5"), "OUTPUT", ["in-house-tools", "direct-t", "5"]),
    (("output", *WHO, "--all"), "OUTPUT", ["in-house-tools", "direct-t", "all"]),
    (("list", "--who", "in-house-tools"), "LIST", ["in-house-tools"]),
])
def test_a_read_gives_the_scripts_own_text_to_a_local_sh_with_no_sudo_and_no_ssh(site, here, argv, script, args):
    here.answers.call(1, out=RUNNING if script == "STATUS" else "")
    job("--here", *argv)
    assert here.sh_calls() == [["-s", *args]]
    assert here.answers.sent(1) == getattr(serverjob, script)
    assert here.sudo_calls() == []
    assert site.ssh_calls() == []


def test_start_as_another_account_goes_through_sudo_and_the_run_uses_that_account(site, here, capfd):
    here.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 0
    assert here.sudo_calls() == [["-n", "sh", "-s", "in-house-tools", "direct-t", "60", "30", ME, "sleep", "30"]]
    assert here.sh_calls() == [["-s", "in-house-tools", "direct-t", "60", "30", ME, "sleep", "30"]]
    assert here.answers.sent(1) == serverjob.START
    assert site.ssh_calls() == []
    assert capfd.readouterr() == (said(f"started {T0}, limit 60s: sleep 30"), "")


def test_start_as_root_needs_no_sudo_and_the_run_is_roots(site, here, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    here.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 0
    assert here.sudo_calls() == []
    assert here.sh_calls() == [["-s", "in-house-tools", "direct-t", "60", "30", "root", "sleep", "30"]]


def test_stop_as_another_account_goes_through_sudo(site, here, capfd):
    here.answers.call(1, out="@@stopped@@\n")
    assert job("--here", "stop", *WHO) == 0
    assert here.sudo_calls() == [["-n", "sh", "-s", "in-house-tools", "direct-t"]]
    assert here.answers.sent(1) == serverjob.STOP
    assert capfd.readouterr() == (said("stopped"), "")


def test_status_says_this_server_in_place_of_a_servers_name(site, here, capfd):
    here.answers.call(1, out=RUNNING)
    assert job("--here", "status", *WHO) == 0
    assert capfd.readouterr() == (said(f"running since {T0}"), "")


def test_wait_asks_here_until_the_run_ends_and_exits_with_its_code(site, here, capfd):
    here.answers.call(1, out=RUNNING)
    here.answers.call(2, out=EXITED_3)
    assert job("--here", "wait", *WHO, "--every", "5s") == 3
    assert here.sh_calls() == [["-s", "in-house-tools", "direct-t"]] * 2
    assert capfd.readouterr().out == (said(f"running since {T0}: waiting for it to end")
                                      + said(f"ended 2026-12-13T18:30:00Z with exit 3 (started {T0})"))


def test_the_programs_arguments_reach_sh_each_as_it_was_given(site, here):
    odd = ["a b", "it's", 'say "hi"', "$HOME", "back\\slash", "two\nlines", "</script>", "café", "--dry-run"]
    here.answers.call(1, out=f"@@started@@ {T0}\n")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "/usr/bin/python3", *odd) == 0
    assert here.sh_calls() == [["-s", "in-house-tools", "direct-t", "60", "30", ME, "/usr/bin/python3", *odd]]


def test_a_dry_run_start_runs_nothing(site, here, capfd):
    assert job("--here", "start", *WHO, "--limit", "1m", "--dry-run", "--", "sleep", "30") == 0
    assert here.sh_calls() == [] and here.sudo_calls() == [] and site.ssh_calls() == []
    assert capfd.readouterr() == (said("would start, limit 60s, grace 30s: sleep 30; nothing was started"), "")


# No settings file is read

def test_no_settings_file_is_needed(site, here, tmp_path, monkeypatch, capfd):
    monkeypatch.setenv("SERVER_TOOLS_SETTINGS", str(tmp_path / "no such settings"))
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    here.answers.call(1, out=RUNNING)
    assert job("--here", "status", *WHO) == 0
    assert capfd.readouterr() == (said(f"running since {T0}"), "")


@pytest.mark.parametrize("flags", [("--settings", "servers.conf"), ("--server", "gex")])
def test_here_with_settings_or_a_server_is_refused_with_2_and_nothing_runs(site, here, capfd, flags):
    assert job("--here", *flags, "status", *WHO) == 2
    assert capfd.readouterr() == ("", ("server-job: --here runs on this server itself and reads no settings: leave out "
                                       "--settings and --server\n"))
    assert here.sh_calls() == [] and site.ssh_calls() == []


def test_here_is_not_taken_from_its_first_letters(site, here):
    assert job("--her", "status", *WHO) == 2
    assert here.sh_calls() == [] and site.ssh_calls() == []


def test_a_bad_name_is_still_refused_with_2_before_anything_runs(site, here):
    assert job("--here", "status", "--who", "In House", "--name", "direct-t") == 2
    assert here.sh_calls() == []


# Failures here

def test_sudo_wanting_a_password_is_241_and_nothing_is_started(site, here, capfd, monkeypatch):
    monkeypatch.setenv("HERE_TEST_SUDO_PASSWORD", "yes")
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 241
    assert here.sh_calls() == []
    assert capfd.readouterr() == ("", (f"server-job: this server: this needs root, and sudo asks for a password: run "
                                       f"it as root, or give {ME} sudo without a password\n"))


def test_a_start_that_fails_here_is_241_with_its_words(site, here, capfd):
    here.answers.call(1, err="mkdir: cannot create directory '/data/work/in-house-tools/jobs'\n", code=3)
    assert job("--here", "start", *WHO, "--limit", "1m", "--", "sleep", "30") == 241
    assert capfd.readouterr() == ("", said("the start failed on the server (exit 3): mkdir: cannot create directory "
                                           "'/data/work/in-house-tools/jobs'"))


def test_systemd_not_answering_within_the_time_limit_is_241(site, here, capfd, monkeypatch):
    monkeypatch.setattr(serverjob, "TIME_LIMIT", 0.3)
    here.answers.call(1, hang=True)
    assert job("--here", "status", *WHO) == 241
    assert capfd.readouterr() == ("", ("server-job: this server did not answer within 0.3 seconds: see server-job "
                                       "--here status\n"))


def test_wait_stops_at_a_failure_here_rather_than_waiting_through_it(site, here, capfd, monkeypatch):
    monkeypatch.setattr(serverjob, "TIME_LIMIT", 0.3)
    here.answers.call(1, hang=True)
    assert job("--here", "wait", *WHO) == 241
    assert here.sh_calls() == [["-s", "in-house-tools", "direct-t"]]
    assert "not answering over ssh" not in capfd.readouterr().err


def test_no_sh_to_be_found_is_241(site, here, tmp_path, capfd, monkeypatch):
    nothing = tmp_path / "no programs"
    nothing.mkdir()
    monkeypatch.setenv("PATH", str(nothing))
    assert job("--here", "status", *WHO) == 241
    assert capfd.readouterr() == ("", "server-job: this server: sh could not be started: No such file or directory\n")


# Help, and as a program

def test_help_names_the_here_form(capfd):
    assert job("--help") == 0
    out = capfd.readouterr().out
    assert any(line.startswith("server-job --here ") for line in out.splitlines())


def test_as_a_program_here_runs_with_no_settings(site, here, tmp_path):
    here.answers.call(1, out=RUNNING)
    env = dict(os.environ, SERVER_TOOLS_SETTINGS=str(tmp_path / "no such settings"))
    result = subprocess.run([SERVER_JOB, "--here", "status", *WHO], capture_output=True, text=True, env=env,
                            check=False)
    assert (result.returncode, result.stdout, result.stderr) == (0, said(f"running since {T0}"), "")
    assert site.ssh_calls() == []
