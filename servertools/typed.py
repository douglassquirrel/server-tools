"""A line of our own commands that a person on the machine is told to type: it must work from any login's own shell, as it stands. No command of ours is on a PATH, so the program is named by its whole path, that of the release that runs. It begins with sudo: `cleanroom` needs root, and `card` becomes
the queue's own account by itself, where another login may not write there."""
import os
import shlex
from pathlib import Path

from servertools import rootsown

RELEASE = Path(__file__).resolve().parents[1]
CURRENT = Path("/data/work/server-tools/current")          # the release in use, where one is installed


def _roots_alone():
    """Whether nobody but root could change the folder of the release that runs, or put another in its place."""
    try:
        return all(rootsown.is_roots_alone(os.stat(folder)) for folder in rootsown.down_to(str(RELEASE)))
    except OSError:
        return False


def line(command, *words):
    """An account's own copy of a release must not have a person run that copy as root: the installed one is named then, where there is one."""
    release = RELEASE if _roots_alone() or not CURRENT.exists() else CURRENT
    return " ".join(["sudo", *map(shlex.quote, [f"{release}/{command}", *words])])


def card(folder, *words):
    """The same for card, on the queue in this folder."""
    return line("card", "--dir", os.path.abspath(folder), *words)
