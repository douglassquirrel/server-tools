"""As whom accept's burn-in runs the card's load. The burn-in itself needs root, and the load is often an account's own program: as root it would be whatever that account puts there. So the account is always named, root too; and root runs nothing but one program, named by its whole path,
that nobody but root could change. What is allowed is said, as no look through a line for the shell finds all that it names. PLAN.md, Settled 302, 304, 308 and 309 (finding 4 of the table of what runs as root)."""
import os
import pwd
import re
import shlex
from pathlib import Path

from servertools import rootsown
from servertools.whoseplace import on_the_way

ONE_PATH = re.compile(r"/[A-Za-z0-9_@%+:,./-]+")          # none of these is a sign to sh


def account_named(name):
    """(the account that the load is to run as, None for root; why it cannot, in words, or None)."""
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return None, "there is no such account on this machine"
    return (account if account.pw_uid != 0 else None), None


def _words(command):
    """The words of a command for sh, with those of a command within it (sh -c '...') and what stands after an = in one."""
    try:
        words = shlex.split(command)
    except ValueError:          # sh will say what is wrong with it
        words = command.split()
    for word in words:
        yield word
        yield word.partition("=")[2]
        if " -c " in f" {command}" and word != command and len(word.split()) > 1:
            yield from _words(word)


def why_not_from_here(command):
    """Why the load would not find a file that the command names, in words; None if it names none from the folder that the caller stands in."""
    for word in _words(command):
        if word and not word.startswith("/") and os.path.isfile(word):
            return f"{word}: name it by its whole path, as the load does not run in this folder"
    return None


def _all_that_counts(named, root):
    """What another account could change to have this program do something else: itself, all on the way to it, and all of the Python environment that it is in, whose own files it loads."""
    yield from on_the_way(named, root)
    environment = (root / named.lstrip("/")).parent.parent
    if (environment / "pyvenv.cfg").exists():
        for where, folders, files in os.walk(environment):
            yield from (os.path.join(where, name) for name in [*folders, *files])


def why_not_as_root(command, root=Path("/")):
    """Why root should not run this command, in words; None if it is one whole path to a file that nobody but root could change. root: where the machine's / is."""
    if not ONE_PATH.fullmatch(command):
        return ("as root it must be the whole path of one program, with no arguments and no signs of the shell's: write what it needs into a small script that is root's alone and name that, "
                "or give --card-load-as ACCOUNT, one that may use the card")
    if not (root / command.lstrip("/")).is_file():
        return f"{command} is no file on this machine"
    found = rootsown.first_of_these_not_ours(_all_that_counts(command, root))
    if found:
        changed, says = rootsown.shown(found, root)
        return (f"{changed} can be changed by another account than root ({says}), and the card's load would run what that account puts there as root: "
                "give --card-load-as ACCOUNT, one that may use the card, such as the one whose program it is")
    return None
