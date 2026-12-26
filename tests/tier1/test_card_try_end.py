"""Tier 1: what card-try's part on the server knows of a command without the card whose runner is gone, and what the lines say that a person types there (gardener's reading of 0eef736, 26 December 2026, mends 3 and 4; PLAN.md, Settled 307): a
process is ended only where it is known to be the command's, never by a number alone. The processes are real, short ones of the test's own."""
import json
import os
import subprocess
import time

import pytest
from test_card_try_there import ask, folder, gather, look, there  # noqa: F401

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOBODY = 999999          # a number that no process has


@pytest.fixture
def group():
    """Starts a command in a group of its own, as the runner does; whatever of it is left goes with the test."""
    begun = []

    def start(*command):
        begun.append(subprocess.Popen(command, start_new_session=True, stdout=subprocess.PIPE, text=True))
        return begun[-1]
    yield start
    for one in begun:
        try:
            os.killpg(one.pid, 9)
        except (ProcessLookupError, PermissionError):
            pass
        one.wait()
        one.stdout.close()


def noted(folder, runner, command, boot="boot 1"):  # noqa: F811
    (folder / "runner").write_text(f"{runner}\n{boot}\n{command}\n{boot}\n", encoding="utf-8")


def known_as(monkeypatch, identity):
    monkeypatch.setattr(there(), "_identity", lambda _number, proc="/proc": identity)


def stop(capsys, folder):  # noqa: F811
    return ask(capsys, "stop", folder=str(folder), card=None)


@WAITING
def test_what_goes_on_without_its_runner_is_named_is_seen_and_is_ended(capsys, folder, tmp_path, monkeypatch, group):  # noqa: F811
    command = group("sleep", "31")
    known_as(monkeypatch, "boot 1")
    noted(folder, NOBODY, command.pid)
    seen = gather(capsys, folder)
    assert (seen["how"], seen["left"]) == ("gone", [f"{command.pid} sleep 31"])
    assert look(capsys, tmp_path, folder=str(folder), queue=["echo", "{}"])["busy"] == "runner"
    begun = time.monotonic()
    assert stop(capsys, folder) == {"number": None, "why": None}
    assert command.wait(5) == -15 and time.monotonic() - begun < 8          # a runner that is known to be gone is not waited for
    assert gather(capsys, folder)["left"] == []


@WAITING
@pytest.mark.parametrize("now", ["boot 2", "other 1"])
def test_another_program_with_the_runners_number_or_the_commands_is_never_ended(capsys, folder, monkeypatch, group, now):  # noqa: F811
    """After a restart of the server, or once the numbers have gone round."""
    other = group("sleep", "32")
    known_as(monkeypatch, now)
    noted(folder, other.pid, other.pid)
    assert gather(capsys, folder)["left"] == []
    assert stop(capsys, folder) == {"number": None, "why": None}
    assert other.poll() is None


@WAITING
def test_what_is_left_of_a_group_whose_first_program_has_ended_is_named_and_not_ended(capsys, folder, monkeypatch, group):  # noqa: F811
    """It may be another's by now: a person looks."""
    first = group("sh", "-c", "sleep 33 > /dev/null & echo $!")
    second = int(first.stdout.readline())
    first.wait()
    monkeypatch.setattr(there(), "_identity", lambda number, proc="/proc": "" if number == first.pid else "boot 1")
    noted(folder, NOBODY, first.pid)
    assert gather(capsys, folder)["left"] == [f"{second} sleep 33"]
    assert stop(capsys, folder)["why"] == f"{second} sleep 33 may be of the command, whose first program has ended: look at it, and end it by its number"
    os.kill(second, 0)


@WAITING
def test_a_runner_that_noted_no_command_has_left_nothing(capsys, folder):  # noqa: F811
    (folder / "runner").write_text(f"{NOBODY}\n\n", encoding="utf-8")
    assert gather(capsys, folder)["left"] == []


# What a person types there

def typed(folder, what, marks=()):  # noqa: F811
    return there().main([json.dumps({"do": what, "folder": str(folder), "marks": list(marks), "card": None})])


@WAITING
def test_the_line_that_ends_a_command_says_what_it_did(capsys, folder, monkeypatch, group):  # noqa: F811
    command = group("sleep", "34")
    known_as(monkeypatch, "boot 1")
    noted(folder, NOBODY, command.pid)
    assert typed(folder, "end") == 0 and capsys.readouterr().out == "card-try: nothing of the command runs here any more\n"
    assert command.wait(5) == -15


@WAITING
@pytest.mark.parametrize("what", ["end", "open"])
def test_beside_a_private_drive_the_lines_do_nothing(capsys, folder, tmp_path, monkeypatch, group, what):  # noqa: F811
    command = group("sleep", "35")
    known_as(monkeypatch, "boot 1")
    noted(folder, NOBODY, command.pid)
    (tmp_path / "opened").write_text("", encoding="utf-8")
    assert typed(folder, what, marks=[str(tmp_path / "opened")]) == 1
    assert capsys.readouterr().out == f"card-try: a private drive ({tmp_path}/opened is there, or cannot be looked at): nothing is done beside it\n" and command.poll() is None


@WAITING
def test_what_has_a_folder_open_is_told_by_where_a_process_works_and_what_it_has_open(folder, tmp_path, group):  # noqa: F811
    proc, near = tmp_path / "proc", group("sleep", "36")
    for number, links in ((near.pid, {"cwd": folder / "files"}), (7, {"cwd": "/", "fd/3": f"{folder}/files/out/a.png (deleted)"}), (8, {"cwd": "/", "exe": "/bin/sh", "fd/0": f"{folder}-more/x"}), (9, {})):
        (proc / str(number) / "fd").mkdir(parents=True)
        for name, target in links.items():
            (proc / str(number) / name).symlink_to(target)
    (proc / "self").mkdir()
    assert there()._has_open(str(folder), proc=str(proc)) == ["7 (its command is not known)", f"{near.pid} sleep 36"]
    assert there()._has_open(str(folder), proc=str(tmp_path / "none")) is None


@WAITING
@pytest.mark.parametrize("found, code, words", [([], 0, "card-try: nothing that this account may look at has {} open\n"), (["7 sleep 9", "8 x"], 1, "7 sleep 9\n8 x\n"), (None, 1, "card-try: what has {} open cannot be told on this system\n")])
def test_the_line_that_looks_names_what_has_the_folder_open(capsys, folder, monkeypatch, found, code, words):  # noqa: F811
    monkeypatch.setattr(there(), "_has_open", lambda _folder: found)
    assert typed(folder, "open") == code and capsys.readouterr().out == words.format(folder)


@WAITING
def test_a_gathering_that_fails_says_all_the_same_that_something_still_writes(capsys, folder):  # noqa: F811
    (folder / "end.json").write_text(json.dumps({"how": "ended", "exit": 0, "not_whole": "it goes on"}), encoding="utf-8")
    folder.chmod(0o500)
    try:
        assert gather(capsys, folder) == {"how": "ended", "exit": 0, "number": None, "not_gathered": f"{folder}/home: Permission denied", "not_whole": "it goes on"}
    finally:
        folder.chmod(0o755)
