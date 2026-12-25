"""The record of an install that went on beside a piece of work (`card hold`) because somebody said yes: --although-held NAME. PLAN.md, "card hold". It lies in the projects folder, not in card's: both install commands know
that folder, also where the card is older, damaged or not to be found."""

import shlex
from pathlib import Path

from servertools.cardhold import one_line

FILE = "server-tools/although-held.log"


def path_in(projects):
    """The record's file, for this projects folder (a string)."""
    return f"{projects}/{FILE}"


def line(when, what, name, why):
    """The record's line for one install: '2026-12-25T15:00:00Z film-director 1a2b3c4d5e6f: film said yes: hold 1, film, since ...'. One line, whatever is in what, name or why."""
    return f"{when} {one_line(what)}: {one_line(name)} said yes: {one_line(why)}"


def write_here(projects, words):
    """Add a line to the record on this machine, and make its folder in the projects folder if it is not there; an OSError if it cannot be written, or if there is no projects folder."""
    p = Path(path_in(projects))
    p.parent.mkdir(exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(words + "\n")


def script(projects, words):
    """The shell lines that do the same on a server, for `sh -c`; they end with an exit that is not 0 if the line could not be written."""
    full_path = path_in(projects)
    dir_path = str(Path(full_path).parent)
    q_dir = shlex.quote(dir_path)
    q_file = shlex.quote(full_path)
    q_words = shlex.quote(words)
    return f"mkdir -p {q_dir} && printf '%s\\n' {q_words} >> {q_file}"
