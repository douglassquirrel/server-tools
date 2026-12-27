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


def _release():
    """An account's own copy of a release must not have a person run that copy as root: the installed one is named then, where there is one."""
    return RELEASE if _roots_alone() or not CURRENT.exists() else CURRENT


def line(command, *words):
    return " ".join(["sudo", *map(shlex.quote, [f"{_release()}/{command}", *words])])


def there(command, *words):
    """The same said on a Mac, for a person who then types it at the server's own keyboard: the folder that runs here is no path there, so the release installed there is named."""
    return " ".join(["sudo", *map(shlex.quote, [f"{CURRENT}/{command}", *words])])


def card(folder, *words):
    """The same for card, on the queue in this folder."""
    return line("card", "--dir", os.path.abspath(folder), *words)


def card_as(account, folder, *words):
    """card as this account, where root may not run it on the queue in this folder (`#UID` for an account with no name here)."""
    return " ".join(["sudo", "-n", "-u", *map(shlex.quote, [account, f"{_release()}/card", "--dir", os.path.abspath(folder), *words])])
