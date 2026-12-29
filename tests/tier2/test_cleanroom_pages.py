"""Tier 2: while a private drive is open, neither the everyday page nor the voice page runs (Squirrel, 25 December 2026: "Stop both"; PLAN.md, Settled 263): a program of server-boot's added with --not-if-exists /run/miao/open is
left stopped, and a page started by hand, whose file with its process number a PAGE= line of /etc/cleanroom.conf names, keeps the drive from being opened: it is named, never stopped."""
import contextlib
import os
import threading

import pytest
from test_cleanroom_checks import ROOTS, WELL, box, look, refused  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    OPENING,
    PAGE,
    active,
    calls,
    cleanroom,
    locked_last,
    not_opened,
    opened,
    ready,
)

from servertools import cleanroomopen, cleanroomsteps, typed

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
    assert look(capfd) == (0, [*WELL, "ok: pages that must not run: none (expected none)", ROOTS, "open c07 passed: 11 ok, 1 to note", "--dry-run: nothing was changed"])


def of_server_boot(box, condition):  # noqa: F811
    """The everyday page runs as a program of server-boot's, its unit added with this condition or, for None, with none; a PAGE line names its file."""
    box.write(VOICE.lstrip("/"), "812\n")
    box.program(812, "python3", "/run/x", group=f"system.slice/{PAGE}")
    box.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format(condition) if condition else "# server-boot {}\n[Service]\n")


def test_a_page_of_server_boots_that_open_leaves_stopped_is_no_hindrance(named, capfd):
    of_server_boot(named, "/run/miao/open")
    assert look(capfd)[0] == 0


ITS_NAME = ("--who", "in-house-tools", "--name", "page")
WOULD_START = ("in-house-tools/page was added without --not-if-exists /run/miao/open, so open would start it again beside the drive. For now: open with --pages-stopped, which starts no program of server-boot's again. "
               f"For good: {typed.line('server-setup', 'read-only', 'off', '--here')}; restart; {typed.line('server-boot', '--here', 'status', *ITS_NAME)} says what it was added with; {typed.line('server-boot', '--here', 'remove', *ITS_NAME)}; add it again as it was and with --not-if-exists /run/miao/open; "
               f"{typed.line('server-setup', 'read-only', 'on', '--here')}; restart")


@pytest.mark.parametrize("condition", [None, "/run/other"])
def test_one_that_open_would_start_again_is_refused_and_what_is_missing_is_named(named, capfd, condition):
    of_server_boot(named, condition)
    left, lines = look(capfd)
    assert left == 3 and wrong(WOULD_START) in lines


def test_it_is_refused_before_the_passphrase_and_goes_on_running(ready, capfd):  # noqa: F811
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    of_server_boot(ready, None)
    assert cleanroom("open", "c07") == 3
    assert "type the drive's passphrase" not in capfd.readouterr().out
    assert calls(ready) == [] and PAGE in active(ready)


@pytest.mark.parametrize("text", ["", "eight\n", "-1\n", "0\n"])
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
    assert locked_last(ready) and PAGE in active(ready) and not (ready.root / "run/miao/open").exists()


# A page whose first process has ended while the rest of it runs (gardener's Request 127): a vLLM is a group of processes, and its engine holds what was said

def of_the_group(box, number, group, session=None, state="S", name="python3"):  # noqa: F811
    """One more process, in this process group and session, and of nobody's files."""
    box.write(f"proc/{number}/comm", f"{name}\n")
    box.write(f"proc/{number}/stat", f"{number} (a (odd) name) {state} 1 {group} {session or group} 0 -1 4194560 1\n")


LEFT_OF = f"of {VOICE}, whose first process (812) has ended: end what is left of it first: sudo kill"


def test_what_is_left_of_a_page_whose_first_process_has_ended_is_refused_and_named(named, capfd):
    named.write(VOICE.lstrip("/"), "812\n")
    of_the_group(named, 813, 812)
    of_the_group(named, 814, 814, session=812, name="VLLM::Engine")
    of_the_group(named, 815, 815)
    left, lines = look(capfd)
    assert left == 3 and wrong(f"python3 (813) and VLLM::Engine (814), {LEFT_OF} 813 814") in lines


@pytest.mark.parametrize("state", ["Z", "X"])
def test_one_of_them_that_has_ended_too_and_only_waits_to_be_cleared_away_is_none(named, capfd, state):
    """(A control.)"""
    named.write(VOICE.lstrip("/"), "812\n")
    of_the_group(named, 813, 812, state=state)
    assert look(capfd)[0] == 0


@pytest.mark.parametrize("state", ["Z", "X"])
@pytest.mark.parametrize("words", ["", " open-webui serve"], ids=["a file alone", "a file and its words"])
def test_a_first_process_that_has_ended_and_was_not_waited_for_has_ended(named, capfd, state, words):
    """It is there still, with an empty command line: the words were "if it is not the page, remove the file", and then the drive was opened beside its engine."""
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}{words}\n")
    named.write(VOICE.lstrip("/"), "812\n")
    of_the_group(named, 812, 812, state=state)
    named.write("proc/812/cmdline", "")
    assert look(capfd)[0] == 0                          # nothing else of it runs
    of_the_group(named, 813, 812, name="VLLM::Engine")
    left, lines = look(capfd)
    assert left == 3 and wrong(f"VLLM::Engine (813), {LEFT_OF} 813") in lines


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_first_process_that_ends_during_the_look_has_ended(named, capfd):
    """Its folder was there, and what it held is there no more: the words were to remove the file."""
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE} open-webui serve\n")
    named.write(VOICE.lstrip("/"), "812\n")
    (named.root / "proc/812").mkdir(parents=True)
    assert look(capfd)[0] == 0


def test_a_process_that_ends_during_the_look_is_none(named, capfd):
    """(A control.) Its folder is there, and what it holds no more."""
    named.write(VOICE.lstrip("/"), "812\n")
    (named.root / "proc/813").mkdir(parents=True)
    assert look(capfd)[0] == 0


@pytest.mark.parametrize("fault", ["cannot be read", "is not as the kernel writes it"])
def test_where_it_cannot_be_told_whether_something_is_left_the_drive_is_not_opened(named, capfd, fault):
    named.write(VOICE.lstrip("/"), "812\n")
    of_the_group(named, 813, 815)
    if fault == "cannot be read":
        (named.root / "proc/813/stat").unlink()
        (named.root / "proc/813/stat").mkdir()
    else:
        named.write("proc/813/stat", "odd\n")
    left, lines = look(capfd)
    assert left == 3 and wrong(f"the page of {VOICE}: its first process (812) has ended, and whether something is left of it cannot be told (/proc/813/stat {fault}): look again") in lines


def test_what_is_left_is_found_too_once_no_other_page_can_start(ready, capfd, monkeypatch):  # noqa: F811
    """Its first process ends between the two looks."""
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    mark = cleanroomopen._Opening._mark

    def late(opening):
        of_the_group(ready, 813, 812)
        ready.write(VOICE.lstrip("/"), "812\n")
        mark(opening)
    monkeypatch.setattr(cleanroomopen._Opening, "_mark", late)
    assert cleanroom("open", "c07") == 3
    assert f"a page that must not run while a private drive is open runs: python3 (813), {LEFT_OF} 813; c07 is locked" in capfd.readouterr().err


# Put back when the opening is undone (gardener's Request 38): systemd passes over the start of a page whose condition says no, with exit 0, so /run/miao/open goes before any program is started again

OTHER = "server-boot-in-house-tools.other.service"


@pytest.fixture
def everyday(ready):  # noqa: F811
    """The everyday page as it will really be, running, and one more program that runs."""
    ready.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/miao/open"))
    ready.write(f"etc/systemd/system/{OTHER}", "[Service]\nStandardOutput=append:/data/work/in-house-tools/boot/other.log\n")
    with open(ready.folder / "active", "a", encoding="utf-8") as running:
        running.write(f"{OTHER}\n")
    return ready


def a_page_comes_late(box, monkeypatch):  # noqa: F811
    """A page started by hand begins after the first look, in the moment before the mark."""
    box.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE}\n")
    mark = cleanroomopen._Opening._mark

    def late(opening):
        box.program(812, "python3", "/run/x")
        box.write(VOICE.lstrip("/"), "812\n")
        mark(opening)
    monkeypatch.setattr(cleanroomopen._Opening, "_mark", late)


LATE = f"cleanroom: a page that must not run while a private drive is open runs: python3 (812), of {VOICE}: end it first"
AS_IT_WAS = "; c07 is locked, and all is as it was\n"


def test_after_a_late_page_the_everyday_page_runs_again(everyday, capfd, monkeypatch):
    a_page_comes_late(everyday, monkeypatch)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == LATE + AS_IT_WAS
    assert {PAGE, OTHER} <= set(active(everyday)) and not (everyday.root / "run/miao/open").exists()


def test_stopped_by_hand_while_programs_are_started_again_their_output_is_put_back(everyday, capfd, monkeypatch):
    """It goes to the drive by then: they could not start after the restart. How such an opening ends: test_cleanroom_open_undone_late.py."""
    run, stopped = cleanroomsteps.run, []

    def by_hand(*argv):
        run(*argv)
        if argv == ("systemctl", "start", OTHER) and not stopped:
            stopped.append(True)
            raise KeyboardInterrupt
    monkeypatch.setattr(cleanroomsteps, "run", by_hand)
    assert cleanroom("open", "c07") == 4
    assert stopped and calls(everyday)[-1] == "cryptsetup close c07" and not list(everyday.root.glob("etc/systemd/system/*.d/90-cleanroom.conf"))


@pytest.mark.parametrize("passed_over", [True, False])
def test_a_program_that_does_not_run_again_is_named_and_all_is_as_it_was_is_not_said(everyday, capfd, monkeypatch, passed_over):
    a_page_comes_late(everyday, monkeypatch)
    if passed_over:                  # exit 0, but not started
        everyday.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/other"))
        everyday.write("run/other", "")
        why = "in-house-tools/page does not run again"
    else:
        (everyday.folder / "fails").write_text(f"systemctl start {PAGE}\n", encoding="utf-8")
        why = "in-house-tools/page does not run again: systemctl: for the test"
    assert cleanroom("open", "c07") == 4
    assert capfd.readouterr().err == f"{LATE}; and not all could be put back ({why}): restart the machine before anything else\n"
    assert OTHER in active(everyday) and PAGE not in active(everyday) and locked_last(everyday)


# A program that open starts again and that does not run (Request 46)

def test_a_program_that_ends_at_once_is_named_and_the_drive_stays_open(everyday, capfd, monkeypatch):
    def ends(_seconds):
        left = [unit for unit in active(everyday) if unit != OTHER]
        (everyday.folder / "active").write_text("".join(f"{unit}\n" for unit in left), encoding="utf-8")
    monkeypatch.setattr(cleanroomsteps, "sleep", ends, raising=False)
    lines, err = opened(capfd, left=1)
    assert err == "cleanroom: in-house-tools/other does not run again\n"
    assert not any("started again" in line for line in lines) and lines[-1].startswith("c07 is open at ")


@pytest.mark.parametrize("kept", [None, "only_if"])
def test_a_program_that_systemd_is_about_to_try_again_is_said_to_come_beside_the_drive(everyday, capfd, monkeypatch, kept):
    """Its first try beside the drive failed, and the next one, five seconds later, may stay up: tried on a real machine, 25 December 2026."""
    if kept:
        everyday.write(f"etc/systemd/system/{OTHER}", EVERYDAY.format("/run/miao/open").replace("not_if", kept).replace("Exists=!", "Exists="))

    def ends(_seconds):
        left = [unit for unit in active(everyday) if unit != OTHER]
        (everyday.folder / "active").write_text("".join(f"{unit}\n" for unit in left), encoding="utf-8")
        (everyday.folder / "activating").write_text(f"{OTHER}\n", encoding="utf-8")
    monkeypatch.setattr(cleanroomsteps, "sleep", ends, raising=False)
    lines, err = opened(capfd, left=1)
    assert err == "cleanroom: in-house-tools/other ended, and is started again in a few seconds\n"
    beside = "beside the drive, as added with no condition on one (--only-if-exists or --not-if-exists /run/miao/open): in-house-tools/other"
    assert (beside in lines) is (kept is None)


def test_a_program_that_systemd_passes_over_is_named_too(everyday, capfd):
    everyday.write(f"etc/systemd/system/{OTHER}", "[Unit]\nConditionPathExists=!/run/other\n")
    everyday.write("run/other", "")
    _, err = opened(capfd, left=1)
    assert err == "cleanroom: in-house-tools/other does not run again\n"


# The words after the file: what the page's command line holds, so that another program that was given the number of a page long gone is not taken for it

@pytest.mark.parametrize("command, left", [("/opt/env/bin/python3\0/opt/env/bin/open-webui\0serve\0--port\08082\0", 3), ("/usr/bin/python3\0/opt/open-webui-backup\0", 3), ("", 3)])
def test_with_words_a_process_that_holds_them_all_is_the_page_and_another_is_not_taken_for_none(named, capfd, command, left):
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE} open-webui serve\n")
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/x")
    named.write("proc/812/cmdline", command)
    assert look(capfd)[0] == left


def test_the_page_is_found_already_while_its_starter_has_written_the_number_and_is_not_open_webui_yet(named, capfd):
    """`webui run` writes its number while its command line is still its own, and only then becomes Open WebUI: the one word `webui` stands in both."""
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE} webui\n")
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/x")
    for command in ("/usr/bin/python3\0/data/work/tools/model-manager-tools/current/webui\0run\0", "/opt/env/bin/python3\0/opt/env/bin/open-webui\0serve\0--port\08082\0"):
        named.write("proc/812/cmdline", command)
        assert look(capfd)[0] == 3


# Whose words do not match: said, not taken for none (gardener's Request 54, point 5): the line itself may have a wrong word

def test_a_process_that_is_there_with_other_words_is_said(named, capfd):
    named.write("etc/cleanroom.conf", f"{CONF}PAGE={VOICE} open-webui serve\n")
    named.write(VOICE.lstrip("/"), "812\n")
    named.program(812, "python3", "/run/x")
    named.write("proc/812/cmdline", "/usr/bin/python3\0/opt/openwebui\0serve\0")
    left, lines = look(capfd)
    assert left == 3 and wrong(f"{VOICE} names python3 (812), whose command line lacks open-webui: end it if it is the page, and correct the line; if it is not, remove the file") in lines


# A page named by its unit, WHO/NAME (Request 46, gardener's second reading): it need not leave a file, nor run just now

@pytest.fixture
def by_unit(ready):  # noqa: F811
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE=in-house-tools/page\n")
    ready.write(f"etc/systemd/system/{PAGE}", "# server-boot {}\n[Service]\n")
    return ready


@pytest.mark.parametrize("runs", [True, False])
def test_its_unit_without_the_condition_is_refused_whether_it_runs_or_not(by_unit, capfd, runs):
    if not runs:
        (by_unit.folder / "active").write_text("", encoding="utf-8")
    left, lines = look(capfd)
    assert left == 3 and wrong(WOULD_START) in lines


def test_its_unit_with_the_condition_is_right_and_left_stopped(by_unit, capfd):
    by_unit.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/miao/open"))
    lines, err = opened(capfd)
    assert err == "" and LEFT in lines and PAGE not in active(by_unit)


def test_a_unit_that_is_not_there_is_right_and_said(by_unit, capfd):
    (by_unit.root / f"etc/systemd/system/{PAGE}").unlink()
    left, lines = look(capfd)
    assert left == 0 and "ok: pages that must not run: none; there is no program in-house-tools/page here (expected none)" in lines


def test_with_pages_stopped_nothing_is_started_again_so_it_is_no_hindrance(by_unit, capfd):
    lines, err = opened(capfd, more=("--pages-stopped",))
    assert err == "" and "left stopped, as told: in-house-tools/page" in " ".join(lines) and PAGE not in active(by_unit)


def test_with_pages_stopped_a_page_found_by_its_file_is_no_hindrance_either(named, capfd):
    of_server_boot(named, None)
    assert look(capfd, "--pages-stopped")[0] == 0


def test_a_program_between_two_tries_of_systemd_is_stopped_too(by_unit, capfd):
    """Restart=always: for five seconds it does not run, and then it would, beside the drive."""
    (by_unit.folder / "active").write_text("auditd\n", encoding="utf-8")
    (by_unit.folder / "activating").write_text(f"{PAGE}\n", encoding="utf-8")
    opened(capfd, more=("--pages-stopped",))
    assert f"systemctl stop {PAGE}" in calls(by_unit)


def test_a_page_of_server_boots_that_runs_after_all_was_stopped_keeps_the_drive_shut(ready, capfd, monkeypatch):  # noqa: F811
    ready.write("etc/cleanroom.conf", f"{CONF}PAGE=in-house-tools/page\n")
    ready.write(f"etc/systemd/system/{PAGE}", EVERYDAY.format("/run/miao/open"))
    monkeypatch.setattr(cleanroomsteps, "stop_programs", lambda units: None)
    assert cleanroom("open", "c07") == 3
    assert "a page that must not run while a private drive is open runs: in-house-tools/page" in capfd.readouterr().err


# What an account puts in the file's place (finding 15 of the table of what runs as root): root would wait at a pipe for ever, and read whatever a link leads to

NOT_PLAIN = f"{VOICE} cannot be read: it is not a plain file"


def test_a_pipe_in_the_files_place_is_not_waited_at(named, capfd):
    path = named.root / VOICE.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(path)

    def writes():          # it waits for a reader, and lets one that waits go on: else the test itself would stand still without the mend. A reader that looks what it is and goes breaks the pipe
        with contextlib.suppress(BrokenPipeError):
            path.write_text("4711\n", encoding="utf-8")
    writer = threading.Thread(target=writes)
    writer.start()
    try:
        left, lines = look(capfd)
    finally:
        reader = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        writer.join()
        os.close(reader)
    assert left == 3 and wrong(NOT_PLAIN) in lines


def test_a_link_in_the_files_place_is_not_followed(named, capfd):
    named.write("etc/number", "4711\n")
    path = named.root / VOICE.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(named.root / "etc/number")
    left, lines = look(capfd)
    assert left == 3 and wrong(NOT_PLAIN) in lines
