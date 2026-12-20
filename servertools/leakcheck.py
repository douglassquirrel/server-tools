"""leak-check: whether a word is anywhere on this machine after a private session, in its memory or on its disks, and what was written to the disks that are kept since the machine
started. It proves itself each time: it puts a word of its own in each place, and the search counts only if it finds them all. PLAN.md, Settled 180."""
import argparse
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

from servertools import leaksearch

ROOT = ""                    # before every path that is read: "" but in tests
WORD = re.compile(r"[A-Za-z0-9_-]{8,64}")
IN_MEMORY = ("tmpfs", "ramfs")
# What the kernel shows as files and keeps nowhere, and overlays, whose parts are looked at where they lie.
NO_FILES = ("proc", "sysfs", "devtmpfs", "devpts", "cgroup", "cgroup2", "securityfs", "debugfs", "tracefs", "bpf", "pstore", "mqueue", "hugetlbfs", "configfs", "fusectl", "efivarfs",
            "autofs", "binfmt_misc", "nsfs", "rpc_pipefs", "overlay")
OWN_PLACES = ("/data/work", "/var/log", "/var/tmp", "/tmp", "/dev/shm")
SMALL = "/run/credentials"   # where systemd mounts a small folder in memory for each service
NOTED = 5                    # how many files that could not be unpacked are named

DESCRIPTION = """\
leak-check search [--not-in FOLDER]... [--raw DEVICE]...
leak-check written [--not-in FOLDER]...

search   Is a word anywhere on this machine? Looks in every disk of it, in memory kept as files (/tmp, /run, the layer over a read-only disk), in swap and in the journal, at the
         names and in the files, packed ones too. The words are never arguments: the command log and sudo would write them down, and they would then be found. Type one when asked,
         or give a file of them, one a line: sudo leak-check search < FILE
written  What was written since the machine started to the disks that are kept.

At the machine itself, as root."""
EXIT_CODES = """\
exit codes:
  0  search: the word is nowhere; written: nothing was written
  1  search: a word was found; written: something was written
  2  bad arguments
  3  search: not complete: something could not be looked at, or the check did not find its own word
  4  refused: nothing was looked at"""

Mount = namedtuple("Mount", "place device kind number root")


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
        found[place] = Mount(place, rest[1], rest[0], words[2], words[3])
    return found


def is_in(path, folders):
    """Whether a path is one of the folders, or under one."""
    return any(path == folder or path.startswith(folder.rstrip("/") + "/") for folder in folders)


def choose(mounts, left_out):
    """The places to look in, each disk once, and what is said of those that are no disk of this machine."""
    looked, strange, whole = [], [], {mount.number for mount in mounts.values() if mount.root == "/"}
    for mount in sorted(mounts.values()):
        if is_in(mount.place, left_out) or mount.kind in NO_FILES:
            continue
        if not mount.device.startswith("/dev/") and mount.kind not in IN_MEMORY:
            strange.append(f"not looked at: {mount.place} ({mount.kind}, no disk of this machine)")
        elif mount.root == "/" and mount.number in whole:
            whole.discard(mount.number)      # the same disk mounted again elsewhere is passed over
            looked.append(mount)
        elif mount.number not in {other.number for other in mounts.values() if other.root == "/"}:
            looked.append(mount)             # only a folder of that disk is mounted
    return looked, strange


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

    def __init__(self, words, source):
        self.words, self.source = words, source
        self.hits, self.unread, self.packed = {}, [], []
        self.files, self.size = 0, 0

    def found(self, path, hits):
        for number, how in hits:
            self.hits.setdefault(path, {}).setdefault(number, set()).add(how)

    def look_at(self, path, entry):
        """Look at one path: its name, where it leads if it is a link, and what it holds if it is a file."""
        names = entry.name + (os.readlink(entry.path) if entry.is_symlink() else "")
        self.found(path, [(number, "in its name") for number, word in enumerate(self.words) if word in names])
        if not entry.is_file(follow_symlinks=False):
            return
        here = entry.stat(follow_symlinks=False)
        if (here.st_dev, here.st_ino) == self.source:
            return
        self.files += 1
        found = leaksearch.look(entry.path, self.words)
        self.size += found.size
        self.found(path, found.hits)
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


def look_in(search, place, mounts, left_out):
    """Look at all that is in one place."""
    for path, entry in walk(place, mounts, left_out, search.unread):
        try:
            search.look_at(path, entry)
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
        say(f"ok: the check itself: it found its own word in all {len(own.put)} places and forms it had put it in")
    the_word = "the word" if len(words) == 1 else "a word"
    if places:
        say(f"search NOT passed: {counted(places, 'place')} {'holds' if places == 1 else 'hold'} a word")
        return 1
    if missed or search.unread:
        say(f"search NOT complete: {the_word} was not found, but not everything could be looked at")
        return 3
    say(f"search passed: {'the word is' if len(words) == 1 else 'the words are'} nowhere in the {counted(search.files, 'file')} and {search.size / 2**30:.1f} GiB looked at")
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


def swap_disks():
    """The disks, or parts of them, that are used as swap; a swap file is found as a file."""
    rows = [line.split() for line in _read("/proc/swaps").splitlines()[1:]]
    return [row[0] for row in rows if len(row) > 1 and row[1] == "partition"]


def do_search(left_out, raw):
    """Look for the words everywhere; the exit code."""
    mounts = read_mounts()
    looked, strange = choose(mounts, left_out)
    disks = [*raw, *(disk for disk in swap_disks() if disk not in raw)]
    words, source = read_words()
    own = _OwnWord()
    search = _Search([*words, own.word], source)
    places = [mount.place for mount in looked if not is_in(mount.place, [SMALL])]
    small = len(looked) - len(places)
    say(f"looking in {', '.join(places)}" + (f", and {counted(small, 'place')} under {SMALL}" if small else "") + (f", and at the whole of {', '.join(disks)}" if disks else ""))
    try:
        own.put_in([place for place in OWN_PLACES if os.path.isdir(ROOT + place) and not is_in(place, left_out)])
        for mount in looked:
            look_in(search, mount.place, mounts, left_out)
        for disk in disks:
            search.look_at_disk(disk)
    except KeyboardInterrupt:
        print("leak-check: stopped by hand: the search is not complete", file=sys.stderr)
        return 3
    finally:
        own.take_away()
    return _report(search, own, [f"not looked at, as asked: {folder}" for folder in left_out] + strange)


def _moment(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def kept_disks(mounts, left_out):
    """The disks of the machine itself that outlive a restart."""
    return [mount for mount in choose(mounts, left_out)[0] if mount.kind not in IN_MEMORY]


def written_since(moment, left_out):
    """What was written to the kept disks since a moment: the files, each with its time, and what could not be read."""
    mounts = read_mounts()
    found, unread = [], []
    for mount in kept_disks(mounts, left_out):
        for path, entry in walk(mount.place, mounts, left_out, unread):
            if entry.is_dir(follow_symlinks=False):
                continue
            try:
                changed = os.lstat(entry.path).st_ctime
            except OSError:
                continue
            if changed >= moment:
                found.append((path, changed))
    return sorted(found), unread


def written_lines(found, unread):
    """What written_since found, a line each."""
    return [*(f"{_moment(changed)} {shown(path, [])}" for path, changed in found), *(f"NOT OK: {shown(path, [])} cannot be read: {why}" for path, why in unread)]


def do_written(left_out):
    """Say what was written since the machine started to the disks that are kept; the exit code."""
    started = int(re.search(r"^btime (\d+)$", _read("/proc/stat"), re.MULTILINE)[1])
    found, unread = written_since(started, left_out)
    number = counted(len(found), "file") if found else "nothing"
    say(f"written since the start, {_moment(started)}, and kept: {number} on {', '.join(mount.place for mount in kept_disks(read_mounts(), left_out)) or 'no disk'}")
    for line in written_lines(found, unread):
        say(line)
    return 1 if found or unread else 0


def build_parser():
    parser = argparse.ArgumentParser(prog="leak-check", usage="leak-check search|written [--not-in FOLDER]... [--raw DEVICE]...", description=DESCRIPTION, epilog=EXIT_CODES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb, words in (("search", "whether a word is anywhere on this machine"), ("written", "what was written since the start to the disks that are kept")):
        one = verbs.add_parser(verb, help=words, allow_abbrev=False)
        one.add_argument("--not-in", metavar="FOLDER", action="append", default=[], help="a folder, or a whole disk by its place, to leave out, such as the private drive's")
        if verb == "search":
            one.add_argument("--raw", metavar="DEVICE", action="append", default=[], help="read a whole disk too, such as /dev/nvme1n1, for what deleted files left; it takes long")
    return parser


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
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        if os.geteuid() != 0:
            raise Refused("it needs root: run it with sudo in front")
        _check_places(args.not_in, getattr(args, "raw", []))
        return do_search(args.not_in, args.raw) if args.verb == "search" else do_written(args.not_in)
    except Refused as refused:
        print(f"leak-check: {refused}; nothing was looked at", file=sys.stderr)
        return 4
