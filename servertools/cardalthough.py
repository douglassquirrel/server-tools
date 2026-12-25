"""The record of an install that went on beside a piece of work (`card hold`) because somebody said yes: --although-held NAME. PLAN.md, "card hold". It lies in the projects folder, not in card's: both install commands know
that folder, also where the card is older, damaged or not to be found."""

import shlex  # noqa: F401
from pathlib import Path  # noqa: F401

from servertools.cardhold import one_line  # noqa: F401

FILE = "server-tools/although-held.log"


def path_in(projects):
    """The record's file, for this projects folder (a string)."""
    raise NotImplementedError


def line(when, what, name, why):
    """The record's line for one install: '2026-12-25T15:00:00Z film-director 1a2b3c4d5e6f: film said yes: hold 1, film, since ...'. One line, whatever is in what, name or why."""
    raise NotImplementedError


def write_here(projects, words):
    """Add a line to the record on this machine, and make its folder if it is not there; an OSError if it cannot be written."""
    raise NotImplementedError


def script(projects, words):
    """The shell lines that do the same on a server, for `sh -c`; they end with an exit that is not 0 if the line could not be written."""
    raise NotImplementedError
