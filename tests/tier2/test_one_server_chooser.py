"""Tier 2: the commands that reach a server take it from the one chooser, servers.pick_server, each with its own name and
exit code, and none keeps a copy of its own (PLAN.md, "One chooser and two mends"). Each command's words when several
servers are there and none is named are pinned in its own test file."""
import importlib
import io
import pathlib

import pytest

from servertools import servers

# the module of each command, the command, its exit code for a wrong settings file, arguments that reach the server
COMMANDS = {
    "cardpause": ("card-pause", 140, []),
    "cardview": ("card-view", 160, ["--port", "0", "--no-open"]),
    "servercard": ("server-card", 140, ["status"]),
    "servercopy": ("server-copy", 150, ["ls", "/data"]),
    "serverjobcli": ("server-job", 200, ["status", "--who", "film", "--name", "ctl"]),
    "serversetup": ("server-setup", 200, ["check"]),
    "serverup": ("server-up", 140, []),
    "awsserver": ("vmiao-server", 170, ["state"]),
    "nebiusserver": ("ning-server", 170, ["state"]),
}
WAITING = set(COMMANDS)     # the modules whose code is still to be written


def commands(waiting):
    mark = pytest.mark.xfail(strict=True, reason="waiting for the code")
    return [pytest.param(name, marks=mark if name in waiting else ()) for name in COMMANDS]


def run(name, capfd):
    """The command's exit code and what it wrote on stderr."""
    module, args = importlib.import_module(f"servertools.{name}"), COMMANDS[name][2]
    if name == "cardview":
        err = io.StringIO()
        return module.main(args, io.StringIO(), err, serve=lambda server: pytest.fail("it served")), err.getvalue()
    return module.main(args), capfd.readouterr().err


@pytest.mark.parametrize("name", commands(WAITING))
def test_the_command_asks_the_one_chooser_with_its_own_name_and_code(site, capfd, monkeypatch, name):
    program, code, _args = COMMANDS[name]
    asked = []

    def pick_server(settings, given, who, refused, exit_code):
        asked.append((settings["path"].name, given, who, exit_code))
        raise refused("the chooser's own words", exit_code)

    monkeypatch.setattr(servers, "pick_server", pick_server, raising=False)
    assert run(name, capfd) == (code, "the chooser's own words\n")
    assert asked == [("servers.conf", None, program, code)]
    assert site.ssh_calls() == []


@pytest.mark.parametrize("name", commands(WAITING))
def test_the_command_keeps_no_copy_of_the_chooser(name):
    text = pathlib.Path(importlib.import_module(f"servertools.{name}").__file__).read_text(encoding="utf-8")
    for word in ("more than one server", "chosen_server", "def choose_server", "def _pick_server_name"):
        assert word not in text


# server-job alone said it in other words ("the settings file has no servers"), without the file's name
@pytest.mark.parametrize("name", commands(WAITING & {"serverjobcli"}))
def test_a_settings_file_with_no_server_is_the_commands_own_refusal(site, capfd, name):
    program, code, _args = COMMANDS[name]
    site.settings.write_text("[project]\nlog = server log\nknown_hosts = known_hosts\n", encoding="utf-8")
    assert run(name, capfd) == (code, f"{program}: {site.settings} names no server\n")
    assert site.ssh_calls() == []
