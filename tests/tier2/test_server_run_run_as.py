"""Tier 2: `server-run --run-as USER` (Request 24 round 2; qiang's question of 21 December 2026, Squirrel: "add --run-as miao to server-run and server-copy, as
server-job already has"). The one command that server-run sends (a COMMAND, `bash -s` for a --script, the words of --args) is run on the server as USER:
`sudo -n -u USER -- sh -c COMMAND`. Standard input, the output, the exit code and the log are as before.

The stand-in ssh runs the server's command here with sh; the stand-in sudo (tests/stubs/sudo-as) records its call and then runs what follows its own words."""
import os
import shlex

import pytest
from conftest import STUBS

from servertools import serverrun

SUDO = ["sudo", "-n", "-u", "miao", "--", "sh", "-c"]


def sent(call):
    """The words of the one command sent, without the question for a private drive, which is asked as that account too."""
    *before, last = shlex.split(call[-1])
    return [*before, shlex.split(last)[-1] if last.startswith("sh -c 'away()") else last]


def server_run(site, *args):
    return serverrun.main(["--settings", str(site.settings), "--server", "gex", *[str(arg) for arg in args]])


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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_is_run_as_the_user_and_its_output_comes_back(site, sudo_log, capfd):
    assert server_run(site, "--run-as", "miao", "echo \"it's $((6 * 7))\"") == 0
    assert capfd.readouterr().out == "it's 42\n"
    assert [call[-1].startswith("sudo -n -u miao -- sh -c ") for call in site.ssh_calls()] == [True]
    assert sent(site.ssh_calls()[0]) == [*SUDO, "echo \"it's $((6 * 7))\""]
    assert [sent(call) for call in sudo_log()] == [["-n", "-u", "miao", "--", "sh", "-c", "echo \"it's $((6 * 7))\""]]


def test_a_dry_run_shows_the_wrapped_command_and_runs_nothing(site, sudo_log, capfd):
    assert server_run(site, "--run-as", "miao", "--dry-run", "nvidia-smi --list-gpus") == 0
    first = capfd.readouterr().out.splitlines()[0]
    assert first.startswith("would run: ssh ")
    assert shlex.split(first[len("would run: "):])[-1] == "sudo -n -u miao -- sh -c 'nvidia-smi --list-gpus'"
    assert site.ssh_calls() == [] and sudo_log() == []


def test_a_script_is_sent_on_standard_input_to_a_shell_run_as_the_user(site, sudo_log, capfd, tmp_path):
    script = tmp_path / "make it's.sh"
    script.write_text("echo \"as $((1 + 1)) lines\"\nprintf 'Zoë\\n'\n", encoding="utf-8")
    assert server_run(site, "--run-as", "miao", "--script", script) == 0
    assert capfd.readouterr().out == "as 2 lines\nZoë\n"
    assert sent(site.ssh_calls()[0]) == [*SUDO, "bash -s"]
    assert len(sudo_log()) == 1


def test_args_are_one_program_with_its_words_run_as_the_user(site, sudo_log, capfd):
    assert server_run(site, "--run-as", "miao", "--args", "printf", "%s|", "a b", "it's $HOME") == 0
    assert capfd.readouterr().out == "a b|it's $HOME|"
    assert sent(site.ssh_calls()[0]) == [*SUDO, "printf '%s|' 'a b' 'it'\"'\"'s $HOME'"]


def test_the_exit_code_of_the_command_goes_through(site, sudo_log, capfd):
    assert server_run(site, "--run-as", "miao", "echo before; exit 7") == 7
    assert capfd.readouterr().out == "before\n"
    assert len(sudo_log()) == 1


def test_without_run_as_the_command_goes_as_it_did_and_sudo_is_not_used(site, sudo_log, capfd):
    assert server_run(site, "echo plain") == 0
    assert capfd.readouterr().out == "plain\n"
    assert [call[-1] for call in site.ssh_calls()] == ["echo plain"] and sudo_log() == []


@pytest.mark.parametrize("name", ["Miao", "1miao", "-x", "mi ao", "miao;id", "$(id)", "a" * 32, "zoë"])
def test_a_user_name_that_is_not_plain_is_refused_before_ssh_starts(site, sudo_log, capfd, name):
    assert server_run(site, "--run-as", name, "true") == 120
    assert capfd.readouterr().err == f"server-run: --run-as {name}: give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter\n"
    assert site.ssh_calls() == [] and sudo_log() == []


@pytest.mark.parametrize("words", [["true", "--run-as"], ["--run-as", "", "true"]])
def test_run_as_needs_a_user_name_after_it(site, capfd, words):
    assert server_run(site, *words) == 120
    assert capfd.readouterr().err == "server-run: --run-as needs the user's name after it\n"
    assert site.ssh_calls() == []


def test_a_shortened_flag_is_refused(site, capfd):
    assert server_run(site, "--run", "miao", "true") == 120
    assert "unknown flag --run" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_the_help_names_the_flag(capfd):
    assert serverrun.main(["--help"]) == 0
    assert "--run-as USER" in capfd.readouterr().out
