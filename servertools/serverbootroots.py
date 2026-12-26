"""A program that server-boot keeps running as root itself: what it runs, where it runs and where its log goes must be root's alone, or whoever could change one of them would have root run something of theirs at each start. Asked once, at `add`: from then on only root could
change them. A program of an account's own is asked none of this."""
import pwd

from servertools import rootsown, serverbootbase
from servertools.serverbootbase import _refused


def check(program, log, in_memory):
    """Refuse a program that is to run as root where another account could change what it runs, the folder that it runs in, or the folders of its log (on a memory disk, the disk)."""
    if pwd.getpwnam(program.user).pw_uid != 0:
        return
    ran = [path for named in _run(program) for path in rootsown.on_the_way(named, serverbootbase.ROOT)]
    found = rootsown.first_of_these_not_ours(ran)
    if found:
        path, says = rootsown.shown(found, serverbootbase.ROOT)
        raise _refused(f"{path} can be changed by another account than root ({says}), and this program would run what that account puts there as root: run it as another user, "
                       f"or look at what lies there, then: sudo chown root:root {path}; sudo chmod go-w {path}")
    found = rootsown.first_of_these_not_ours([log.parent] if in_memory else [log.parent.parent, log.parent])
    if found:
        path, says = rootsown.shown(found, serverbootbase.ROOT)
        raise _refused(f"{path} can be changed by another account than root ({says}), who could put a link in the log's place, and this program would open it as root: "
                       "run it as another user, or give the folder to root")


def _run(program):
    """What the program runs, or may run: itself, each file among its arguments (a script, say), and the folder that it runs in."""
    files = [word for word in program.argv[1:] if word.startswith("/") and (serverbootbase.ROOT / word.lstrip("/")).is_file()]
    return [program.argv[0], *files, program.folder]
