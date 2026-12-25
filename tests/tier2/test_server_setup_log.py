"""Tier 2: the log verb in server-setup: its arguments, help, refusals before ssh, and as a program (Miao task 67c;
Settled 107; PLAN.md "server-setup log (planned)", "How it is built", 67c). What log status, on and off do is in
test_server_log.py and test_server_log_change.py (tasks 67a and 67b)."""
import os
import subprocess

import pytest
from conftest import STUBS
from test_server_log import COMPLETE, COMPLETE_LINES, FRESH, Answers, said

from servertools import serversetup

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    dialog = tmp_path / "dialog"
    (dialog / "calls").mkdir(parents=True)
    (dialog / "answers").mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(dialog))
    return Answers(folder)


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


def test_log_status_runs_the_log_read_and_says_each_piece(site, answers, capfd):
    answers.call(1, COMPLETE)
    assert setup("log", "status") == 0
    assert capfd.readouterr() == (said(*COMPLETE_LINES, "log complete (9 of 9)"), "")
    [call] = site.ssh_calls()
    assert call[-1] == "sh -s"


def test_log_status_not_complete_is_219(site, answers, capfd):
    answers.call(1, FRESH)
    assert setup("log", "status") == 219
    assert capfd.readouterr().out.endswith(said("log not complete (0 of 9)"))


def test_log_on_dry_run_is_passed_on_and_opens_no_dialog(site, answers, capfd):
    answers.call(1, FRESH)
    assert setup("log", "on", "--dry-run") == 0
    out = capfd.readouterr().out
    assert out.startswith(said("log on: would install: tlog, auditd"))
    assert out.endswith(said("--dry-run: nothing was changed"))
    assert len(site.ssh_calls()) == 1


def test_log_off_runs_log_off(site, answers, capfd):
    answers.call(1, FRESH)
    assert setup("log", "off") == 0
    assert capfd.readouterr().out == said("log off: already off (none of our files; Ubuntu's message of the day not "
                                          "marked): nothing changed")


def test_log_off_dry_run_is_passed_on(site, answers, capfd):
    answers.call(1, COMPLETE)
    assert setup("log", "off", "--dry-run") == 0
    assert capfd.readouterr().out.endswith(said("log off: tlog and auditd stay installed",
                                                "--dry-run: nothing was changed"))
    assert len(site.ssh_calls()) == 1


def test_log_status_takes_no_dry_run(site, answers, capfd):
    assert setup("log", "status", "--dry-run") == 2
    assert capfd.readouterr() == ("", "server-setup: --dry-run is for log on and log off\n")
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args", [["log"], ["log", "start"], ["log", "on", "now"], ["log", "on", "--dry"],
                                  ["log", "status", "--driver", "x"]])
def test_log_takes_only_status_on_or_off_and_dry_run(site, answers, capfd, args):
    assert setup(*args) == 2
    assert site.ssh_calls() == []
    err = capfd.readouterr().err
    assert err.startswith("usage: server-setup") and "invalid choice: 'log'" not in err


def test_a_server_not_in_known_hosts_is_refused_before_any_call(site, answers, capfd):
    (site.project / "known_hosts").write_text("198.51.100.9 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert setup("log", "status") == 201
    assert site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_gives_the_log_form_and_its_codes(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]" in out
    for line in ("  219  log status: the command log is not complete\n",
                 "  220  inspect, check, baseline, log or update: the read failed on the server (sudo refused, say)\n",
                 "  221  log on or off: the change failed, or left the log not as asked\n",
                 ("  222  log on: a new ssh call did not come through our wrapper (our ssh setting goes again by "
                 "itself)\n"),
                 "  223  log on: not approved in the dialog\n"):
        assert line in out
    assert ("Set up a server from the Mac: inspect its facts, check its graphics card, record a baseline, hold its "
            "driver and kernel, install the driver, update it all deliberately, keep a log there of what is run, "
            "and, for offline tests,") in out


def test_log_runs_as_a_program_from_a_project_folder(site, answers):
    answers.call(1, COMPLETE)
    done = subprocess.run([SERVER_SETUP, "log", "status"], cwd=site.project, capture_output=True, text=True,
                          check=False, env=os.environ)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.endswith("server-setup: gex: log complete (9 of 9)\n")
