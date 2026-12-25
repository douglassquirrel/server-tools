"""Tier 2: while a private drive is open, neither the everyday page nor the voice page runs (Squirrel, 25 December 2026: "Stop both"; PLAN.md, Settled 263): a program of server-boot's added with --not-if-exists /run/miao/open is
left stopped, and a page started by hand, whose file with its process number a PAGE= line of /etc/cleanroom.conf names, keeps the drive from being opened: it is named, never stopped."""
import pytest
from test_cleanroom_checks import WELL, box, look, refused  # noqa: F401
from test_cleanroom_open import OPENING, PAGE, active, calls, cleanroom, opened, ready  # noqa: F401

from servertools import cleanroomopen

VOICE = "/run/casual/voice/run/webui.pid"
CONF = "CARD=/data/work/card-queue\n"
EVERYDAY = '# server-boot {{"who": "in-house-tools", "name": "page", "user": "miao", "folder": "/f", "program": ["/p"], "not_if": "{0}"}}\n[Unit]\nConditionPathExists=!{0}\n'
LEFT = "left stopped while the drive is open: in-house-tools/page"


def wrong(words):
    return f"NOT OK: pages that must not run: {words} (expected none)"


@pytest.fixture
def named(box):  # noqa: F811
    box.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    return box


# The everyday page, a program of server-boot's

def test_a_page_that_must_not_run_with_a_drive_open_is_left_stopped_and_it_is_said(ready, capfd):  # noqa: F811
    ready.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/miao/open"))
    lines, err = opened(capfd)
    assert err == "" and LEFT in lines and not any("started again" in line for line in lines)
    assert PAGE not in active(ready) and f"systemctl start {PAGE}" not in calls(ready)


def test_a_page_with_another_condition_is_started_again(ready, capfd):  # noqa: F811
    ready.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/other"))
    lines, _ = opened(capfd)
    assert calls(ready) == OPENING and LEFT not in lines


# A page started by hand

def test_a_page_that_runs_is_refused_and_named(named, capfd):
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/casual/voice/data/webui.db")
    left, lines = look(capfd)
    assert left == 3 and wrong(f"python3 (812), of {VOICE}: end it first") in lines


@pytest.mark.parametrize("left_over", [None, "812\n"])
def test_a_file_that_is_not_there_or_left_over_by_a_page_that_ended_is_right(named, capfd, left_over):
    if left_over:
        named.write(VOICE.lstrip("/"), left_over)
    assert look(capfd) == (0, [*WELL, "ok: pages that must not run: none (expected none)", "open c07 passed: 10 ok, 0 to note", "--dry-run: nothing was changed"])


def test_a_page_that_server_boot_started_is_no_hindrance_since_open_stops_it(named, capfd):
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/x", group="system.slice/server-boot-model-manager-tools.casual.service")
    assert look(capfd)[0] == 0


@pytest.mark.parametrize("text", ["", "eight\n", "-1\n"])
def test_a_file_with_no_process_number_is_not_taken_for_no_page(named, capfd, text):
    named.write(VOICE.lstrip("/"), text)
    left, lines = look(capfd)
    assert left == 3 and wrong(f"{VOICE} holds no process number") in lines


def test_a_file_that_cannot_be_read_is_not_taken_for_no_page(named, capfd):
    (named.root / VOICE.lstrip("/")).mkdir(parents=True)
    left, lines = look(capfd)
    assert left == 3 and wrong(f"{VOICE} cannot be read: Is a directory") in lines


@pytest.mark.parametrize("value", ["run/x.pid", "/run/../x", "/", ""])
def test_a_line_that_is_no_whole_path_is_refused(named, capfd, value):
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={value}\n")
    refused(capfd, f"/etc/cleanroom.conf: line 2: PAGE: {value} is not a whole path", "open", "c07", "--dry-run")


def test_a_page_that_began_after_the_look_is_found_once_no_other_can_start_and_all_is_put_back(ready, capfd, monkeypatch):  # noqa: F811
    """The pages' own commands refuse from the moment that /run/miao/open is there: so the last look comes after it."""
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    mark = cleanroomopen._Opening._mark

    def late(opening):
        ready.program(812, "python3", "/run/x")
        ready.write(VOICE.lstrip("/"), "812\n")
        mark(opening)
    monkeypatch.setattr(cleanroomopen._Opening, "_mark", late)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == f"cleanroom: a page that must not run while a private drive is open runs: python3 (812), of {VOICE}: end it first; c07 is locked, and all is as it was\n"
    assert calls(ready)[-1] == "cryptsetup close c07" and PAGE in active(ready) and not (ready.root / "run/miao/open").exists()


# The words after the file: what the page's command line holds, so that another program that was given the number of a page long gone is not taken for it

@pytest.mark.parametrize("command, left", [("/opt/env/bin/python3\0/opt/env/bin/open-webui\0serve\0--port\08082\0", 3), ("/usr/bin/python3\0/opt/open-webui-backup\0", 0), ("", 0)])
def test_with_words_only_a_process_whose_command_line_holds_them_all_is_the_page(named, capfd, command, left):
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE} open-webui serve\n")
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/x")
    named.write("proc/812/cmdline", command)
    assert look(capfd)[0] == left
