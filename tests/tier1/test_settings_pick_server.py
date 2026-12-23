"""Tier 1: servers.pick_server, the one "which server?" of every command that reaches a server (PLAN.md, "One chooser and
two mends"; Squirrel, 22 December 2026: "make a note of the shared function, we should do that for sure")."""
import pytest

from servertools import servers

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")


class Refused(Exception):
    """A command's own failure, as each command has it: a message and an exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message, self.code = message, code


def settings(*names, default=None):
    return {"path": "/a b/servers.conf", "servers": {name: {} for name in names}, "default": default}


def refusal(of, program="server-up", code=140):
    with pytest.raises(Refused) as caught:
        servers.pick_server(of, None, program, Refused, code)
    return caught.value.message, caught.value.code


@pytest.mark.parametrize("of, given, name", [
    (settings("ning", "vmiao", default="ning"), "vmiao", "vmiao"),
    (settings("ning", "vmiao"), "vmiao", "vmiao"),
    (settings("vmiao"), None, "vmiao"),
    (settings("ning", "vmiao", default="ning"), None, "ning"),
    (settings("ning"), "desk", "desk"),     # not in the file: check_server refuses it after, as now
])
def test_the_server_is_the_one_named_else_the_only_one_else_the_default(of, given, name):
    assert servers.pick_server(of, given, "server-up", Refused, 140) == name


def test_several_servers_and_none_named_is_the_commands_own_refusal():
    assert refusal(settings("vmiao", "ning", "desk"), "card-view", 160) == (
        "card-view: the settings file has more than one server: name one with --server (desk, ning, vmiao)", 160)


def test_a_file_with_no_server_is_the_commands_own_refusal():
    assert refusal(settings()) == ("server-up: /a b/servers.conf names no server", 140)
