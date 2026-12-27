"""A program that server-boot keeps running as root itself: what it runs, where it runs and where its log goes must be root's alone, or whoever could change one of them would have root run something of theirs at each start. Asked at `add`, and again by `status`, as a unit may be older than the question,
or root may have given a folder away since. A program of an account's own is asked none of this."""
import os
import pwd
import shlex
from pathlib import Path

from servertools import commandwords, rootsown, serverbootbase
from servertools.serverbootbase import _refused
from servertools.whoseplace import on_the_way

SCRATCH = ("TMPDIR", "TMP", "TEMP")          # variables that name a place for scratch files, such as /tmp, in which all may write: nothing there is run
SHELL_LINE = ("it runs a line given to a shell (sh -c), and what such a line runs cannot all be told: another account's file may be run as root at each start. "
              "Put the line in a file in which only root can write, with #!/bin/sh as its first line, and add that file; or run it as another user")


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
    """Why a program should not run as root, by what another account could change, or by what cannot be told, in words; None if nothing."""
    if commandwords.gives_a_shell_a_line(program.argv):
        return SHELL_LINE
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
    """What the program runs, or may run: itself, each file that its arguments name (a script, a --config=FILE, a word of several) by its whole path or from the folder that it runs in, each file or folder that a variable of its names so (PYTHONPATH), and that folder."""
    files = [path for word in program.argv[1:] for path in _paths(program, word) if _is(Path.is_file, path)]
    pairs = [item.partition("=") for item in program.env]
    held = [path for key, _, value in pairs if key not in SCRATCH for path in _paths(program, value) if _is(Path.exists, path)]
    return [program.argv[0], *files, *held, program.folder]


def _paths(program, word):
    """The paths that a word may name, itself first and then those within it."""
    return [os.path.normpath(os.path.join(program.folder, one)) for one in (word, *commandwords.within(word, pieces=True)) if one]


def _is(kind, path):
    """Whether the machine has a path of this kind (Path.is_file, Path.exists). A word that no file can have as its name, as it is too long, names none."""
    try:
        return kind(serverbootbase.ROOT / path.lstrip("/"))
    except OSError:
        return False
