"""Tier 1: servers.ssh_argv with a `run_as` in the server (Request 24 round 2: qiang's question of 21 December 2026, Squirrel: "do 'widen squirrel's rule
to run any command as miao, and add --run-as miao to server-run and server-copy, as server-job already has'").

A server without it: the arguments are as they always were. With it: the one command for the server's shell becomes
`sudo -n -u USER -- sh -c COMMAND`, COMMAND quoted whole, so that what ran as the login runs as USER, whatever it holds (pipes, `&&`, quotes).
Looked at without the question for a private drive that stands before each command (test_asking_is_the_rule.py has it)."""
import shlex

import pytest

from servertools import servers

SETTINGS = {"known_hosts": "/p/known_hosts"}
SERVER = servers.unasked({"key": "/k/id", "port": 22, "user": "ubuntu", "address": "203.0.113.7"})


def last(server, command):
    return servers.ssh_argv(SETTINGS, server, command)[-1]


def test_a_server_without_run_as_gets_its_command_unchanged():
    assert last(SERVER, "tar -xf -") == "tar -xf -"
    assert last(dict(SERVER, run_as=None), "tar -xf -") == "tar -xf -"


def test_with_run_as_the_command_is_run_by_sudo_without_a_password_as_that_user_in_a_shell():
    assert last(dict(SERVER, run_as="miao"), "tar -xf -") == "sudo -n -u miao -- sh -c 'tar -xf -'"


def test_only_the_last_argument_changes():
    plain = servers.ssh_argv(SETTINGS, SERVER, "tar -xf -")
    wrapped = servers.ssh_argv(SETTINGS, dict(SERVER, run_as="miao"), "tar -xf -")
    assert wrapped[:-1] == plain[:-1] and wrapped[-1] != plain[-1]


@pytest.mark.parametrize("command", ["mkdir -p -- '/a b' && tar -C '/a b' -xf -", "echo 'it'\"'\"'s' $HOME `id` $(id)\nline two", "printf 'Zoë é ü'",
                                     "python3 -c 'print(1)' '{\"a\": \"b\"}'", ""])
def test_the_command_arrives_whole_whatever_it_holds(command):
    assert shlex.split(last(dict(SERVER, run_as="miao"), command)) == ["sudo", "-n", "-u", "miao", "--", "sh", "-c", command]


def test_the_user_name_is_one_word_of_the_command_never_pasted_into_it():
    assert shlex.split(last(dict(SERVER, run_as="a b"), "true")) == ["sudo", "-n", "-u", "a b", "--", "sh", "-c", "true"]


@pytest.mark.parametrize("name", ["miao", "a", "a-b_c9", "a" * 31, "z9"])
def test_a_plain_user_name_has_no_problem(name):
    assert servers.run_as_problem(name) is None


@pytest.mark.parametrize("name", ["", "Miao", "1miao", "-x", "mi ao", "miao;id", "$(id)", "a" * 32, "zoë", "miao\n"])
def test_a_name_that_is_not_plain_has_the_one_problem_in_words(name):
    assert servers.run_as_problem(name) == "give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter"
