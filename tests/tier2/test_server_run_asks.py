"""Tier 2: `server-run` asks for a private drive like every other call (gardener, 27 December 2026, 17:19Z and 17:26Z; product-manager's yes, 17:25Z; PLAN.md, Settled 328). Programs of five claws run it, and their words are not the person's own. `--beside-a-drive`, typed by a person, leaves the
question out; its shell stands in the work disk all the same, so that `cleanroom open` sees who goes on. The command itself runs in the login's own shell and folder, as it did. The drive is invented: a mark in a folder of the test's own; the stand-in ssh runs each command in a real shell."""
import os
import shlex

import pytest
from conftest import STUBS
from test_server_copy_beside_a_drive import beside, marks, stood, work  # noqa: F401

from servertools import serverrun, serverrunargs, servers


def server_run(site, *args):
    return serverrun.main(["--settings", str(site.settings), "--server", "gex", *[str(arg) for arg in args]])


@pytest.fixture
def private(site, marks):  # noqa: F811
    (marks / "open").write_text("c07\n", encoding="utf-8")
    return site


@pytest.fixture
def script(tmp_path):
    path = tmp_path / "one.sh"
    path.write_text("echo hello\n", encoding="utf-8")
    return path


def each_way(script):
    return {"command": ["echo hello"], "script": ["--script", script], "args": ["--args", "echo", "hello"], "run-as": ["--run-as", "miao", "echo hello"]}


@pytest.fixture
def as_miao(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-as'}:{os.environ['PATH']}")
    monkeypatch.setenv("RUNAS_TEST_SUDO_LOG", str(tmp_path / "sudo calls"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", ["command", "script", "args", "run-as"])
def test_beside_a_private_drive_nothing_is_run(private, marks, script, as_miao, capfd, way):  # noqa: F811
    assert server_run(private, *each_way(script)[way]) == 223
    assert capfd.readouterr() == ("", beside(marks, "open"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", ["command", "script", "args", "run-as"])
def test_a_person_may_say_that_it_is_to_be_run_all_the_same_and_it_stands_in_the_work_disk(private, script, work, as_miao, capfd, monkeypatch, way):  # noqa: F811
    seen = work.parent / "seen"
    monkeypatch.setattr(serverrun.drivemarks, "STAY", serverrun.drivemarks.STAY.replace("(cd", f"pwd -P > '{seen}'\n(cd", 1))
    assert server_run(private, "--beside-a-drive", *each_way(script)[way]) == 0
    assert capfd.readouterr() == ("hello\n", "") and seen.read_text(encoding="utf-8") == f"{work.resolve()}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_so_it_does_where_there_is_no_work_disk(private, work, capfd):  # noqa: F811
    work.rmdir()
    assert server_run(private, "--beside-a-drive", "echo hello") == 0
    assert capfd.readouterr() == ("hello\n", "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_no_drive_it_is_asked_from_the_work_disk(site, stood, work):  # noqa: F811
    assert server_run(site, "true") == 0
    assert stood() == [str(work.resolve())]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("more", [[], ["--beside-a-drive"]])
def test_the_command_runs_in_the_logins_own_shell_and_folder(site, marks, tmp_path, capfd, monkeypatch, more):  # noqa: F811
    """What people type is written for bash, and `sh` on Ubuntu is not that."""
    own = tmp_path / "own shell"
    own.write_text("#!/bin/sh\necho \"own shell: $1 $2 in $(pwd -P)\"\n", encoding="utf-8")
    own.chmod(0o755)
    monkeypatch.setenv("SHELL", str(own))
    monkeypatch.chdir(tmp_path)
    assert server_run(site, *more, "[[ it's = \"a b\" ]] && echo $HOME") == 0
    assert capfd.readouterr().out == f"own shell: -c [[ it's = \"a b\" ]] && echo $HOME in {tmp_path.resolve()}\n"


def test_as_another_account_it_is_sh_as_before(site, marks, as_miao, capfd, monkeypatch):  # noqa: F811
    """A service account's own shell lets nobody in."""
    monkeypatch.setenv("SHELL", "/usr/sbin/nologin")
    assert server_run(site, "--run-as", "miao", "echo hello") == 0
    assert capfd.readouterr() == ("hello\n", "")


@pytest.mark.parametrize("command, code", [("exit 7", 7), ("kill -KILL $$", 137)])
def test_the_exit_code_is_the_commands(site, marks, command, code):  # noqa: F811
    assert server_run(site, command) == code


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_says_that_it_would_ask_and_shows_the_command_without_the_question(site, capfd):
    assert server_run(site, "--dry-run", "echo it's") == 0
    lines = capfd.readouterr().out.splitlines()
    assert shlex.split(lines[0])[-1] == "echo it's" and drive_line(lines) == "would first ask there whether a private drive is open, and run nothing beside one (exit 223)"
    assert server_run(site, "--dry-run", "--beside-a-drive", "echo it's") == 0
    lines = capfd.readouterr().out.splitlines()
    assert shlex.split(lines[0])[-1] == "echo it's" and drive_line(lines) == "would not ask whether a private drive is open there"
    assert site.ssh_calls() == []


def drive_line(lines):
    return next(line for line in lines if "private drive" in line)


@pytest.mark.parametrize("flag", ["--beside", "--beside-a-driv", "--beside-a-drive=yes"])
def test_the_flag_is_typed_whole(site, capfd, flag):
    assert server_run(site, flag, "echo hello") == 120
    assert f"unknown flag {flag}" in capfd.readouterr().err and site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_help_names_the_flag_and_the_code():
    words = " ".join(serverrunargs.usage().split())
    assert "--beside-a-drive run it though a private drive may be open on the server" in words and f"{servers.NOT_FIRST} a private drive is open on the server" in words


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_the_work_disk_cannot_be_entered_the_way_to_look_is_named(site, marks, work, capfd):  # noqa: F811
    """server-run was that way, and is refused then too."""
    work.chmod(0)
    code = server_run(site, "echo hello")
    work.chmod(0o755)
    assert (code, capfd.readouterr()) == (223, ("", f"{work} cannot be entered (to see why: server-run --beside-a-drive NAME 'ls -ld {work}'), so a private drive that is opened meanwhile would not wait for this: nothing is done\n"))
