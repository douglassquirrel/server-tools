"""The log of a program that server-boot keeps running, opened by the program's own account and never by root.

systemd opens a log that a unit names (StandardOutput=append:) as root, and follows a link. The folder of the log is the account's, or lies in one that is, so a program could put a link there, end, and have what it says next written as root into any
file. So the unit names no log: IN_THE_LOG, run as the account, opens it and becomes the program. Its path comes in the variable SERVER_BOOT_LOG; an empty one leaves the output where systemd put it, which cleanroom uses while a private drive is open
(cleanroomsteps.OUTPUT_TEXT): there the folder is root's.

The folder itself, /data/work/WHO/boot, is made by root and given to the account. Whoever could put a link on the way to it would have root give away another folder, the machine's own /boot say: so each folder on the way is opened inside the one before it,
no link is followed, and whose they are is asked of the open folders."""
import contextlib
import grp
import os
import pwd
import re
import stat

from servertools import rootsown, serverbootbase
from servertools.serverbootbase import (
    _Failed,
    _listed,
    _parse_meta,
    _refused,
    _shown,
    _unit_path,
)
from servertools.whoseplace import on_the_way

VARIABLE = "SERVER_BOOT_LOG"
IN_THE_LOG = f'log=${VARIABLE}; unset {VARIABLE}; if [ -n "$log" ]; then exec >> "$log" 2>&1 || exit 1; fi; exec "$@"'
AS_ROOT = "its log is opened as root, as an older release had it, and a link in its place would be followed: remove it and add it again"
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK          # a pipe in the log's place does not make us wait
LOG_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.log")


def facts_of(handle):
    """Whose an open file or folder is, and its rights."""
    return os.fstat(handle)


def is_opened_as_root(unit_file):
    """Whether the unit is of an older release, which had systemd open the log."""
    return any(line.startswith("StandardOutput=append:") for line in unit_file.read_text(encoding="utf-8").splitlines())



def check_neighbours(program, log):
    """Refuse where another program of the same WHO, whose log lies in the same folder, has it opened by another account: whoever is given the folder could put a link in that log's place, and lead the other account elsewhere at that program's next
    start. A unit that cannot be read counts as another's."""
    folder = _shown(log.parent)
    lead = "whoever is given that folder could lead that log elsewhere"
    for who, name in _listed(program.who):
        unit_file = _unit_path(who, name)
        try:
            meta = _parse_meta(unit_file)
            as_root = is_opened_as_root(unit_file)
        except (_Failed, OSError, ValueError):
            raise _refused(f"as whom {who}/{name} runs cannot be read, and it may keep its log in {folder} too, where whoever is given that folder could lead it elsewhere: "
                           "give this program a --who of its own, or take that unit away first") from None
        if "memory" in meta:
            continue
        if meta["user"] != program.user:
            raise _refused(f"{who}/{name} runs as {meta['user']} and keeps its log in {folder} too, and {lead}: give this program a --who of its own")
        if as_root:
            raise _refused(f"{who}/{name} is of an older release, which has its log in {folder} opened as root, and {lead}: remove it as well, then add both again")


def check_folders(program, log):
    """Refuse, before anything is written, where hand_over would not make the folder of a log on the disk, or not give it away."""
    account = pwd.getpwnam(program.user)
    try:
        with _project_folder(account, log.parent.parent) as whole:
            if _kind(log.parent.name, whole) in (stat.S_IFDIR, stat.S_IFLNK):
                with _no_link(log.parent, whole) as folder:
                    _check_boot(folder, log.parent, account)
    except _Failed as failed:
        raise _refused(failed.words) from None
    except OSError as error:
        raise _refused(f"{_shown(log.parent)} cannot be looked at: {error.strerror}") from None


def _name(uid):
    """The account's name, or its number where it has none."""
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return f"user {uid}"


def hand_over(program, log, in_memory):
    """Make the log's folder boot if it is not there, and give it, and a log that is there already, to the program's account; with a log group, to be read by that group and by no others. No link is followed. On a memory disk, whose owner is its own
    unit's matter, only the log is given. A _Failed if it cannot be done."""
    account = pwd.getpwnam(program.user)
    gid = grp.getgrnam(program.log_group).gr_gid if program.log_group else account.pw_gid
    try:
        if in_memory:
            with contextlib.suppress(FileNotFoundError), _opened(log.parent, FOLDER) as folder:
                _give_log(folder, log.name, account.pw_uid, gid, program.log_group)
            return
        with _project_folder(account, log.parent.parent) as whole:
            _make_boot(whole, log.parent)
            with _no_link(log.parent, whole) as folder:
                _check_boot(folder, log.parent, account)
                os.fchown(folder, account.pw_uid, gid)
                if program.log_group:
                    os.fchmod(folder, 0o2750)
                _give_log(folder, log.name, account.pw_uid, gid, program.log_group)
    except OSError as error:
        raise _Failed(f"{_shown(log if in_memory else log.parent)} cannot be given to {program.user}: {error.strerror}") from None


@contextlib.contextmanager
def _opened(path, flags, inside=None):
    """The file or folder at path, open; inside: the open folder that it lies in."""
    handle = os.open(path, flags, dir_fd=inside)
    try:
        yield handle
    finally:
        os.close(handle)


def _kind(name, inside=None):
    """What is at a name, a link itself and not what it points to: a stat.S_IF…; None if there is nothing."""
    try:
        return stat.S_IFMT(os.stat(name, dir_fd=inside, follow_symlinks=False).st_mode)
    except FileNotFoundError:
        return None


@contextlib.contextmanager
def _no_link(folder, inside=None):
    """A folder, open, looked for in the open folder inside; a _Failed if it is a link."""
    name = folder if inside is None else folder.name
    if _kind(name, inside) == stat.S_IFLNK:
        raise _Failed(f"{_shown(folder)} is a link: no log is kept through one: take it away")
    with _opened(name, FOLDER, inside) as handle:          # one that came in its place since then is not followed either
        yield handle


def _lead_elsewhere(path, says):
    """The refusal of a folder on the way that another account than root could change."""
    return _Failed(f"{path} can be changed by another account than root ({says}), who could lead root elsewhere: sudo chown root:root {path}; sudo chmod go-w {path}")


@contextlib.contextmanager
def _project_folder(account, folder):
    """/data/work/WHO, open. A _Failed unless /data/work and the folders above it are root's alone, so that nobody else could put another folder there, and this one is root's or the program's account's."""
    above = rootsown.first_of_these_not_ours(on_the_way(_shown(folder.parent.parent), serverbootbase.ROOT))
    if above:
        raise _lead_elsewhere(*rootsown.shown(above, serverbootbase.ROOT))
    with _no_link(folder.parent) as work:
        found = facts_of(work)
        if not rootsown.is_roots_alone(found):
            raise _lead_elsewhere(_shown(folder.parent), rootsown.in_words(found))
        with _no_link(folder, work) as whole:
            owner = facts_of(whole).st_uid
            if owner not in (0, account.pw_uid):
                raise _Failed(f"{_shown(folder)} belongs to {_name(owner)}, and is neither root's nor {account.pw_name}'s, who runs this program: "
                              f"run it as {_name(owner)}, or give the folder to one of the two")
            yield whole


def _make_boot(whole, folder):
    """Make the folder boot in the project's open folder, if there is nothing of that name; a _Failed if it cannot be had."""
    try:
        with contextlib.suppress(FileExistsError):
            os.mkdir(folder.name, 0o755, dir_fd=whole)
        if _kind(folder.name, whole) == stat.S_IFREG:
            raise FileExistsError(17, "File exists")
    except OSError as error:
        raise _Failed(f"{_shown(folder)} cannot be made: {error.strerror}") from None


def _check_boot(handle, folder, account):
    """A _Failed unless the open folder boot is the account's already, or root's and as root itself left it: empty, as one just made is, or with nothing in it but logs of root's own, as releases before 25 December 2026 left it. Whoever owns the
    project's folder can move another folder of root's to its place."""
    found = facts_of(handle)
    if found.st_uid == account.pw_uid:
        return
    if found.st_uid == 0:
        names = os.listdir(handle)
        if not names or (rootsown.is_roots_alone(found) and all(_is_roots_log(name, handle) for name in names)):
            return
    raise _Failed(f"{_shown(folder)} is there already and belongs to {_name(found.st_uid)}, not to {account.pw_name}, and is not given away with what is in it: "
                  f"look at that, then: sudo chown {account.pw_name}: {_shown(folder)}")


def _is_roots_log(name, folder):
    """Whether this is a program's log that root wrote: a plain file NAME.log of root's, with no other name anywhere."""
    if not LOG_NAME.fullmatch(name):
        return False
    try:
        with _opened(name, FILE, folder) as handle:
            found = facts_of(handle)
    except OSError:          # a link, or gone
        return False
    return stat.S_ISREG(found.st_mode) and found.st_nlink == 1 and found.st_uid == 0


def _give_log(folder, name, uid, gid, log_group):
    """Give a log that is there already to the account. What is no plain file, or has another name somewhere, is left as it is: the account then opens it with its own rights."""
    try:
        handle = os.open(name, FILE, dir_fd=folder)
    except OSError:          # none yet, or a link
        return
    try:
        found = os.fstat(handle)
        if stat.S_ISREG(found.st_mode) and found.st_nlink == 1:
            os.fchown(handle, uid, gid)
            if log_group:
                os.fchmod(handle, 0o640)
    finally:
        os.close(handle)
