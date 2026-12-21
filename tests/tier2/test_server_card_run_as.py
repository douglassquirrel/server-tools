"""Tier 2: `server-card --run-as USER` (Settled 202; bernstein's mail of 22:16Z, Squirrel: "yes do that"). Card's own command on the server is run as USER through
`sudo -n -u USER -- CARD ARGUMENTS` (no `sh -c`: on Miao the sudoers rule names card alone), so a job card starts is USER's, not the login's. Card's `install` and
`bundle` are not run that way. The stand-in ssh runs the server's command here with sh; the stand-in sudo (tests/stubs/sudo-as) records its call and runs what follows."""
import os
import shlex

import pytest
from conftest import STUBS

from servertools import servercard

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def server_card(*args):
    return servercard.main([str(arg) for arg in args])


@pytest.fixture
def sudo_log(site, monkeypatch, tmp_path):
    log = tmp_path / "sudo calls"
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-as'}:{os.environ['PATH']}")
    monkeypatch.setenv("RUNAS_TEST_SUDO_LOG", str(log))

    def calls():
        if not log.exists():
            return []
        return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]
    return calls


@WAITING
def test_status_runs_as_the_user_through_sudo_without_a_shell_and_prints_cards_words(site, sudo_log, capfd):
    site.card_state()
    assert server_card("--run-as", "miao", "status") == 0
    assert capfd.readouterr().out.startswith("Reserved: no.\nRunning: nothing.\n")
    [call] = site.ssh_calls()
    assert shlex.split(call[-1])[:5] == ["sudo", "-n", "-u", "miao", "--"]
    assert shlex.split(call[-1])[5] != "sh"
    assert shlex.split(call[-1])[-1] == "status"
    [sudo] = sudo_log()
    assert sudo[:4] == ["-n", "-u", "miao", "--"] and sudo[-1] == "status"


@WAITING
def test_hands_every_argument_to_card_as_given_when_run_as_a_user(site, sudo_log, record):
    site.card_state()
    awkward = ["it's", "a b", "$HOME `id`", "back\\slash", "new\nline", "Zoë", ""]
    assert server_card("--run-as", "miao", "run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                       str(STUBS / "record-args"), *awkward) == 0
    assert record.read_bytes().decode("utf-8").split("\0")[:-1] == awkward


@WAITING
def test_cards_own_exit_code_is_passed_on_when_run_as_a_user(site, sudo_log, capfd):
    site.card_state()
    assert server_card("--run-as", "miao", "wait", "99") == 125
    assert capfd.readouterr().err.startswith("card: there is no job 99")


def test_without_run_as_the_command_is_not_wrapped_in_sudo(site, sudo_log):
    site.card_state()
    assert server_card("status") == 0
    assert sudo_log() == []
    assert shlex.split(site.ssh_calls()[0][-1])[0] != "sudo"


@WAITING
@pytest.mark.parametrize("value", ["Miao", "mi ao", "mi;ao", "1miao", "", "a" * 32])
def test_a_user_name_that_is_not_one_is_refused_before_any_connection(site, sudo_log, capfd, value):
    assert server_card("--run-as", value, "status") == 2
    assert capfd.readouterr().err == (
        f"server-card: --run-as {value}: give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter\n")
    assert site.ssh_calls() == []


@WAITING
@pytest.mark.parametrize("verb", ["install", "bundle"])
def test_run_as_is_refused_for_install_and_bundle(site, sudo_log, capfd, verb):
    assert server_card("--run-as", "miao", verb) == 2
    assert capfd.readouterr().err == "server-card: --run-as is for card's own verbs, not install or bundle\n"
    assert site.ssh_calls() == []


def test_a_shortened_run_as_is_refused(site, sudo_log):
    site.card_state()
    assert server_card("--run", "miao", "status") == 2
    assert site.ssh_calls() == []


@WAITING
def test_the_help_names_run_as(capfd):
    assert server_card("--help") == 0
    assert "--run-as USER" in capfd.readouterr().out
