"""cleanroom's look at the drive's layer: the files and folders it holds only part of, and what the machine has done to them since (PLAN.md, Settled 185); and what of the machine's it hides (Settled 261)."""
import os
import stat
from pathlib import PurePosixPath

from servertools.cleanroomchecks import WORK
from servertools.cleanroomsteps import is_whiteout

METACOPY = "trusted.overlay.metacopy"     # on a file of the layer that holds only an owner, rights or times: its data is still the machine's
REDIRECT = "trusted.overlay.redirect"     # on a file or folder of the layer that was renamed: where it came from
OPAQUE = "trusted.overlay.opaque"         # "y" on a folder first made while the drive was open: the machine's folder of the same name is hidden whole
SHOWN = 20

FILE_WORDS = {"gone": "the machine has deleted it: opening it will give an I/O error",
              "changed": "the machine has replaced it: its size may show wrong"}
FOLDER_WORDS = {"gone": "the machine has removed the folder it was renamed from: it shows empty",
                "changed": "the machine has changed the folder it was renamed from: the old name stays hidden in this session"}


def look(upper, lower):
    """The layer's entries that rely on the machine's own files, and have changed or gone there since: [(path in the layer, "file" or "folder", "changed" or "gone")], in order. Reads only."""
    found = []
    _walk(upper, lower, upper, PurePosixPath(), PurePosixPath(), found)
    return found


def sayings(found):
    """What cleanroom says of what look found: nothing for nothing; else a line, then a line for each of the first SHOWN."""
    if not found:
        return []
    verb = "hold" if len(found) > 1 else "holds"
    head = f"{len(found)} of the drive's entries {verb} only part of a file or folder of the machine, and the machine has changed it since the last session:"
    words = {"file": FILE_WORDS, "folder": FOLDER_WORDS}
    lines = [f"  {WORK}/{path}: {words[kind][what]}" for path, kind, what in found[:SHOWN]]
    if len(found) > SHOWN:
        lines.append(f"  and {len(found) - SHOWN} more")
    return [head, *lines]


def hidden(upper, lower, card):
    """What of the machine's the drive hides, a line each: a project's release behind another of the drive's own, and whole folders. card: card's own folder, which cleanroom hides on purpose. Reads only."""
    folders = [path for path in _hiding(upper, lower, PurePosixPath()) if f"{WORK}/{path}" != card]
    lines = [f"  {WORK}/{path}" for path in folders[:SHOWN]]
    if len(folders) > SHOWN:
        lines.append(f"  and {len(folders) - SHOWN} more")
    if len(folders) == 1:
        lines.insert(0, "1 folder of the drive hides the machine's whole folder of the same name:")
    elif folders:
        lines.insert(0, f"{len(folders)} folders of the drive hide the machine's whole folders of the same names:")
    return [*_releases(upper, lower), *lines]


def _folders(top):
    """The names of the folders in a folder, in order; none if it is not there."""
    try:
        with os.scandir(top) as scan:
            return sorted(entry.name for entry in scan if entry.is_dir(follow_symlinks=False))
    except OSError:
        return []


def _releases(upper, lower):
    """A line for each project whose release on the drive is not the machine's."""
    lines = []
    for name in _folders(upper):
        try:
            ours, theirs = (PurePosixPath(os.readlink(top / name / "current")).name for top in (upper, lower))
        except OSError:
            continue
        if ours != theirs:
            lines.append(f"{name}: this drive has its own release {ours}, which hides the machine's {theirs}")
    return lines


def _hiding(upper, lower, folder):
    """The drive's folders, outermost only, that hide a folder of the machine's."""
    found = []
    for name in _folders(upper / folder):
        here = folder / name
        if _mark(upper / here, OPAQUE) != b"y":
            found += _hiding(upper, lower, here)
        elif os.path.isdir(lower / here):
            found.append(here)
    return found


def _mark(path, name):
    """The value of an extended attribute, or None: none there, or a machine that has none."""
    get = getattr(os, "getxattr", None)
    if get is None:
        return None
    try:
        return get(path, name, follow_symlinks=False)
    except OSError:
        return None


def _redirect(path, counterpart):
    """Where on the machine a renamed entry came from, relative to the machine's top folder; None if it was not renamed. A value with no leading slash is next to it, in the machine's counterpart of the folder it lies in."""
    value = _mark(path, REDIRECT)
    if value is None:
        return None
    text = value.decode("utf-8", "surrogateescape")
    return PurePosixPath(text[1:]) if text.startswith("/") else counterpart / text


def _walk(top, lower, folder, shown, counterpart, found):
    try:
        with os.scandir(folder) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
    except OSError:
        return
    for entry in entries:
        here, there = shown / entry.name, counterpart / entry.name
        try:
            held = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if stat.S_ISDIR(held.st_mode):
            target = _redirect(entry.path, counterpart)
            if target is not None:
                what = _folder_change(top, lower, target)
                if what:
                    found.append((str(here), "folder", what))
            _walk(top, lower, entry.path, here, there if target is None else target, found)
        elif stat.S_ISREG(held.st_mode) and _mark(entry.path, METACOPY) is not None:
            what = _file_change(lower, _redirect(entry.path, counterpart) or there, held)
            if what:
                found.append((str(here), "file", what))


def _file_change(lower, target, held):
    """"gone" or "changed" for a file of the layer that holds only part of the machine's: it is looked for at target on the machine, and size and time are those the layer took when it took the owner or rights."""
    try:
        there = os.lstat(lower / target)
    except (FileNotFoundError, NotADirectoryError):
        return "gone"
    except OSError:
        return None
    return "changed" if there.st_size != held.st_size or there.st_mtime_ns != held.st_mtime_ns else None


def _folder_change(top, lower, target):
    """"gone" or "changed" for a folder the session renamed: the layer's mark that hid the old name is as old as the rename, so a machine's folder with a later time was changed since."""
    try:
        there = os.lstat(lower / target)
    except (FileNotFoundError, NotADirectoryError):
        return "gone"
    except OSError:
        return None
    if not stat.S_ISDIR(there.st_mode):
        return "changed"
    mark = top / target
    if os.path.lexists(mark) and is_whiteout(mark):
        try:
            return "changed" if there.st_mtime_ns > os.lstat(mark).st_mtime_ns else None
        except OSError:
            return None
    return None
