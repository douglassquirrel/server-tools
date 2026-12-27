"""Tier 2: server-boot add --not-if-exists PATH, the reverse of --only-if-exists: a program that must not run while a file is there (the everyday page while a private drive is open: /run/miao/open; Squirrel, 25 December
2026: "Stop both"; PLAN.md, Settled 263). systemd passes over the start quietly, and it is said plainly."""
import pytest
from test_server_boot import AGAIN, CONDITION_UNMET, PAGE, UNIT, machine, page, said  # noqa: F401
from test_server_boot_cli import ADD, WHO, boot, calls  # noqa: F401

from servertools import serverboot

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


OPEN = "/run/miao/open"
NOT_STARTED = f"not started: {OPEN} is there: it does not run while the file is there; once it is gone, it starts at the machine's next start or with {AGAIN}"


def test_the_condition_is_in_the_unit_and_the_path_in_the_first_line(machine, capfd):  # noqa: F811
    assert serverboot.add(page(not_if=OPEN), True) == 0
    lines = capfd.readouterr().out.splitlines()
    unit = lines[lines.index("[Unit]") - 1:]
    assert lines[1].endswith(f'"8190"], "not_if": "{OPEN}"}}')
    assert unit[unit.index("RequiresMountsFor=/data/work") + 1] == f"ConditionPathExists=!{OPEN}"


def test_without_it_the_unit_is_as_before(machine, capfd):  # noqa: F811
    assert serverboot.add(page(), True) == 0
    assert UNIT in capfd.readouterr().out


@WAITING
def test_added_while_the_file_is_there_it_is_not_started_and_no_failure(machine, capfd):  # noqa: F811
    machine.starts_as(CONDITION_UNMET)
    assert serverboot.add(page(not_if=OPEN), False) == 0
    assert capfd.readouterr().out.splitlines()[-1] == f"server-boot: add: in-house-tools/page: {NOT_STARTED}"
    assert machine.unit().exists()


@WAITING
@pytest.mark.parametrize("verb", ["status", "start"])
def test_status_and_start_say_so_and_are_0(machine, capfd, verb):  # noqa: F811
    machine.starts_as(CONDITION_UNMET)
    serverboot.add(page(not_if=OPEN), False)
    capfd.readouterr()
    machine.shows(CONDITION_UNMET)
    assert getattr(serverboot, verb)("in-house-tools", "page") == 0
    assert said(verb, NOT_STARTED).rstrip("\n") in capfd.readouterr().out.splitlines()


def test_the_command_hands_it_over(calls):  # noqa: F811
    assert boot(*ADD, "--not-if-exists", OPEN, "--", "/opt/page") == 250
    assert (calls[0][1].not_if, calls[0][1].only_if) == (OPEN, None)


@pytest.mark.parametrize("path", ["run/miao/open", "/x/../y", "", "/run/$X"])
def test_a_path_that_is_not_whole_and_plain_is_refused(calls, capfd, path):  # noqa: F811
    assert boot(*ADD, f"--not-if-exists={path}", "--", "/opt/page") == 2
    assert capfd.readouterr().err.endswith(f"--not-if-exists {path}: give a whole path of plain characters (letters, digits, _ . + - and /), such as /run/miao/open\n") and calls == []


def test_it_is_for_add_only_and_the_help_names_it(calls, capfd):  # noqa: F811
    assert boot("status", *WHO, "--not-if-exists", "/run/x") == 2
    capfd.readouterr()
    assert boot("--help") == 0
    assert "[--only-if-exists PATH] [--not-if-exists PATH] [--dry-run] -- PROGRAM" in capfd.readouterr().out


def test_both_conditions_at_once_are_refused(calls, capfd):  # noqa: F811
    assert boot(*ADD, "--only-if-exists", "/run/a", "--not-if-exists", OPEN, "--", "/opt/page") == 2
    assert capfd.readouterr().err.endswith("--only-if-exists and --not-if-exists: give one of them, not both\n") and calls == []
