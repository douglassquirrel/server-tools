"""Tier 2: a line that cleanroom tells a person to type is typed (PLAN.md, Settled 299; the way: typed_lines.py). Stand-ins as in
test_cleanroom_open.py, and as conftest.py gives every test_cleanroom file."""
import json

import pytest
from test_cleanroom_backup import MAIN, MARK, drives, pair  # noqa: F401
from test_cleanroom_card_gives_no_answer import silent  # noqa: F401
from test_cleanroom_checks import box, job, look  # noqa: F401
from test_cleanroom_checks import cleanroom as cleanroom_main
from test_cleanroom_close import close, private  # noqa: F401
from test_cleanroom_open import a_drive_with, opened, ready  # noqa: F401
from test_cleanroom_open_roots_alone import installed, looked  # noqa: F401
from typed_lines import after, typed


def test_the_line_that_closes_the_drive_is_typed(ready, capfd, tmp_path):  # noqa: F811
    lines = opened(capfd)[0]
    typed(after(lines[-1], "When you are done: "), tmp_path / "typed")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_that_starts_a_page_left_stopped_is_typed(ready, capfd, tmp_path):  # noqa: F811
    lines = opened(capfd, more=("--pages-stopped",))[0]
    [left] = [line for line in lines if line.startswith("left stopped")]
    typed(after(left, "to start one: ").replace("WHO", "film").replace("NAME", "page") + " -- /usr/bin/true", tmp_path / "typed")   # the words to fill in, filled in


def test_the_line_that_opens_a_backup_whose_main_drive_is_lost_is_typed(ready, capfd, tmp_path):  # noqa: F811
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    capfd.readouterr()
    assert cleanroom_main("open", "c08") == 3
    typed(after(capfd.readouterr().err, "lost or broken: ", ")"), tmp_path / "typed")


def test_the_line_that_gives_a_lost_drives_backup_a_backup_of_its_own_is_typed(ready, capfd, tmp_path):  # noqa: F811
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    capfd.readouterr()
    assert cleanroom_main("open", "c08", "--the-main-drive-is-lost") == 0
    typed(after(capfd.readouterr().out, "a backup of its own (", ")").replace("NEWCODE", "c09"), tmp_path / "typed")   # a code that a drive may have


def test_the_line_that_shows_the_cards_jobs_is_typed(box, capfd, tmp_path):  # noqa: F811
    box.write("data/work/card-queue/state.json", json.dumps({"next": 9, "jobs": [job(7, "running")], "reservation": None, "ended": []}))
    [line] = [line for line in look(capfd)[1] if line.startswith("NOT OK")]
    typed(after(line, "runs or waits: ", " says which"), tmp_path / "typed")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_that_sets_up_the_command_log_is_typed(box, capfd, tmp_path):  # noqa: F811
    (box.folder / "active").write_text("systemd-journald\n", encoding="utf-8")
    [line] = [line for line in look(capfd)[1] if line.startswith("NOT OK")]
    typed(after(line, "auditd does not run: ", " sets it up"), tmp_path / "typed")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lines_about_a_memory_disk_in_the_place_of_the_marks_are_typed(installed, capfd, tmp_path):  # noqa: F811
    marks = installed.root / "run/miao"
    marks.mkdir(parents=True, exist_ok=True)
    marks.chmod(0o775)
    [line] = [line for line in looked(capfd, "open", "c07")[1] if line.startswith("NOT OK")]
    typed(after(line, "If it is a memory disk (", ")"), tmp_path / "typed")
    typed(after(line, "take that away: ", "; "), tmp_path / "typed")


def test_the_line_that_copies_from_the_main_drive_first_is_typed(pair, capfd, tmp_path):  # noqa: F811
    drives(pair, "c08", "c07")
    (pair.root / MARK).rename(pair.root / MAIN / ".cleanroom-pair")      # the mark is on c08, which is given first
    capfd.readouterr()
    assert cleanroom_main("backup", "c08", "c07") == 3
    typed(after(capfd.readouterr().err, "the main drive goes first: ", "; "), tmp_path / "typed")


def test_the_line_that_frees_the_card_is_typed(private, capfd, silent, tmp_path):  # noqa: F811
    silent("reserve")
    [line] = [line for line in close(capfd, "--stop-now", left=1)[0] if line.endswith(" frees it")]
    typed(after(line, "24 hours at most: ", " frees it"), tmp_path / "typed")
