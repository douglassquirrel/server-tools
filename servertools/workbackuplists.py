"""work-backup: what is to be copied: the settings, the projects' lists, and what of it is on the machine's work disk. PLAN.md, "work-backup"; Settled 240."""
import contextlib
import errno
import os
import posixpath
import re
import stat
from collections import namedtuple

from servertools import cleanroomchecks
from servertools.serverreadonly import Failed

WORK = cleanroomchecks.WORK
SETTINGS = "/etc/work-backup.conf"
LIST = "backup.list"
NOT_WORK = ("releases", "current", "cache", "envs", "models")      # at the top of a project's folder: on the T7, or made again
RELEASE = re.compile(r"releases/[A-Za-z0-9][A-Za-z0-9._-]*")
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK                 # a pipe put in a file's place must not hold us

Settings = namedtuple("Settings", "never also")
Item = namedtuple("Item", "path size time mode")                   # path from /data/work; time in nanoseconds


class Found:
    """What a look at the work disk gave: the files to copy, and what was not taken, by why."""

    def __init__(self):
        self.items, self.missing, self.links, self.special = [], [], [], []
        self.barred, self.elsewhere, self.unread = [], [], []


def _plain(path):
    """Whether a path is relative, stays inside, and names something."""
    return bool(path) and not path.startswith("/") and "\0" not in path and posixpath.normpath(path) == path and path != "." and path.split("/")[0] != ".."


def under(path, folders):
    """The one of these folders that this path is, or is in; None if none."""
    return next((folder for folder in folders if f"{path}/".startswith(f"{folder}/")), None)


def _settings_lines(text):
    """The lines of the settings, as (number, key, path); a Failed that names a wrong one."""
    for number, line in enumerate(map(str.strip, text.splitlines()), 1):
        if not line or line.startswith("#"):
            continue
        key, equals, value = (part.strip() for part in line.partition("="))
        if not equals:
            raise Failed(f"{SETTINGS}: line {number}: not KEY=value: '{line}'")
        if key not in ("NEVER", "ALSO"):
            raise Failed(f"{SETTINGS}: line {number}: '{key}' is no setting: the settings are NEVER and ALSO")
        path = value.rstrip("/") if value.strip("/") else value
        if not _plain(path):
            raise Failed(f"{SETTINGS}: line {number}: {key}: '{value}' is not a path from {WORK}, such as NAME/results")
        yield number, key, path


def read_settings():
    """What is never copied (NEVER) and what is besides the projects' lists (ALSO); a Failed that names a wrong line."""
    try:
        text = cleanroomchecks.at(SETTINGS).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise Failed(f"there is no {SETTINGS}: it names what is never copied (NEVER=model-manager-tools/openwebui-data, say) and what is copied "
                     "besides the projects' lists (ALSO=card-queue/usage.log, say)") from None
    except (OSError, UnicodeDecodeError) as error:
        raise Failed(f"{SETTINGS} cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None
    lines = list(_settings_lines(text))
    never = tuple(path for _, key, path in lines if key == "NEVER")
    if not never:
        raise Failed(f"{SETTINGS} has no NEVER line: name at least one thing that is never copied")
    for number, key, path in lines:
        bar = under(path, never)
        if key == "ALSO" and bar:
            raise Failed(f"{SETTINGS}: line {number}: ALSO: {path} is never copied: NEVER={bar}")
    return Settings(never, tuple(path for _, key, path in lines if key == "ALSO"))


def read_list(text, project, never):
    """The paths, from /data/work, that a project's backup.list names; a Failed that names a wrong line."""
    paths = []
    for number, line in enumerate(map(str.strip, text.splitlines()), 1):
        if not line or line.startswith("#"):
            continue
        path = line.rstrip("/") if line.strip("/") else line
        if not _plain(path):
            raise Failed(f"line {number}: '{line}' is not a path inside the project's own folder, such as results")
        first = path.split("/")[0]
        if first in NOT_WORK:
            others = [name for name in NOT_WORK if name != first]
            raise Failed(f"line {number}: {path}: {first} is never copied (nor are {', '.join(others[:-1])} and {others[-1]})")
        bar = under(f"{project}/{path}", never)
        if bar:
            raise Failed(f"line {number}: {path}: never copied, by {SETTINGS} (NEVER={bar})")
        paths.append(f"{project}/{path}")
    return paths


def disk_of(facts):
    """The disk that a file or folder is on, from its stat."""
    return facts.st_dev


class OtherDisk(OSError):
    """A path that leads onto another disk than the work disk."""


class Work:
    """The work disk, opened once: all is reached from that opening, part by part, never through a link or onto another disk."""

    def __init__(self):
        try:
            self.top = os.open(cleanroomchecks.at(WORK), FOLDER)
        except OSError as error:
            raise Failed(f"{WORK} cannot be opened: {error.strerror}") from None
        self.disk = disk_of(os.fstat(self.top))

    @contextlib.contextmanager
    def _folder(self, path):
        """The folder at this path, opened for as long as it is needed."""
        now = os.dup(self.top)
        try:
            for part in path.split("/") if path else []:
                inner = os.open(part, FOLDER, dir_fd=now)
                os.close(now)
                now = inner
                if disk_of(os.fstat(now)) != self.disk:
                    raise OtherDisk(errno.EXDEV, "it is on another disk")
            yield now
        finally:
            os.close(now)

    def _facts(self, path):
        """The stat of what is at this path, a link's own; an OSError if a part of the way is a link, or is not there."""
        above, _, name = path.rpartition("/")
        with self._folder(above) as folder:
            return os.stat(name, dir_fd=folder, follow_symlinks=False)

    def open(self, path):
        """Open a file for reading; an OSError if it is a link, reached through one, no plain file, or on another disk."""
        above, _, name = path.rpartition("/")
        with self._folder(above) as folder:
            file = os.open(name, FILE, dir_fd=folder)
        facts = os.fstat(file)
        if stat.S_ISREG(facts.st_mode) and disk_of(facts) == self.disk:
            return file
        os.close(file)
        raise OtherDisk(errno.EXDEV, "it is no plain file of the work disk")

    def _tops(self):
        """The folders at the top of the work disk: with a current release, and without."""
        with_release, without = [], []
        for name in sorted(os.listdir(self.top)):
            if not stat.S_ISDIR(self._facts(name).st_mode):
                continue
            try:
                self._facts(f"{name}/current")
                with_release.append(name)
            except OSError:
                without.append(name)
        return with_release, without

    def projects(self):
        """The projects: the folders with a current release."""
        return self._tops()[0]

    def others(self):
        """The other folders."""
        return self._tops()[1]

    def list_of(self, project):
        """The text of the project's backup.list, None if its release has none; a Failed if it cannot be read."""
        with self._folder(project) as folder:
            try:
                target = os.readlink("current", dir_fd=folder)
            except OSError as error:
                raise Failed(f"its current cannot be read: {error.strerror}") from None
        if not RELEASE.fullmatch(target):
            raise Failed(f"its current points to {target}, which is no release of its own")
        try:
            with os.fdopen(self.open(f"{project}/{target}/{LIST}"), encoding="utf-8") as file:
                return file.read()
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError) as error:
            raise Failed(f"its {LIST} cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None

    def absent(self, paths):
        """Which of these paths are not there."""
        gone = []
        for path in paths:
            try:
                self._facts(path)
            except OSError:
                gone.append(path)
        return gone

    def is_gone(self, path):
        """Whether nothing is at this path any more, by a look there; False too when that cannot be told."""
        try:
            self._facts(path)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return False

    def look(self, paths, never):
        """Look at everything these paths hold; a Found."""
        found, seen = Found(), {}
        for path in paths:
            self._look_at(path, never, found, seen)
        found.items = [seen[path] for path in sorted(seen)]
        for kind in ("missing", "links", "special", "barred", "elsewhere", "unread"):
            setattr(found, kind, sorted(set(getattr(found, kind))))
        return found

    def _look_at(self, path, never, found, seen):
        """Look at one path, and at what is in it if it is a folder."""
        if under(path, never):
            found.barred.append(path)
            return
        try:
            facts = self._facts(path)
        except OtherDisk:
            found.elsewhere.append(path)
            return
        except FileNotFoundError:
            found.missing.append(path)
            return
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.ENOTDIR):         # a part of the way is a link
                found.links.append(path)
            else:
                found.unread.append((path, error.strerror))
            return
        if stat.S_ISLNK(facts.st_mode):
            found.links.append(path)
        elif disk_of(facts) != self.disk:
            found.elsewhere.append(path)
        elif stat.S_ISREG(facts.st_mode):
            seen[path] = Item(path, facts.st_size, facts.st_mtime_ns, facts.st_mode & 0o777)          # no setuid, setgid or sticky bit: the copy is root's, and would run as root
        elif stat.S_ISDIR(facts.st_mode):
            try:
                with self._folder(path) as folder:
                    names = os.listdir(folder)
            except OSError as error:
                found.unread.append((path, error.strerror))
                return
            for name in sorted(names):
                self._look_at(f"{path}/{name}", never, found, seen)
        else:
            found.special.append(path)
