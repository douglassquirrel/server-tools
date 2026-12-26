"""A line of our own commands that a person on the machine is told to type: it must work from any login's own shell, as it stands. No command of ours is on a PATH, so the program is named by its whole path, that of the release that runs. It begins with sudo: `cleanroom` needs root, and `card` becomes
the queue's own account by itself, where another login may not write there."""
import shlex
from pathlib import Path

RELEASE = Path(__file__).resolve().parents[1]


def line(command, *words):
    return " ".join(["sudo", *map(shlex.quote, [f"{RELEASE}/{command}", *words])])


def card(folder, *words):
    """The same for card, on the queue in this folder."""
    return line("card", "--dir", folder, *words)
