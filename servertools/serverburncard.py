"""As whom accept's burn-in runs the card's load. The burn-in itself needs root, and the load is often an account's own program: as root it would be whatever that account puts there. So the account is always named, root too: what the look below misses would else run as root with nobody told. As root it runs only where nobody but root could change what the command names.
PLAN.md, Settled 302, 304 and 308 (finding 4 of the table of what runs as root)."""
import glob
import os
import pwd
import re
import shlex
import stat
from pathlib import Path

from servertools import rootsown
from servertools.whoseplace import on_the_way

WHOLE = re.compile(r"""(?:^|[\s'"=:,;&|(<>`])(/[^\s'":,;&|()<>`]+)""")          # a whole path in a command for sh, also within a quoted part of it, or one of a list
APART = re.compile("[=:,]")          # what parts a word: --model=FILE, FOLDER:FOLDER
OUR_OWN = re.compile(r"/dev/(stdin|stdout|stderr|fd/[0-9]+)")          # files that are open already
NAME_MAX = 255          # bytes: no file has a longer name


def account_named(name):
    """(the account that the load is to run as, None for root; why it cannot, in words, or None)."""
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return None, "there is no such account on this machine"
    return (account if account.pw_uid != 0 else None), None


def _split(command):
    """The words of a command for sh, its signs (; && | ( >) words of their own."""
    words = shlex.shlex(command, posix=True, punctuation_chars=True)
    words.whitespace_split, words.commenters = True, ""
    try:
        return list(words)
    except ValueError:          # sh will say what is wrong with it
        return command.split()


def _words(command):
    """The words of a command for sh, with those of a command within it (sh -c '...') and each part of a word such as --model=FILE or FOLDER:FOLDER."""
    for word in _split(command):
        yield word
        parts = APART.split(word)
        if len(parts) > 1:
            yield from filter(None, parts)
        if word != command and len(word.split()) > 1:
            yield from _words(word)


def why_not_from_here(command):
    """Why the load would not find a file that the command names, in words; None if it names none from the folder that the caller stands in."""
    for word in _words(command):
        if not word.startswith("/") and os.path.isfile(word):
            return f"{word}: name it by its whole path, as the load does not run in this folder"
    return None


def _named(command, root):
    """The paths that a command names, from / on: whole ones, those of somebody's home (~), those that are found from /, where the load runs, and all that one with a * or a ? stands for."""
    whole = []
    for word in _words(command):
        word = os.path.expanduser(word)
        if word.startswith("/"):
            whole.append(word)
        elif "/" in word:
            whole.append("/" + word)
    whole += WHOLE.findall(command)
    top = str(root).rstrip("/")
    found = [path[len(top):] for named in whole if glob.has_magic(named) for path in glob.glob(glob.escape(top) + named)]
    return list(dict.fromkeys(_as_far_as_a_file_can_be(named) for named in [*whole, *found]))


def _as_far_as_a_file_can_be(named):
    """A path up to the first name in it that is too long to be one: a command within the command, say."""
    names = named.split("/")
    return "/".join(names[:next((at for at, name in enumerate(names) if len(os.fsencode(name)) > NAME_MAX), len(names))])


def _is_a_device(path):
    """Whether this is a device, such as /dev/null: everybody may write to that one, and root runs nothing from it."""
    try:
        mode = os.stat(path).st_mode
    except OSError:
        return False
    return stat.S_ISCHR(mode) or stat.S_ISBLK(mode)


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
    """Why root should not run this command, in words; None if nobody but root could change what it names. What is not there counts by the way to it: whoever may write there could put it there. root: where the machine's / is."""
    for named in _named(command, root):
        if OUR_OWN.fullmatch(named) or _is_a_device(root / named.lstrip("/")):
            continue
        found = rootsown.first_of_these_not_ours(_all_that_counts(named, root))
        if found:
            changed, says = rootsown.shown(found, root)
            return (f"{changed} can be changed by another account than root ({says}), and the card's load would run what that account puts there as root: "
                    "give --card-load-as ACCOUNT, one that may use the card, such as the one whose program it is")
    return None
