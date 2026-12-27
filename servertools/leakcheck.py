"""leak-check: whether a word is anywhere on this machine after a private session, in its memory or on its disks, and what was written to the disks that are kept since the machine
started. It proves itself each time: it puts a word of its own in each place, and the search counts only if it finds them all. PLAN.md, Settled 180."""
import argparse
import calendar
import contextlib
import gzip
import io
import lzma
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import namedtuple
from getpass import getpass

from servertools import leaksearch, leakwatch

ROOT = ""                    # before every path that is read: "" but in tests
WORD = re.compile(r"[A-Za-z0-9_-]{8,64}")
IN_MEMORY = ("tmpfs", "ramfs")
# What the kernel shows as files and keeps nowhere, and overlays, whose parts are looked at where they lie.
NO_FILES = ("proc", "sysfs", "devtmpfs", "devpts", "cgroup", "cgroup2", "securityfs", "debugfs", "tracefs", "bpf", "pstore", "mqueue", "hugetlbfs", "configfs", "fusectl", "efivarfs",
            "autofs", "binfmt_misc", "nsfs", "rpc_pipefs", "overlay")
OWN_PLACES = ("/data/work", "/var/log", "/var/tmp", "/tmp", "/dev/shm")
SMALL = "/run/credentials"   # where systemd mounts a small folder in memory for each service
CTIME_KINDS = ("ext4",)      # disks whose change time --since may trust; memory (a map written through keeps its first ctime) and FAT (which keeps none) are read whole
DATES_ALONE = ("vfat", "msdos", "exfat")
MARGIN = 600                 # --since spares only what changed this long before TIME: for a clock that is behind, and a page written out late
NOTED = 5                    # how many files that could not be unpacked are named
USED_A_RING = "used io_uring, through which it can write files that strace does not see"

DESCRIPTION = """\
leak-check search [--not-in FOLDER]... [--raw DEVICE]... [--since TIME]
leak-check written [--not-in FOLDER]...
leak-check watch --only-in FOLDER [--only-in FOLDER]... -- COMMAND [ARGUMENT]...

search   Is a word anywhere on this machine? Looks in every disk of it, in memory kept as files (/tmp, /run, the layer over a read-only disk), in swap and in the journal, at the
         names and in the files, packed ones too. The words are never arguments: the command log and sudo would write them down, and they would then be found. Type one when asked,
         or give a file of them, one a line: sudo leak-check search < FILE
written  What was written since the machine started to the disks that are kept.
watch    Runs a command, and names every path that it, or a program it started, wrote outside the folders given, also what it deleted again, which search cannot see. What a service does
         for the command (card, a page, the journal) is not seen: look with search as well.

At the machine itself, as root."""
EXIT_CODES = """\
exit codes:
  0  search: the word is nowhere (with --since: in what was read, which a last line "search of what changed since TIME passed" says); written: nothing was written; watch: the command wrote only in the folders given
  1  search: a word was found; written: something was written, or a place that can be written was not looked at; watch: the command wrote elsewhere
  2  bad arguments
  3  search: not complete: something could not be looked at, or the check did not find its own word; watch: not complete: the command failed, wrote in a sandbox, used io_uring, or left no record
  4  refused: nothing was looked at"""

Mount = namedtuple("Mount", "place device kind number root writable")


class Refused(Exception):
    """Nothing can be looked at: why, in words."""


def say(line):
    print(f"leak-check: {line}", flush=True)


def is_disk(path):
    """Whether a path is a disk or a part of one."""
    try:
        return stat.S_ISBLK(os.stat(ROOT + path).st_mode)
    except OSError:
        return False


def _read(path):
    try:
        with open(ROOT + path, encoding="utf-8", errors="surrogateescape") as file:
            return file.read()
    except OSError as error:
        raise Refused(f"{path} cannot be read: {error.strerror}") from None


def read_mounts():
    """What is mounted, by its place: the last one, where several are."""
    found = {}
    for line in _read("/proc/self/mountinfo").splitlines():
        first, _, last = line.partition(" - ")
        words, rest = first.split(), last.split()
        place = re.sub(r"\\([0-7]{3})", lambda code: chr(int(code[1], 8)), words[4])
        writable = "ro" not in ",".join([words[5], *rest[2:3]]).split(",")          # the mount's own options, and those of what is mounted
        found[place] = Mount(place, rest[1], rest[0], words[2], words[3], writable)
    return found


def is_elsewhere(device, kind):
    """Whether what is mounted keeps files in a place that cannot be told to be a disk of this machine, and so is not looked at: ZFS, a network folder, one that a virtual machine's host shares."""
    return not device.startswith("/dev/") and kind not in IN_MEMORY and kind not in NO_FILES


def elsewhere(mounts, left_out):
    """Those mounts, but for the places left out."""
    return [mount for mount in sorted(mounts.values()) if is_elsewhere(mount.device, mount.kind) and not is_in(mount.place, left_out)]


def _of_no_disk(mount):
    return f"{mount.place} ({mount.kind}, no disk of this machine)"


def is_in(path, folders):
    """Whether a path is one of the folders, or under one."""
    return any(path == folder or path.startswith(folder.rstrip("/") + "/") for folder in folders)


def choose(mounts, left_out):
    """The places to look in, each disk once."""
    looked, whole = [], {mount.number for mount in mounts.values() if mount.root == "/"}
    for mount in sorted(mounts.values()):
        if is_in(mount.place, left_out) or mount.kind in NO_FILES or is_elsewhere(mount.device, mount.kind):
            continue
        if mount.root == "/" and mount.number in whole:
            whole.discard(mount.number)      # the same disk mounted again elsewhere is passed over
            looked.append(mount)
        elif mount.number not in {other.number for other in mounts.values() if other.root == "/"}:
            looked.append(mount)             # only a folder of that disk is mounted
    return looked


def walk(place, mounts, left_out, unread):
    """Every path in a place, with what it is, without going into what is mounted there or left out."""
    folders = [place]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(ROOT + folder) as entries:
                held = sorted(entries, key=lambda entry: entry.name)
        except FileNotFoundError:
            continue
        except OSError as error:
            unread.append((folder, error.strerror))
            continue
        below = []
        for entry in held:
            path = os.path.join(folder, entry.name)
            if is_in(path, left_out):
                continue
            yield path, entry
            if entry.is_dir(follow_symlinks=False) and path not in mounts:
                below.append(path)
        folders += reversed(below)


class _Search:
    """One search: the words, what was found and what could not be looked at."""

    def __init__(self, words, source, since=None, swap_files=frozenset()):
        self.words, self.source, self.since, self.swap_files = words, source, since, swap_files
        self.hits, self.unread, self.packed = {}, [], []
        self.files, self.size = 0, 0
        self.older = [0, 0]                   # files whose reading --since spared, and their bytes

    def found(self, path, hits):
        for number, how in hits:
            self.hits.setdefault(path, {}).setdefault(number, set()).add(how)

    def is_older(self, entry):
        """Whether --since spares the reading of this plain file, on a disk that keeps a ctime: its change time, which a program cannot set back as it can the modification time,
        is before the moment given, less the margin for a clock that is behind. A swap file never is: the kernel writes into it and leaves its ctime. Counted."""
        held = os.lstat(entry.path)
        if (held.st_dev, held.st_ino) in self.swap_files or held.st_ctime >= self.since - MARGIN:
            return False
        self.older = [self.older[0] + 1, self.older[1] + held.st_size]
        return True

    def left_out(self):
        """What --since spared, in words."""
        files, size = self.older
        return (f"not read, as asked: {counted(files, 'file')} on {', '.join(CTIME_KINDS)} whose ctime is before {_moment(self.since - MARGIN)} (ten minutes before "
                f"{_moment(self.since)}, for a clock that is behind), {size / 2**30:.1f} GiB: this search says nothing of what is in {'it' if files == 1 else 'them'}; "
                "every name, and all on other kinds of disk and in memory, was looked at")

    def look_at(self, path, entry, by_age=False):
        """Look at one path: its name, where it leads if it is a link, and what it holds if it is a file. by_age: on a disk where --since may spare the reading of an old file."""
        names = entry.name + (os.readlink(entry.path) if entry.is_symlink() else "")
        self.found(path, [(number, "in its name") for number, word in enumerate(self.words) if word in names])
        if not entry.is_file(follow_symlinks=False):
            return
        here = entry.stat(follow_symlinks=False)
        if (here.st_dev, here.st_ino) == self.source or (by_age and self.is_older(entry)):
            return
        self.files += 1
        found = leaksearch.look(entry.path, self.words)
        self.size += found.size
        self.found(path, found.hits)
        if found.unread:
            self.unread.append((path, found.unread))
        if not found.unpacked:
            self.packed.append(path)

    def look_at_disk(self, device):
        """Read a disk, or a part of one, from its first byte to its last: what deleted files left is there too."""
        try:
            with open(ROOT + device, "rb") as disk:
                hits, size = leaksearch.search(disk, leaksearch.forms(self.words))
        except OSError as error:
            self.unread.append((device, error.strerror))
            return
        self.size += size
        self.found(f"the disk {device}", [(number, f"from byte {at}" + (f", {how}" if how else "")) for (number, how), at in hits.items()])


def look_in(search, place, mounts, left_out, by_age=False):
    """Look at all that is in one place. by_age: it is a disk where --since may spare the reading of an old file."""
    for path, entry in walk(place, mounts, left_out, search.unread):
        try:
            search.look_at(path, entry, by_age)
        except FileNotFoundError:
            pass                             # gone while the search went on
        except (leaksearch.Unread, OSError) as error:
            if not isinstance(error.__cause__, FileNotFoundError):
                search.unread.append((path, getattr(error, "strerror", None) or str(error)))


def _tail(path):
    """A path from the check's own folder on: a folder under a read-only disk's layer is found at its place in the layer, not where it was made."""
    return path[path.find("/leak-check-"):]


class _OwnWord:
    """The check's own word: put in each place in each form, found again by the search, and taken away."""

    def __init__(self):
        self.word = f"own-{secrets.token_hex(12)}"
        self.folders, self.put, self.notes = [], {}, []

    def put_in(self, places):
        """Put it in every form in the first place that can be written to, as text in the others, and in the journal."""
        every = True
        for place in places:
            try:
                folder = tempfile.mkdtemp(prefix="leak-check-", dir=ROOT + place)
            except OSError as error:
                self.notes.append(f"the check itself: no word put in {place}: {error.strerror}")
                continue
            self.folders.append(folder)
            for form, name, data in self._forms() if every else self._forms()[:1]:
                with open(os.path.join(folder, name), "wb") as file:
                    file.write(data)
                how = "in its name" if form == "its name" else None
                self.put[(_tail(os.path.join(folder, name)), how)] = f"{form} in {place}"
            every = False
        self._tell_the_journal()
        os.sync()

    def _forms(self):
        text = f"a line with {self.word} in it\n".encode()
        held = io.BytesIO()
        with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("text", text)
        return [("text", "text", text), ("its name", self.word, b""), ("UTF-16", "utf-16", text.decode().encode("utf-16")), ("hex", "hex", self.word.encode().hex().upper().encode()),
                ("gz", "gz", gzip.compress(text)), ("xz", "xz", lzma.compress(text)), ("zip", "zip", held.getvalue())]

    def _tell_the_journal(self):
        """A line for the journal, long enough that the journal packs it."""
        self.put[("journal", None)] = "the journal"
        try:
            for argv, line in ((["logger", "--size", "8KiB", "--tag", "leak-check"], f"{'a test line of leak-check, ' * 40}{self.word}\n"), (["journalctl", "--sync"], "")):
                subprocess.run(argv, input=line, capture_output=True, text=True, check=False)
        except OSError:
            pass                             # it is then not found in the journal, which is said

    def missed(self, hits, number):
        """Where it was put and not found, in words."""
        paths = [path for path, words in hits.items() if number in words]
        found = {(_tail(path), how) for path in paths for how in hits[path][number]}
        journal = any(path.endswith((".journal", ".journal~")) for path in paths)
        return [words for (path, how), words in self.put.items()
                if not (journal if path == "journal" else (path, how) in found if how else any(at == path and form != "in its name" for at, form in found))]

    def take_away(self):
        for folder in self.folders:
            shutil.rmtree(folder, ignore_errors=True)
            if os.path.exists(folder):
                print(f"leak-check: {folder} could not be taken away: it holds only a test word of this check", file=sys.stderr)


def shown(path, words):
    """A path as it is said: without the words, which a recording of the terminal would keep, and in one line."""
    for number, word in enumerate(words):
        path = path.replace(word, f"[word {number + 1}]")
    return "".join(letter if letter.isprintable() else letter.encode("unicode_escape", "surrogatepass").decode() for letter in path)


def counted(number, thing):
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def _report(search, own, notes):
    """Say what was found, and how far the search can be trusted; the exit code."""
    words, own_number = search.words[:-1], len(search.words) - 1
    places = 0
    for path, hits in search.hits.items():
        kept = {number: hows for number, hows in hits.items() if number != own_number}
        places += bool(kept)
        for number, hows in sorted(kept.items()):
            how = " and ".join(how or "as it is" for how in sorted(hows))
            say(f"NOT OK: word {number + 1}: {shown(path, words)}" + (f", {how}" if hows != {""} else ""))
    for path, why in search.unread:
        say(f"NOT OK: {shown(path, words)} cannot be read: {why}")
    for note in notes + own.notes:
        say(f"to note: {note}")
    if search.packed:
        more = f" and {len(search.packed) - NOTED} more" if len(search.packed) > NOTED else ""
        one = len(search.packed) == 1
        say(f"to note: {counted(len(search.packed), 'packed file')} could not be unpacked, and {'was looked at as it is' if one else 'were looked at as they are'}: "
            f"{', '.join(shown(path, words) for path in search.packed[:NOTED])}{more}")
    missed = own.missed(search.hits, own_number)
    for where in missed:
        say(f"NOT OK: the check itself: it did not find its own word in {where}")
    if not missed:
        by_time = "" if search.since is None else ", in files made just now: this does not prove the choice by time"
        say(f"ok: the check itself: it found its own word in all {len(own.put)} places and forms it had put it in{by_time}")
    the_word = "the word" if len(words) == 1 else "a word"
    if places:
        say(f"search NOT passed: {counted(places, 'place')} {'holds' if places == 1 else 'hold'} a word")
        return 1
    if missed or search.unread:
        say(f"search NOT complete: {the_word} was not found, but not everything could be looked at")
        return 3
    head = "search passed" if search.since is None else f"search of what changed since {_moment(search.since)} passed"      # a program reading "search passed" takes it for the whole
    say(f"{head}: {'the word is' if len(words) == 1 else 'the words are'} nowhere in the {counted(search.files, 'file')} and {search.size / 2**30:.1f} GiB looked at")
    return 0


def read_words():
    """The words to look for, and the file they came from, if it is one, by its numbers."""
    if sys.stdin.isatty():
        return [_word(getpass("The word to look for (nothing is shown as you type): ").strip(), 1)], None
    words = [_word(line.strip(), number) for number, line in enumerate(sys.stdin, 1) if line.strip()]
    if not words:
        raise Refused("no word to look for: type one, or give a file of them, one a line, with < FILE")
    try:
        held = os.fstat(sys.stdin.fileno())
    except (OSError, ValueError):
        return words, None
    return words, (held.st_dev, held.st_ino)


def _word(text, number):
    if not WORD.fullmatch(text):
        raise Refused(f"line {number} is not a word that can be looked for: 8 to 64 letters, digits, - and _")
    return text


def _swaps(kind):
    rows = [line.split() for line in _read("/proc/swaps").splitlines()[1:]]
    return [row[0] for row in rows if len(row) > 1 and row[1] == kind]


def swap_disks():
    """The disks, or parts of them, that are used as swap; a swap file is found as a file."""
    return _swaps("partition")


def swap_files():
    """The swap files, by device and inode: --since never spares their reading."""
    held = set()
    for path in _swaps("file"):
        with contextlib.suppress(OSError):
            found = os.stat(ROOT + path)
            held.add((found.st_dev, found.st_ino))
    return frozenset(held)


def do_search(left_out, raw, since=None):
    """Look for the words everywhere; the exit code."""
    mounts = read_mounts()
    looked, strange = choose(mounts, left_out), [f"not looked at: {_of_no_disk(mount)}" for mount in elsewhere(mounts, left_out)]
    disks = [*raw, *(disk for disk in swap_disks() if disk not in raw)]
    words, source = read_words()
    own = _OwnWord()
    search = _Search([*words, own.word], source, since, swap_files() if since is not None else frozenset())
    places = [mount.place for mount in looked if not is_in(mount.place, [SMALL])]
    small = len(looked) - len(places)
    say(f"looking in {', '.join(places)}" + (f", and {counted(small, 'place')} under {SMALL}" if small else "") + (f", and at the whole of {', '.join(disks)}" if disks else ""))
    try:
        own.put_in([place for place in OWN_PLACES if os.path.isdir(ROOT + place) and not is_in(place, left_out)])
        for mount in looked:
            look_in(search, mount.place, mounts, left_out, since is not None and mount.kind in CTIME_KINDS)
        for disk in disks:
            search.look_at_disk(disk)
    except KeyboardInterrupt:
        print("leak-check: stopped by hand: the search is not complete", file=sys.stderr)
        return 3
    finally:
        own.take_away()
    return _report(search, own, [f"not looked at, as asked: {folder}" for folder in left_out] + strange + ([search.left_out()] if since is not None else []))


def _moment(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def kept_disks(mounts, left_out):
    """The disks of the machine itself that outlive a restart."""
    return [mount for mount in choose(mounts, left_out) if mount.kind not in IN_MEMORY]


def _files_and_folders(mount, mounts, left_out, unread):
    """Every path of a disk with whether it is a folder, its top first. What is mounted in it is a disk of its own."""
    yield mount.place, True
    for path, entry in walk(mount.place, mounts, left_out, unread):
        if path not in mounts:
            yield path, entry.is_dir(follow_symlinks=False)


def written_since(moment, left_out):
    """What was written to the kept disks since a moment, each path with its time, a folder's with a / at its end; and what could not be read. A folder's own time tells of a file that was made there and deleted again, which is not gone from an unencrypted disk."""
    mounts = read_mounts()
    found, unread = [], []
    for mount in kept_disks(mounts, left_out):
        for path, is_folder in _files_and_folders(mount, mounts, left_out, unread):
            try:
                facts = os.lstat(ROOT + path)
            except FileNotFoundError:          # gone since it was listed: its folder's time says so
                continue
            except OSError as error:
                unread.append((path, error.strerror))
                continue
            changed = max(facts.st_ctime, facts.st_mtime) if mount.kind in DATES_ALONE else facts.st_ctime
            if changed >= moment:
                found.append((f"{path.rstrip('/')}/" if is_folder else path, changed))
    return sorted(found), unread


def not_told(left_out):
    """What written_since cannot tell, in words, a line each: first what is only to be noted (disks with FAT keep no time of a change; a place that it does not look at and that cannot be written), then the places that it does not look at and that can be written: with one of those it is not known that nothing was."""
    mounts = read_mounts()
    places = [mount.place for mount in kept_disks(mounts, left_out) if mount.kind in DATES_ALONE]
    dates = [f"on {', '.join(places)} only the files' own dates can be looked at (FAT keeps no time of a change): one that was put there with its old date is not seen"] if places else []
    passed_over = elsewhere(mounts, left_out)
    return ([*dates, *(f"not looked at: {_of_no_disk(mount)}" for mount in passed_over if not mount.writable)],
            [f"NOT looked at: {_of_no_disk(mount)}, which can be written: what was written there is not known" for mount in passed_over if mount.writable])


def written_lines(found, unread):
    """What written_since found, a line each."""
    changes = [f"{_moment(changed)} {shown(path, [])}" + (": something in this folder was made, renamed or taken away, or its rights were changed" if path.endswith("/") else "") for path, changed in found]
    return [*changes, *(f"NOT OK: {shown(path, [])} cannot be read: {why}" for path, why in unread)]


def _how_many(found):
    """How many files and folders written_since found, in words."""
    folders = sum(path.endswith("/") for path, _ in found)
    said = [counted(number, thing) for number, thing in ((len(found) - folders, "file"), (folders, "folder")) if number]
    return " and ".join(said) or "nothing"


def do_written(left_out):
    """Say what was written since the machine started to the disks that are kept; the exit code."""
    started = int(re.search(r"^btime (\d+)$", _read("/proc/stat"), re.MULTILINE)[1])
    found, unread = written_since(started, left_out)
    say(f"written since the start, {_moment(started)}, and kept: {_how_many(found)} on {', '.join(mount.place for mount in kept_disks(read_mounts(), left_out)) or 'no disk'}")
    notes, unknown = not_told(left_out)
    for line in [*written_lines(found, unread), *(f"NOT OK: {line}" for line in unknown), *(f"to note: {note}" for note in notes)]:
        say(line)
    return 1 if found or unread or unknown else 0


def _where_in_dev(path):
    """Where what was written under /dev lies: a file there is in memory, and a disk keeps what is written to it; None for the other devices."""
    if is_disk(path):
        return "the disk itself"
    try:
        return None if stat.S_ISCHR(os.stat(ROOT + path).st_mode) else "in memory"
    except OSError:
        return "in memory"                   # gone again, as a device seldom is


def _where(path, mounts):
    """Where a path lies, in words; None for what the kernel shows as files and keeps nowhere."""
    kind = mounts[max((place for place in mounts if is_in(path, [place])), key=len)].kind
    if kind == "overlay":
        return "on a disk or in the layer over it"
    if kind == "devtmpfs":
        return _where_in_dev(path)
    if kind in NO_FILES:
        return None
    return "in memory" if kind in IN_MEMORY else "on a disk"


def _really(path):
    """A path with the links on the way to it followed."""
    above, name = os.path.split(path)
    real = os.path.realpath(ROOT + above)
    top = os.path.realpath(ROOT) if ROOT else ""
    return os.path.join(real[len(top):] if real.startswith(top + "/") else above, name)


def _start_folder():
    """The folder that the command is started in, with the links on the way to it followed."""
    try:
        here, top = os.getcwd(), os.path.realpath(ROOT) if ROOT else ""
    except FileNotFoundError:
        raise Refused("the folder you are in is not there any more: go to another one") from None
    return here[len(top):] if here.startswith(top + "/") else here


def _rings(rings):
    """The rings that io_uring was set up with, in words: their size and flags, so that a reader can tell one kind from another (libuv's for its event list, one for files)."""
    def one(size, flags, often):
        count = "a ring" if often == 1 else f"{often} rings"
        size = f"of {size} entries" if size is not None else "of a size not shown"
        return f"{count} {size}, " + ("no flags" if flags == "0" else "flags not shown" if flags is None else f"flags {shown(flags, [])}")
    return "; ".join(one(size, flags, often) for (size, flags), often in rings.items())


def _report_watch(written, code, only, rings):
    """Say what a command wrote outside the folders given; the exit code. rings: the io_uring rings it set up, through which it may have written what strace does not see."""
    unseen = f"{USED_A_RING}: {_rings(rings)}" if rings else ""
    mounts, folders = read_mounts(), " or ".join(only)
    written = [(os.path.normpath(path) if own else _really(path), own, often) for path, own, often in written]
    real = [(path, often) for path, own, often in written if not own]
    placed = [(path, _where(path, mounts), often) for path, often in real]
    kept = [one for one in placed if one[1]]
    elsewhere = [one for one in kept if not is_in(one[0], only)]
    unknown = [path for path, own, _ in written if own and not (path.startswith("/") and (is_in(path, only) or not _where(path, mounts)))]
    for path, where, often in elsewhere:
        say(f"NOT OK: {shown(path, [])}: {where}" + (f", {often} times" if often > 1 else ""))
    for path in unknown:
        say(f"NOT KNOWN: {shown(path, [])}: written in " + ("a sandbox, whose folders are its own" if path.startswith("/") else "a folder that is not known"))
    if elsewhere:
        if code:
            say(f"to note: the command ended with {code}")
        if unseen:
            say(f"to note: the command {unseen}")
        say(f"watch NOT passed: the command wrote {counted(len(elsewhere), 'path')} that {'is' if len(elsewhere) == 1 else 'are'} not in {folders}")
        return 1
    if code:
        if unseen:
            say(f"to note: the command {unseen}")
        seen = f"{counted(len(unknown), 'path')} may lie anywhere on this machine" if unknown else "strace saw it write no file elsewhere"
        say(f"watch NOT complete: the command ended with {code}, so it may not have done all its work; {seen}")
        return 3
    if unseen:
        say(f"watch NOT complete: the command {unseen}")
        return 3
    if unknown:
        say(f"watch NOT complete: {counted(len(unknown), 'path')} may lie anywhere on this machine; the others are in {folders}")
        return 3
    say(f"watch passed: all {len(kept)} paths that the command wrote are in {folders}" if kept else "watch passed: the command wrote no file")
    return 0


def do_watch(command, only):
    """Run a command and say what it wrote outside the folders given; the exit code."""
    start = _start_folder()
    try:
        record, code = leakwatch.follow(command, ROOT + "/run", start)
    except FileNotFoundError:
        raise Refused("strace is not on this machine: it is in Ubuntu's package strace") from None
    if not record.count:
        say("watch NOT complete: strace gave no record, so nothing is known of what the command wrote")
        return 3
    return _report_watch(record.written(), code, only, record.rings)


def _check_only(only):
    for folder in only:
        if not folder.startswith("/") or os.path.normpath(folder) != folder:
            raise Refused(f"--only-in: {folder!r} is not a whole path")
        if folder == "/":
            raise Refused("--only-in: / is the whole machine")
        if not os.path.isdir(ROOT + folder):
            raise Refused(f"--only-in: {folder} is not there")


def build_parser():
    parser = argparse.ArgumentParser(prog="leak-check", usage="leak-check search|written [--not-in FOLDER]... [--raw DEVICE]... [--since TIME] | watch --only-in FOLDER... -- COMMAND", description=DESCRIPTION, epilog=EXIT_CODES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb, words in (("search", "whether a word is anywhere on this machine"), ("written", "what was written since the start to the disks that are kept")):
        one = verbs.add_parser(verb, help=words, allow_abbrev=False)
        one.add_argument("--not-in", metavar="FOLDER", action="append", default=[], help="a folder, or a whole disk by its place, to leave out, such as the private drive's")
        if verb == "search":
            one.add_argument("--raw", metavar="DEVICE", action="append", default=[], help="read a whole disk too, such as /dev/nvme1n1, for what deleted files left; it takes long")
            one.add_argument("--since", metavar="TIME", type=_since, help="spare the reading of plain files on ext4 that have not changed since then (by their ctime, less ten minutes): for a word made up at that time, taken on this machine; names, memory and other disks are read always, and what is spared is said")
    one = verbs.add_parser("watch", help="whether a command writes only in the folders given", allow_abbrev=False)
    one.add_argument("--only-in", metavar="FOLDER", action="append", required=True, help="a folder that the command may write in, such as the private drive's")
    return parser


def _since(text):
    """The moment --since names, in seconds: a whole UTC time with its Z, as the diary writes one."""
    for form in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%MZ"):
        try:
            return calendar.timegm(time.strptime(text, form))
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"{text!r} is not a time such as 2026-12-26T13:00:00Z (UTC, with its Z)")


def _split_command(argv):
    """The arguments before --, and the command after it."""
    at = argv.index("--") if "--" in argv else len(argv)
    return argv[:at], argv[at + 1:]


def _check_places(left_out, raw):
    for folder in left_out:
        if not folder.startswith("/") or os.path.normpath(folder) != folder:
            raise Refused(f"--not-in: {folder!r} is not a whole path")
        if not os.path.lexists(ROOT + folder):
            raise Refused(f"--not-in: {folder} is not there")
    for device in raw:
        if not is_disk(device):
            raise Refused(f"--raw: {device} is not a disk")


def main(argv):
    """Run leak-check with these arguments; returns the exit code."""
    own, command = _split_command(argv)
    try:
        args = build_parser().parse_args(own)
        if (args.verb == "watch") != bool(command):
            build_parser().error("watch needs a command after --, and the other verbs take none")
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        if os.geteuid() != 0:
            raise Refused("it needs root: run it with sudo in front")
        if args.verb == "watch":
            _check_only(args.only_in)
            return do_watch(command, args.only_in)
        _check_places(args.not_in, getattr(args, "raw", []))
        since = getattr(args, "since", None)
        now = time.time()
        if since is not None and since > now:
            raise Refused(f"--since: {_moment(since)} is later than this machine's own time, {_moment(now)}: take TIME on this machine, with date -u +%Y-%m-%dT%H:%M:%SZ, "
                          "before the word is made up")
        return do_search(args.not_in, args.raw, since) if args.verb == "search" else do_written(args.not_in)
    except Refused as refused:
        print(f"leak-check: {refused}; nothing was looked at", file=sys.stderr)
        return 4
