"""Tier 1: the record of an install that went on beside a piece of work, because somebody said yes (--although-held NAME; PLAN.md, "card hold")."""
import subprocess

import pytest

from servertools import cardalthough

ODD = "it's \"Zoë's\" $(touch bad) `touch bad` \\n %s 100%"
WHEN = "2026-12-25T15:00:00Z"


def test_the_file_lies_in_the_projects_folder():
    assert cardalthough.path_in("/data/work") == "/data/work/server-tools/although-held.log"


def test_the_line_says_when_what_who_and_why():
    assert cardalthough.line(WHEN, "film-director 1a2b", "film", "hold 1, film, since 08:00Z until 16:00Z: the third film") == (
        "2026-12-25T15:00:00Z film-director 1a2b: film said yes: hold 1, film, since 08:00Z until 16:00Z: the third film")


def test_it_is_one_line_whatever_is_in_it():
    assert cardalthough.line(WHEN, "a\nb", "film\tcrew", "x\r\n2026-12-25T15:00:01Z y: lab said yes") == "2026-12-25T15:00:00Z a b: film crew said yes: x 2026-12-25T15:00:01Z y: lab said yes"


def by_python(projects, words):
    cardalthough.write_here(str(projects), words)


def by_shell(projects, words):
    subprocess.run(["sh", "-c", cardalthough.script(str(projects), words)], cwd=projects.parent, check=True)


@pytest.mark.parametrize("write", [by_python, by_shell])
def test_lines_are_added_whole_and_the_folder_is_made(tmp_path, write):
    projects = tmp_path / "work it's $HOME é"
    projects.mkdir()
    write(projects, f"one: {ODD}")
    write(projects, "two")
    assert (projects / "server-tools/although-held.log").read_text(encoding="utf-8") == f"one: {ODD}\ntwo\n"
    assert sorted(path.name for path in tmp_path.rglob("*")) == ["although-held.log", "server-tools", projects.name]


@pytest.mark.parametrize("write, error", [(by_python, OSError), (by_shell, subprocess.CalledProcessError)])
@pytest.mark.parametrize("in_the_way", ["server-tools", "server-tools/although-held.log/x"])
def test_what_cannot_be_written_is_an_error(tmp_path, write, error, in_the_way):
    """A file where the folder must be, or a folder where the file must be."""
    path = tmp_path / in_the_way
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    with pytest.raises(error):
        write(tmp_path, "one")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_projects_folder_that_is_not_there_is_an_error_and_is_not_made(tmp_path):
    """A slip in --projects: made here, it would be a folder like any other to the install that comes after, and the release would go into it."""
    with pytest.raises(FileNotFoundError):
        cardalthough.write_here(str(tmp_path / "wrok"), "one")
    assert list(tmp_path.iterdir()) == []
