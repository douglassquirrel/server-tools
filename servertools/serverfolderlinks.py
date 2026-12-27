"""server-setup folder-links: folders on /data/work, kept under the read-only root, and links to them from where programs look. At the machine itself, as root. PLAN.md, open question 109 and Settled 159."""
import contextlib
import os
import posixpath
import shlex
import stat
from pathlib import Path

from servertools import whoseplace
from servertools.serverplace import Place

ROOT = Path("/")
OF_PEOPLE = 1000          # the first number that Ubuntu gives to a group of a person or a service account of ours; those below are the system's
WORK = "/data/work"
PLACE = Place("here")


def _say(line):
    """Say a line with the folder-links prefix."""
    PLACE.say(f"folder-links: {line}")


def _fail(words, code):
    """Fail with the folder-links prefix; returns the exit code."""
    return PLACE.fail(f"folder-links: {words}", code)


def _refusal(pairs, work_on_system):
    """Return the first error message or None."""
    if os.geteuid() != 0:
        return "it needs root: run it with sudo in front"
    err = _bad_pairs(pairs)
    if err:
        return err
    split_pairs = _split(pairs)
    err = _bad_mounts(work_on_system)
    if err:
        return err
    return _bad_places(split_pairs) or _shared_place(split_pairs)


def _split(pairs):
    """Split each pair text into (from, to)."""
    result = []
    for pair in pairs:
        from_part, to_part = pair.split("=", 1)
        result.append((from_part, to_part))
    return result


def _bad_pairs(pairs):
    """Check the form and order of pairs."""
    seen_froms = set()
    for pair in pairs:
        if "=" not in pair:
            return f"{pair!r} is not FROM=TO with two whole paths, such as /data/hf=/data/work/hf"
        from_part, to_part = pair.split("=", 1)
        if not from_part or not to_part:
            return f"{pair!r} is not FROM=TO with two whole paths, such as /data/hf=/data/work/hf"
        if not _whole_path(from_part) or not _whole_path(to_part):
            return f"{pair!r} is not FROM=TO with two whole paths, such as /data/hf=/data/work/hf"
        if not to_part.startswith(WORK + "/"):
            return f"{to_part} is not under {WORK}: a folder anywhere else is gone at the next start too"
        if from_part == WORK or from_part.startswith(WORK + "/"):
            return f"{from_part} is inside {WORK} already, which is kept: no link is needed"
        if from_part in seen_froms:
            return f"{from_part} is given twice"
        seen_froms.add(from_part)
    return None


def _bad_mounts(work_on_system):
    """Check mounts."""
    try:
        content = (ROOT / "proc/mounts").read_text(encoding="utf-8")
    except OSError as e:
        return f"/proc/mounts cannot be read: {e.strerror}"
    if work_on_system:
        return None
    found = False
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            device, mount_point = parts[0], parts[1]
            if mount_point == WORK and device.startswith("/dev/"):
                found = True
                break
    if not found:
        return (f"{WORK} is not a disk of its own: what is written there is in the memory layer, and gone at the next start; "
                "mount its disk first (to go on all the same: --work-on-the-system-disk)")
    return None


def _bad_places(split_pairs):
    """Check existing places."""
    for from_part, to_part in split_pairs:
        src_path = ROOT / from_part.lstrip("/")
        dst_path = ROOT / to_part.lstrip("/")
        if src_path.is_symlink():
            target = os.readlink(src_path)
            if target != to_part:
                return f"{from_part} is a link to {target}, not to {to_part}: take it away first"
        elif src_path.exists():
            return f"{from_part} is there, and is a real folder or file: move what it holds to {to_part} first"
        if dst_path.exists() and not dst_path.is_dir():
            return f"{to_part} is a file, not a folder"
    return None


class _Cannot(Exception):
    """Raised when a path cannot be made."""
    def __init__(self, words):
        self.words = words


@contextlib.contextmanager
def _as_its_account(path):
    """What is made at a path in an account's folder is made as that account: a link that it puts on the way leads root nowhere, and the folder is its own."""
    whose = whoseplace.account_of(path, ROOT)
    if whose is None:
        yield
        return
    whoseplace.act_as(whose)
    try:
        yield
    finally:
        whoseplace.act_as(os.getuid())


def _is_the_systems(place):
    """Whether only a group of the system's own may write in this folder besides its owner, as syslog in Ubuntu's /var/log: its log program makes its files there by that right."""
    held = os.lstat(place)
    return held.st_gid < OF_PEOPLE and not held.st_mode & stat.S_IWOTH


def _shared_place(split_pairs):
    """Why something that is to be made lies where many may write, so that it is not known whose it is to be; None if nothing does."""
    for path in (path for pair in split_pairs for path in pair):
        if os.path.lexists(ROOT / path.lstrip("/")):
            continue
        try:
            whoseplace.account_of(path, ROOT)
        except whoseplace.Shared as shared:
            if isinstance(shared, whoseplace.Nameless):
                found = str(shared)
            elif _is_the_systems(shared.place):
                found = f"{shared}: that group is the system's own, so leave its right as it is, and link another place, or have the program write under /data/work itself"
            else:
                found = f"{shared}: sudo chmod go-w {shlex.quote(shared.place)}"
            return found.replace(os.path.realpath(ROOT).rstrip("/"), "")
        except OSError:                  # a file on the way, say: whoever makes something there says it, in words
            continue
    return None


def _make_folder(to_part):
    """Make the destination folder."""
    dst_path = ROOT / to_part.lstrip("/")
    if not dst_path.exists():
        try:
            with _as_its_account(to_part):
                os.makedirs(dst_path)
        except whoseplace.Shared as shared:
            raise _Cannot(f"{to_part} cannot be made: {shared}; what was made before is kept") from None
        except OSError as e:
            raise _Cannot(f"{to_part} cannot be made: {e.strerror}; what was made before is kept")
        return True
    return False


def _make_link(from_part, to_part):
    """Make the source link."""
    src_path = ROOT / from_part.lstrip("/")
    src_parent = src_path.parent
    try:
        with _as_its_account(from_part):
            if not src_parent.exists():
                os.makedirs(src_parent)
            os.symlink(to_part, src_path)
    except whoseplace.Shared as shared:
        raise _Cannot(f"{from_part} cannot be made: {shared}; what was made before is kept") from None
    except OSError as e:
        raise _Cannot(f"{from_part} cannot be made: {e.strerror}; what was made before is kept")


def _make_one(from_part, to_part, dry_run):
    """Make one link; returns (line, made_link, created_folder)."""
    src_path = ROOT / from_part.lstrip("/")
    dst_path = ROOT / to_part.lstrip("/")
    if src_path.is_symlink():
        return f"{from_part}: a link to {to_part} already", False, False
    if dry_run:
        suffix = " (and the folder)" if not dst_path.exists() else ""
        return f"{from_part}: would make, a link to {to_part}{suffix}", True, False
    created_folder = _make_folder(to_part)
    _make_link(from_part, to_part)
    suffix = " (the folder is made too)" if created_folder else ""
    return f"{from_part}: made, a link to {to_part}{suffix}", True, created_folder


def _closing(made, there, dry_run):
    """Return the last line."""
    if dry_run:
        if made > 0:
            return "--dry-run: nothing was changed"
        return "nothing to do: every link is there already"
    if made == 0:
        return "nothing to do: every link is there already"
    if there > 0:
        return f"{made} made, {there} there already"
    return f"{made} made"


def folder_links(pairs, dry_run, work_on_system):
    """Make folder links."""
    err = _refusal(pairs, work_on_system)
    if err:
        return _fail(f"{err}; nothing was changed", 247)
    split_pairs = _split(pairs)
    made_count = 0
    already_count = 0
    lines = []
    for from_part, to_part in split_pairs:
        try:
            line, made, _ = _make_one(from_part, to_part, dry_run)
        except _Cannot as e:
            for l in lines:
                _say(l)
            return _fail(e.words, 248)
        lines.append(line)
        if made:
            made_count += 1
        else:
            already_count += 1
    for line in lines:
        _say(line)
    _say(_closing(made_count, already_count, dry_run))
    return 0


def _whole_path(text):
    """True if text is a whole path."""
    return (text.startswith("/") and posixpath.normpath(text) == text and all(ord(c) >= 32 and ord(c) != 127 for c in text))
