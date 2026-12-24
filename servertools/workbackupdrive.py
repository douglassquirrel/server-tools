"""work-backup: the backup drive: what is on it, what would change, the copying with its reading back, the removals, and the comparing at the end. PLAN.md, "work-backup"; Settled 240."""
import contextlib
import errno
import hashlib
import json
import os
from collections import defaultdict, namedtuple
from pathlib import Path

OURS = "work-backup"                 # all we write on a drive is in this folder
FILES, CONTENTS, PARTIAL, RUNS = f"{OURS}/files", f"{OURS}/CONTENTS", f"{OURS}/partial", f"{OURS}/runs"
FORBIDDEN = '"*:<>?\\|'               # what exFAT cannot have in a name, besides / and the control characters
LONGEST = 255                        # characters of a name, as exFAT counts them (UTF-16)
CHUNK = 1024 * 1024

Entry = namedtuple("Entry", "path size time mode sha256")
Plan = namedtuple("Plan", "new changed same gone kept")
KINDS = {"path": str, "size": int, "time": int, "mode": int, "sha256": str}


class DriveFailed(Exception):
    """The drive cannot be used any more, or is full: why, in words."""


# Names

def _why_bad(path):
    """Why an exFAT drive cannot hold this path; None if it can."""
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return "a name that is not text"
    for name in path.split("/"):
        wrong = next((char for char in name if char in FORBIDDEN), None)
        if wrong:
            return f"{wrong!r} in a name"
        if any(ord(char) < 32 or ord(char) == 127 for char in name):
            return "a control character in a name"
        if name.endswith((".", " ")):
            return "a name that ends with a dot or a space"
        if len(name.encode("utf-16-le")) // 2 > LONGEST:
            return f"a name of more than {LONGEST} characters"
    return None


def _beginnings(path):
    """The path, and every folder it is in, the outermost first."""
    parts = path.split("/")
    return ["/".join(parts[:number]) for number in range(1, len(parts) + 1)]


def bad_names(paths):
    """The paths that an exFAT drive cannot hold, or not beside another, each with why; as (path, why)."""
    paths = list(paths)
    spelt = defaultdict(set)
    for path in paths:
        for beginning in _beginnings(path):
            spelt[beginning.casefold()].add(beginning)
    bad = []
    for path in paths:
        why = _why_bad(path)
        if why is None:
            for beginning in _beginnings(path):
                others = sorted(spelt[beginning.casefold()] - {beginning})
                if others:
                    subject = "it" if beginning == path else beginning
                    why = f"{subject} differs from {others[0]} only in capitals"
                    break
        if why:
            bad.append((path, why))
    return bad


def in_the_way(paths, contents):
    """The paths that cannot be put on the drive as something from before is in their way, a file where a folder must be or the other way round; as (path, why)."""
    here, folders = set(paths), {}
    for old in contents:
        if old not in here:
            for beginning in _beginnings(old)[:-1]:
                folders.setdefault(beginning, old)
    bad = []
    for path in paths:
        old = folders.get(path) or next((beginning for beginning in _beginnings(path)[:-1] if beginning in contents and beginning not in here), None)
        if old:
            bad.append((path, f"{old} is in its way, on the drive from before: --allow-deletions takes it off"))
    return bad


# What would change

def compare(items, contents, looked):
    """What would change: files new, changed and the same (Items); gone from the machine (Entries, of the projects looked at); kept (Entries of the others)."""
    plan = Plan([], [], [], [], [])
    for item in items:
        entry = contents.get(item.path)
        if entry is None:
            plan.new.append(item)
        elif (entry.size, entry.time) != (item.size, item.time):
            plan.changed.append(item)
        else:
            plan.same.append(item)
    here = {item.path for item in items}
    for path in sorted(set(contents) - here):
        (plan.gone if path.split("/")[0] in looked else plan.kept).append(contents[path])
    return plan


# The drive

def read_back(path):
    """The SHA-256 of a file as the drive has it: what the memory holds of it is let go first, where Linux allows."""
    digest = hashlib.sha256()
    with open(path, "rb", buffering=0) as file:
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        for chunk in iter(lambda: file.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _failed(error):
    """The DriveFailed for an error of the drive."""
    if error.errno == errno.ENOSPC:
        return DriveFailed("the drive is full")
    return DriveFailed(f"the drive cannot be written: {error.strerror}")


def _entry(line):
    """The Entry, or the path of a file taken off, that a line of CONTENTS says; a ValueError if it says neither."""
    found = json.loads(line)
    path = found.get("path") if isinstance(found, dict) else None
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError(line)
    if found.get("gone") is True:
        return path, None
    if set(found) != set(KINDS) or not all(isinstance(found[key], kind) for key, kind in KINDS.items()):
        raise ValueError(line)
    return path, Entry(**found)


class Drive:
    """The backup drive, at the folder it is mounted on."""

    def __init__(self, folder):
        self.top = Path(folder)
        self.entries = None
        self.cut_short = False                  # whether CONTENTS ends in a line that a run cut off has left
        self.fresh = set()                      # what was copied, and read back, in this run
        self.tick = lambda size: None           # told of each file done, with its size

    def is_ours(self):
        """Whether the drive has been used for this before."""
        return (self.top / OURS).is_dir()

    def begin(self):
        """Make our folder ready, and clear a partial copy that a run cut off has left."""
        try:
            (self.top / FILES).mkdir(parents=True, exist_ok=True)
            (self.top / RUNS).mkdir(exist_ok=True)
            self._no_partial()
        except OSError as error:
            raise _failed(error) from None
        self.read_contents()
        if self.cut_short:
            self.finish()

    def _no_partial(self):
        with contextlib.suppress(FileNotFoundError):
            (self.top / PARTIAL).unlink()

    def read_contents(self):
        """The files on the drive as CONTENTS says, by path. A last line cut short is passed over: its file is copied again."""
        self.entries = {}
        try:
            lines = (self.top / CONTENTS).read_bytes().split(b"\n")
        except FileNotFoundError:
            return self.entries
        except OSError as error:
            raise DriveFailed(f"{CONTENTS} on the drive cannot be read: {error.strerror}") from None
        self.cut_short = lines[-1] != b""
        for number, line in enumerate(lines[:-1], 1):
            try:
                path, entry = _entry(line.decode("utf-8"))
            except ValueError:
                raise DriveFailed(f"{CONTENTS} on the drive is damaged at line {number}: show it to whoever looks after this") from None
            if entry is None:
                self.entries.pop(path, None)
            else:
                self.entries[path] = entry
        return self.entries

    def _write_line(self, facts):
        """Add a line to CONTENTS, on the drive itself before we go on."""
        with open(self.top / CONTENTS, "ab") as file:
            file.write(json.dumps(facts).encode("utf-8") + b"\n")
            file.flush()
            os.fsync(file.fileno())

    def copy(self, work, item):
        """Copy one file, read it back, and put it in its place. None, or why the machine's file could not be copied; a DriveFailed if the drive fails."""
        try:
            source = os.fdopen(work.open(item.path), "rb", buffering=0)
        except OSError as error:
            return f"it cannot be read: {error.strerror}"
        with source:
            why, digest = self._write_partial(source, item)
        if why:
            self._drop_partial()
            return why
        target = self.top / FILES / item.path
        try:
            if read_back(self.top / PARTIAL) != digest:
                raise DriveFailed(f"{item.path}: what was read back from the drive is not what was written: do not trust this drive")
            target.parent.mkdir(parents=True, exist_ok=True)
            os.utime(self.top / PARTIAL, ns=(item.time, item.time))
            os.replace(self.top / PARTIAL, target)
            entry = Entry(item.path, item.size, item.time, item.mode, digest)
            self._write_line(entry._asdict())
        except OSError as error:
            self._drop_partial()
            raise _failed(error) from None
        self.entries[item.path] = entry
        self.fresh.add(item.path)
        self.tick(item.size)
        return None

    def _write_partial(self, source, item):
        """Write the file's bytes as the partial copy: (why the machine's file is no good, or None; the SHA-256 of what was written)."""
        digest, size = hashlib.sha256(), 0
        try:
            with open(self.top / PARTIAL, "wb") as partial:
                while True:
                    try:
                        chunk = source.read(CHUNK)
                    except OSError as error:
                        return f"it cannot be read: {error.strerror}", None
                    if not chunk:
                        break
                    partial.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                partial.flush()
                os.fsync(partial.fileno())
        except OSError as error:
            self._drop_partial()
            raise _failed(error) from None
        facts = os.fstat(source.fileno())
        if (size, facts.st_size, facts.st_mtime_ns) != (item.size, item.size, item.time):
            return "it changed while it was copied", None
        return None, digest.hexdigest()

    def _drop_partial(self):
        with contextlib.suppress(OSError):
            self._no_partial()

    def remove(self, path):
        """Take a file off the drive, its line, and the folders that it leaves empty."""
        target = self.top / FILES / path
        try:
            with contextlib.suppress(FileNotFoundError):
                target.unlink()
            self.forget(path)
        except OSError as error:
            raise _failed(error) from None
        for folder in list(target.parents)[:path.count("/")]:
            try:
                folder.rmdir()
            except OSError:
                break

    def forget(self, path):
        """Take only a file's line off, so that the next run copies it again."""
        self._write_line({"path": path, "gone": True})
        self.entries.pop(path, None)
        self.fresh.discard(path)

    def check(self):
        """Read every file that was not read back in this run, and compare; those that are not as they were written, as (path, why)."""
        wrong = []
        for path, entry in sorted(self.entries.items()):
            if path in self.fresh:
                continue
            try:
                same = read_back(self.top / FILES / path) == entry.sha256
                why = None if same else "it is not as it was written"
            except FileNotFoundError:
                why = "it is not on the drive"
            except OSError as error:
                why = f"it cannot be read from the drive: {error.strerror}"
            if why:
                if not (self.top / OURS).is_dir():
                    raise DriveFailed("the drive is not there any more")
                wrong.append((path, why))
            self.tick(entry.size)
        return wrong

    def finish(self):
        """Write CONTENTS afresh, one line a file."""
        fresh = self.top / f"{CONTENTS}.new"
        try:
            with open(fresh, "wb") as file:
                file.writelines(json.dumps(self.entries[path]._asdict()).encode("utf-8") + b"\n" for path in sorted(self.entries))
                file.flush()
                os.fsync(file.fileno())
            os.replace(fresh, self.top / CONTENTS)
        except OSError as error:
            raise _failed(error) from None

    def record(self, stamp, lines):
        """Keep what a run said, in a file of its own on the drive, never over another; its path on the drive."""
        name = f"{RUNS}/{stamp}.txt"
        try:
            with open(self.top / name, "x", encoding="utf-8") as file:
                file.write("".join(f"{line}\n" for line in lines))
        except OSError as error:
            raise DriveFailed(f"{name} cannot be written: {error.strerror}") from None
        return name
