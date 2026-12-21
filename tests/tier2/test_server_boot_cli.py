"""Tier 2: the flags of server-boot (PLAN.md, Settled 155), handed to serverboot."""
import subprocess

import pytest
from conftest import STUBS

from servertools import serverboot, serverbootcli

WHO = ["--who", "in-house-tools", "--name", "page"]
ADD = ["add", *WHO, "--user", "nobody"]
NAME = "give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"


@pytest.fixture
def calls(monkeypatch):
    found = []
    for name in ("add", "list_all", "status", "stop", "start", "restart", "log", "remove"):
        monkeypatch.setattr(serverboot, name, lambda *args, name=name: found.append((name, *args)) or 250, raising=False)
    return found


def boot(*args):
    return serverbootcli.main(["--here", *args])


def test_add_is_handed_over_whole(calls):
    assert boot(*ADD, "--folder", "/opt/a b", "--env", "A=1", "--env", "B_2=x=y", "--stop-wait", "2m", "--dry-run", "--", "/opt/page", "--here", "a b", "") == 250
    assert calls == [("add", serverboot.Program("in-house-tools", "page", "nobody", "/opt/a b", ["A=1", "B_2=x=y"], 120, ["/opt/page", "--here", "a b", ""]), True)]


def test_add_with_what_is_not_given(calls):
    assert boot(*ADD, "--", "/opt/page") == 250
    assert calls == [("add", serverboot.Program("in-house-tools", "page", "nobody", "/data/work/in-house-tools", [], 30, ["/opt/page"]), False)]


def test_a_double_dash_of_the_programs_own_stays(calls):
    assert boot(*ADD, "--", "/opt/page", "--", "x") == 250
    assert calls[0][1].argv == ["/opt/page", "--", "x"]


def test_each_other_verb_is_handed_over(calls):
    for verb in ("status", "stop", "start", "restart", "remove", "log"):
        assert boot(verb, *WHO) == 250
    assert [boot("list"), boot("list", "--who", "film"), boot("remove", *WHO, "--dry-run"), boot("log", *WHO, "--lines", "300")] == [250] * 4
    both = ("in-house-tools", "page")
    assert calls == [("status", *both), ("stop", *both), ("start", *both), ("restart", *both), ("remove", *both, False), ("log", *both, 20),
                     ("list_all", None), ("list_all", "film"), ("remove", *both, True), ("log", *both, 300)]


def test_without_here_it_is_refused(calls, capfd):
    assert serverbootcli.main(["list"]) == 2
    assert capfd.readouterr() == ("", "server-boot: it runs at the machine itself: give --here there, before the verb\n")
    assert calls == []


def test_the_programs_own_here_is_not_ours(calls, capfd):
    assert serverbootcli.main([*ADD, "--", "/opt/page", "--here"]) == 2
    assert capfd.readouterr().err == "server-boot: it runs at the machine itself: give --here there, before the verb\n"
    assert calls == []


@pytest.mark.parametrize("args, why", [
    (["status", "--who", "In", "--name", "page"], f"--who In: {NAME}"),
    (["list", "--who", ""], f"--who : {NAME}"),
    ([*ADD, "--stop-wait", "30s\n", "--", "/opt/page"], "--stop-wait 30s\n is not a duration: give one such as 90s, 45m or 2h"),
    ([*ADD, "--stop-wait", "9" * 400 + "s", "--", "/opt/page"], f"--stop-wait {'9' * 400}s is over 10m, the longest a program is given to end"),
    (["list", "--who", "a/b"], f"--who a/b: {NAME}"),
    (["stop", "--who", "a", "--name", "page.service"], f"--name page.service: {NAME}"),
    (["stop", "--who", "a", "--name", "page\n"], f"--name page\n: {NAME}"),
    ([*ADD], "add needs the program to run, after --"),
    ([*ADD, "--", "python3", "x.py"], "the program python3: give its whole path, such as /usr/bin/python3"),
    ([*ADD, "--", "/opt/$HOME/x"], "the program /opt/$HOME/x: its path may hold no $, % or \\, no quote and no control character"),
    ([*ADD, "--", "/opt/a\nb"], "the program /opt/a\nb: its path may hold no $, % or \\, no quote and no control character"),
    ([*ADD, "--folder", "work", "--", "/opt/page"], "--folder work: give a whole path, with no control character in it"),
    ([*ADD, "--folder", "/a\nUser=root", "--", "/opt/page"], "--folder /a\nUser=root: give a whole path, with no control character in it"),
    ([*ADD, "--env", "A", "--", "/opt/page"], "--env A: give KEY=VALUE, the key of letters, digits and _, not beginning with a digit"),
    ([*ADD, "--env", "1A=x", "--", "/opt/page"], "--env 1A=x: give KEY=VALUE, the key of letters, digits and _, not beginning with a digit"),
    ([*ADD, "--stop-wait", "soon", "--", "/opt/page"], "--stop-wait soon is not a duration: give one such as 90s, 45m or 2h"),
    ([*ADD, "--stop-wait", "0.4s", "--", "/opt/page"], "--stop-wait 0.4s: give a whole number of seconds, 1 or more"),
    ([*ADD, "--stop-wait", "11m", "--", "/opt/page"], "--stop-wait 11m is over 10m, the longest a program is given to end"),
    (["log", *WHO, "--lines", "0"], "--lines 0: give a whole number of lines, 1 or more"),
    (["log", *WHO, "--lines", "²"], "--lines ²: give a whole number of lines, 1 or more"),
])
def test_what_is_wrong_is_refused(calls, capfd, args, why):
    assert boot(*args) == 2
    assert capfd.readouterr() == ("", f"server-boot: {why}\n")
    assert calls == []


@pytest.mark.parametrize("args", [[*ADD[:-2], "--", "/opt/page"], ["status", "--who", "a"], ["stop", "--name", "a"], [], ["status", *WHO, "--dry"],
                                  ["remove", *WHO, "--dry"], ["log", *WHO, "--line", "3"], [*ADD, "--fold", "/opt", "--", "/opt/page"]])
def test_a_flag_missing_or_shortened_is_refused(calls, args):
    assert boot(*args) == 2
    assert calls == []


def test_an_argument_that_is_no_text_is_refused(calls, capfd):
    assert boot(*ADD, "--", "/opt/page", "a\udcff") == 2
    assert capfd.readouterr() == ("", "server-boot: an argument is not text (UTF-8)\n")
    assert calls == []


def test_the_program_says_its_help():
    done = subprocess.run([str(STUBS.parent.parent / "server-boot"), "--help"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "")
    for words in ("server-boot --here add --who WHO --name NAME --user USER [--folder DIR] [--env KEY=VALUE]... [--stop-wait TIME]",
                  "server-boot --here list [--who WHO]", "server-boot --here status --who WHO --name NAME",
                  "server-boot --here stop|start|restart --who WHO --name NAME", "server-boot --here log --who WHO --name NAME [--lines N]",
                  "server-boot --here remove --who WHO --name NAME [--dry-run]",
                  "  247  add, stop, start, restart, remove: refused: nothing was changed\n", "  248  the change or the read failed, as it says\n",
                  "  249  no program of that name\n", "  250  it is not running, or does not start with the machine\n"):
        assert words in done.stdout


# --log-group GROUP and --only-if-exists PATH for add (Settled 191; fix (d) and (f)). Waiting for Miao (task 169).

import os

waiting_for_miao = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")


@waiting_for_miao
def test_the_log_group_and_the_condition_are_handed_over_in_the_program(calls):
    assert boot(*ADD, "--log-group", "miao-logs", "--only-if-exists", "/run/miao/open", "--", "/opt/page") == 250
    program = calls[0][1]
    assert (program.log_group, program.only_if, program.argv) == ("miao-logs", "/run/miao/open", ["/opt/page"])


@waiting_for_miao
def test_without_them_the_program_has_neither(calls):
    assert boot(*ADD, "--", "/opt/page") == 250
    assert (calls[0][1].log_group, calls[0][1].only_if) == (None, None)


@waiting_for_miao
@pytest.mark.parametrize("name", ["A B", "", "miao;ls", "$X", "-x"])
def test_a_log_group_that_is_not_a_name_is_refused_with_2(calls, capfd, name):
    assert boot(*ADD, f"--log-group={name}", "--", "/opt/page") == 2
    assert capfd.readouterr().err.endswith(f"--log-group {name}: give a group name (a-z, 0-9, _ and -)\n") and calls == []


@waiting_for_miao
@pytest.mark.parametrize("path", ["run/miao/open", "/run/mi ao", "/x/../y", "/", "//x", "", "/run/$X", "/run/x/"])
def test_an_only_if_exists_that_is_not_a_whole_plain_path_is_refused_with_2(calls, capfd, path):
    assert boot(*ADD, f"--only-if-exists={path}", "--", "/opt/page") == 2
    assert capfd.readouterr().err.endswith(f"--only-if-exists {path}: give a whole path of plain characters (letters, digits, _ . + - and /), such as /run/miao/open\n")
    assert calls == []


@waiting_for_miao
def test_the_two_flags_are_for_add_only(calls, capfd):
    assert boot("status", *WHO, "--only-if-exists", "/run/x") == 2
    assert "unrecognized arguments" in capfd.readouterr().err


@waiting_for_miao
def test_help_names_the_two_flags(capfd):
    assert boot("--help") == 0
    assert "[--sandbox SET] [--log-group GROUP] [--only-if-exists PATH] [--dry-run] -- PROGRAM [ARG...]" in capfd.readouterr().out
