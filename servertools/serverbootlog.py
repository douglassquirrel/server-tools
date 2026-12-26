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
import stat

from servertools import rootsown
from servertools.serverbootbase import _Failed, _refused, _shown

VARIABLE = "SERVER_BOOT_LOG"
IN_THE_LOG = f'log=${VARIABLE}; unset {VARIABLE}; if [ -n "$log" ]; then exec >> "$log" 2>&1 || exit 1; fi; exec "$@"'
AS_ROOT = "its log is opened as root, as an older release had it, and a link in its place would be followed: remove it and add it again"
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK          # a pipe in the log's place does not make us wait


def facts_of(handle):
    """Whose an open file or folder is, and its rights."""
    return os.fstat(handle)


def is_opened_as_root(unit_file):
    """Whether the unit is of an older release, which had systemd open the log."""
    return any(line.startswith("StandardOutput=append:") for line in unit_file.read_text(encoding="utf-8").splitlines())


def check_folder_of_roots_program(program, log, in_memory):
    """Refuse a program that runs as root itself where the folder of its log is another's: it would follow a link as root whoever opens the log."""
    if pwd.getpwnam(program.user).pw_uid != 0:
        return
    for folder in [log.parent] if in_memory else [log.parent.parent, log.parent]:
        try:
            owner = os.lstat(folder).st_uid
        except FileNotFoundError:
            continue
        if owner != 0:
            raise _refused(f"{_shown(folder)} belongs to {_name(owner)}, who could put a link in the log's place, and this program would open it as root: run it as another user, or give the folder to root")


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


@contextlib.contextmanager
def _project_folder(account, folder):
    """/data/work/WHO, open. A _Failed unless /data/work is root's alone, so that nobody else could put another folder there, and this one is root's or the program's account's."""
    with _no_link(folder.parent) as work:
        found = facts_of(work)
        if not rootsown.is_roots_alone(found):
            shown = _shown(folder.parent)
            raise _Failed(f"{shown} can be changed by another account than root ({rootsown.in_words(found)}), who could lead root elsewhere: sudo chown root:root {shown}; sudo chmod go-w {shown}")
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
    """A _Failed unless the open folder boot is the account's already, or root's with nothing in it, as one just made is: whoever owns the project's folder can move another folder of root's to its place."""
    owner = facts_of(handle).st_uid
    if owner == account.pw_uid or (owner == 0 and not os.listdir(handle)):
        return
    raise _Failed(f"{_shown(folder)} is there already and belongs to {_name(owner)}, not to {account.pw_name}, and is not given away with what is in it: "
                  f"look at that, then: sudo chown {account.pw_name}: {_shown(folder)}")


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
