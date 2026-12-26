"""A program that server-boot keeps running as root itself: what it runs, where it runs and where its log goes must be root's alone, or whoever could change one of them would have root run something of theirs at each start. Asked at `add`, and again by `status`, as a unit may be older than the question,
or root may have given a folder away since. A program of an account's own is asked none of this."""
import os
import pwd
import shlex

from servertools import rootsown, serverbootbase
from servertools.serverbootbase import _refused
from servertools.whoseplace import on_the_way


def check(program, log, in_memory):
    """Refuse a program that is to run as root where another account could change what it runs, the folder that it runs in, or the folders of its log (on a memory disk, the disk)."""
    if runs_as_root(program):
        why = why_not(program, log, in_memory)
        if why:
            raise _refused(why)


def runs_as_root(program):
    try:
        return pwd.getpwnam(program.user).pw_uid == 0
    except KeyError:          # an account that is gone since it was added: it does not run
        return False


def why_not(program, log, in_memory):
    """Why a program should not run as root, by what another account could change, in words; None if nothing."""
    for named in _run(program):
        found = rootsown.first_of_these_not_ours(on_the_way(named, serverbootbase.ROOT))
        if found:
            path, says = rootsown.shown(found, serverbootbase.ROOT)
            return (f"{path} can be changed by another account than root ({says}), and this program would run what that account puts there as root: run it as another user, "
                    f"or, if you know what is in {shlex.quote(named)}, copy it, with what it needs, to where only root can write, and add it from there: sudo cp -R {shlex.quote(named)} /root/")
    found = rootsown.first_of_these_not_ours([log.parent] if in_memory else [log.parent.parent, log.parent])
    if found:
        path, says = rootsown.shown(found, serverbootbase.ROOT)
        return (f"{path} can be changed by another account than root ({says}), who could put a link in the log's place, and this program would open it as root: "
                "run it as another user, or give the folder to root")
    return None


def _run(program):
    """What the program runs, or may run: itself, each file among its arguments (a script, say), named by its whole path or from the folder that it runs in, and that folder."""
    named = [os.path.normpath(os.path.join(program.folder, word)) for word in program.argv[1:]]
    return [program.argv[0], *filter(_is_file, named), program.folder]


def _is_file(path):
    """Whether a file of the machine has this name. A word that no file can have as its name, as it is too long, has none."""
    try:
        return (serverbootbase.ROOT / path.lstrip("/")).is_file()
    except OSError:
        return False
