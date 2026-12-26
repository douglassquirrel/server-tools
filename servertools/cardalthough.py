"""The record of an install that went on beside a piece of work (`card hold`) because somebody said yes: --although-held NAME. PLAN.md, "card hold". It lies in the projects folder, not in card's: both install commands know
that folder, also where the card is older, damaged or not to be found."""

import errno
import os
import shlex
from pathlib import Path

from servertools import rootsown
from servertools.cardhold import one_line

FILE = "server-tools/although-held.log"


def path_in(projects):
    """The record's file, for this projects folder (a string)."""
    return f"{projects}/{FILE}"


def line(when, what, name, why):
    """The record's line for one install: '2026-12-25T15:00:00Z film-director 1a2b3c4d5e6f: film said yes: hold 1, film, since ...'. One line, whatever is in what, name or why."""
    return f"{when} {one_line(what)}: {one_line(name)} said yes: {one_line(why)}"


def write_here(projects, words):
    """Add a line to the record on this machine, and make its folder in the projects folder if it is not there; an OSError if it cannot be written, if there is no projects folder, if it is a link, or if root would write where another account could put one."""
    p = Path(path_in(projects))
    why = rootsown.why_not(rootsown.of_release(str(p.parent)))
    if why:
        raise PermissionError(errno.EPERM, why)
    p.parent.mkdir(exist_ok=True)
    with open(p, "a", encoding="utf-8", opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW, 0o644)) as f:
        f.write(words + "\n")


def script(projects, words):
    """The shell lines that do the same on a server, for `sh -c`; they end with an exit that is not 0 if the line could not be written."""
    full_path = path_in(projects)
    dir_path = str(Path(full_path).parent)
    q_dir = shlex.quote(dir_path)
    q_file = shlex.quote(full_path)
    q_words = shlex.quote(words)
    return (f"{rootsown.guard(*rootsown.of_release(dir_path))}file={q_file}\n[ ! -L \"$file\" ] || {{ echo \"$file is a link: nothing is written through one\" >&2; exit 1; }}\n"
            f"mkdir -p {q_dir} && printf '%s\\n' {q_words} >> \"$file\"")
