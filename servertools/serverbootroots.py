"""A program that server-boot keeps running as root itself: what it runs, where it runs and where its log goes must be root's alone, or whoever could change one of them would have root run something of theirs at each start. Asked once, at `add`: from then on only root could
change them. A program of an account's own is asked none of this."""
import os
import pwd
from pathlib import Path

from servertools import rootsown, serverbootbase
from servertools.serverbootbase import _refused


def check(program, log, in_memory):
    """Refuse a program that is to run as root where another account could change what it runs, the folder that it runs in, or the folders of its log (on a memory disk, the disk)."""
    if pwd.getpwnam(program.user).pw_uid != 0:
        return
    ran = [path for named in _run(program) for path in _on_the_way(named)]
    found = rootsown.first_of_these_not_ours(ran)
    if found:
        path, says = _shown(found)
        raise _refused(f"{path} can be changed by another account than root ({says}), and this program would run what that account puts there as root: run it as another user, "
                       f"or look at what lies there, then: sudo chown root:root {path}; sudo chmod go-w {path}")
    found = rootsown.first_of_these_not_ours([log.parent] if in_memory else [log.parent.parent, log.parent])
    if found:
        path, says = _shown(found)
        raise _refused(f"{path} can be changed by another account than root ({says}), who could put a link in the log's place, and this program would open it as root: "
                       "run it as another user, or give the folder to root")


def _run(program):
    """What the program runs, or may run: itself, each file among its arguments (a script, say), and the folder that it runs in."""
    files = [word for word in program.argv[1:] if word.startswith("/") and (serverbootbase.ROOT / word.lstrip("/")).is_file()]
    return [program.argv[0], *files, program.folder]


def _on_the_way(named):
    """The folders from / down to a path of the machine and the path itself, as it is named and as it is where links are followed."""
    top = Path(os.path.realpath(serverbootbase.ROOT))
    place = top / named.lstrip("/")
    found = []
    for path in (Path(os.path.normpath(place)), Path(os.path.realpath(place))):
        found += [folder for folder in [*reversed(path.parents), path] if top in folder.parents]
    return found


def _shown(found):
    """The path, as the machine itself says it, and whose it is."""
    path, _, says = found.partition(": ")
    for top in (os.path.realpath(serverbootbase.ROOT), str(serverbootbase.ROOT)):
        path = path.removeprefix(top.rstrip("/"))
    return path, says
