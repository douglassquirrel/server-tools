"""As whom accept's burn-in runs the card's load. The burn-in itself needs root, and the load is often an account's own program: as root it would be whatever that account puts there. So the account is always named, root too: what the look below misses would else run as root with nobody told. As root it runs only where nobody but root could change what the command names.
PLAN.md, Settled 302 and 304 (finding 4 of the table of what runs as root)."""
import os
import pwd
import re
import shlex
from pathlib import Path

from servertools import rootsown
from servertools.whoseplace import on_the_way

WHOLE = re.compile(r"""(?:^|[\s'"=:;&|(<>`])(/[^\s'";&|()<>`]+)""")          # a whole path in a command for sh, also within a quoted part of it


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
        if "=" in word:
            yield word.partition("=")[2]
        if word != command and len(word.split()) > 1:
            yield from _words(word)


def _environment_of(path):
    """The folder of the Python environment that a program is in, whose own files it loads; None if it is in none."""
    top = path.parent.parent
    return top if (top / "pyvenv.cfg").exists() else None


def _all_that_counts(named, root):
    """What another account could change to have this path's program do something else: the path, all on the way to it, and all of the Python environment that it is in."""
    yield from on_the_way(named, root)
    environment = _environment_of(root / named.lstrip("/"))
    if environment:
        for where, folders, files in os.walk(environment):
            yield from (os.path.join(where, name) for name in [*folders, *files])


def why_not_as_root(command, root=Path("/")):
    """Why root should not run this command, in words; None if nobody but root could change what it names. root: where the machine's / is."""
    words = list(_words(command))
    for word in words:
        if word and not word.startswith("/") and os.path.isfile(word):
            return f"{word}: name it by its whole path, as the load does not run in this folder"
    for named in dict.fromkeys([*(word for word in words if word.startswith("/")), *WHOLE.findall(command)]):
        path = root / named.lstrip("/")
        if not (path.is_file() or path.is_dir()):          # /dev/null, say, or an option that looks like a path
            continue
        found = rootsown.first_of_these_not_ours(_all_that_counts(named, root))
        if found:
            changed, says = rootsown.shown(found, root)
            return (f"{changed} can be changed by another account than root ({says}), and the card's load would run what that account puts there as root: "
                    "give --card-load-as ACCOUNT, one that may use the card, such as the one whose program it is")
    return None
