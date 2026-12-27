"""Tier 1: a call to a server asks for cleanroom's marks of a private drive because it is a call to a server, not because its command thought of it (gardener's reading of 7be9521, 27 December 2026, B1 to B3; PLAN.md, Settled 320). `servers.ssh_argv` puts the question before every command; the few that need not ask are
named here, and nowhere else is an ssh line made but in server-copy home, whose rsync has an ssh of its own and asks by --rsync-path."""
import re
from pathlib import Path

import pytest

from servertools import copyhome, drivemarks, servers

CODE = Path(__file__).resolve().parents[2] / "servertools"
SETTINGS = {"known_hosts": "/k"}
SERVER = {"address": "203.0.113.7", "user": "root", "key": "/key", "port": 22}
# Who may leave the question out, and why
NEED_NOT = {"serverup.py": "it reads /proc/uptime alone", "servercardlink.py": "it runs `true`, to see whether the server answers",
            "serverblock.py": "`block keep` only tightens, and says no more than whether the block is on: refused, the block's timer would end it in the midst of a session"}


def asked_for(server):
    return servers.ssh_argv(SETTINGS, server, "echo hello")[-1]


def test_a_server_as_the_settings_give_it_is_asked_first():
    assert asked_for(SERVER) == servers.remote([*drivemarks.beside_none(), "sh", "-c", "echo hello"])


def test_as_another_account_the_question_is_that_accounts_too():
    assert asked_for(dict(SERVER, run_as="miao")) == "sudo -n -u miao -- sh -c " + servers.remote([servers.remote([*drivemarks.beside_none(), "sh", "-c", "echo hello"])])


def test_only_a_call_that_says_so_is_not():
    assert asked_for(servers.unasked(SERVER)) == "echo hello" and "first" not in SERVER


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_those_that_say_so_are_these_alone():
    saying = {path.name for path in CODE.glob("*.py") if re.search(r"\bunasked\(", path.read_text(encoding="utf-8")) and path.name != "servers.py"}
    assert saying == set(NEED_NOT)


@pytest.mark.parametrize("empty", [[], (), "", False])
def test_an_empty_question_is_an_error_and_no_way_not_to_ask(empty):
    """One that came to be empty by a slip was "do not ask" (gardener's reading of 37e7aa6, 27 December 2026)."""
    with pytest.raises(ValueError, match="unasked"):
        asked_for(dict(SERVER, first=empty))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_words_of_its_own_are_given_by_card_try_and_server_run_alone():
    """card-try's ask too, and go by way of server-copy; server-run's are the question with the login's own shell after it, or, with --beside-a-drive, only a place to stand (tests/tier2/test_server_run_asks.py)."""
    giving = {path.name for path in CODE.glob("*.py") if re.search(r"""\[["']first["']\]|dict\([^()]*\bfirst=""", path.read_text(encoding="utf-8"))}
    assert giving == {"servers.py", "cardtry.py", "servercopy.py", "serverrun.py"}
    standing = {path.name for path in CODE.glob("*.py") if "standing_there(" in path.read_text(encoding="utf-8")}
    assert standing == {"drivemarks.py", "serverrun.py"}


def test_no_other_module_makes_an_ssh_line_of_its_own():
    making = {path.name for path in CODE.glob("*.py") if re.search(r"""[\[(]["'](/usr/bin/)?(ssh|scp|sftp)["']\s*,|["'](ssh|scp|sftp) -""", path.read_text(encoding="utf-8"))}
    assert making == {"servers.py", "copyhome.py"} and "/run/miao/open" in copyhome.asking()
