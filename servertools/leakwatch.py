"""leak-check watch: a command run under strace, and every path that it, or a program it started, wrote, also what it deleted again. PLAN.md, "leak-check watch"; Settled 253."""
import contextlib
import os
import re
import select
import shutil
import signal
import subprocess
import tempfile
import time

OPENS = ("open", "openat", "openat2", "creat")
MAKES = ("mkdir", "mkdirat", "rename", "renameat", "renameat2", "symlink", "symlinkat", "link", "linkat", "mknod", "mknodat", "truncate")
STARTS = ("clone", "clone3", "fork", "vfork")
SPACES = ("unshare", "setns")
MOVES = ("chdir", "fchdir")
RING = "io_uring_setup"
RING_SHAPE = re.compile(r"(\d+), \{flags=([^,}]+)")       # "256, {flags=IORING_SETUP_NO_SQARRAY, sq_thread_cpu=0, ...}" (as strace writes it on Ning, model-manager-tools, 26 December 2026)
CALLS = (*OPENS, *MAKES, *STARTS, *SPACES, *MOVES, RING)
WRITES = re.compile(r"\bO_(WRONLY|RDWR|CREAT|TMPFILE)\b")
LINE = re.compile(r"(\d+)\s+(.*)")
CUT, RESUMED = " <unfinished ...>", re.compile(r"<\.\.\. \w+ resumed>(.*)")
CALL = re.compile(r"(\w+)\((.*)")
RESULT = re.compile(r"\)\s+= (-?\d+)(?:<((?:[^>\\]|\\.)*)>)?[^\")]*(?:\([^\"]*\))?$")      # ") = 3</tmp/a>(deleted)", ") = -1 ENOENT (No such file or directory)"
PATHS = re.compile(r'(?:(?:AT_FDCWD|\d+)<((?:[^>\\]|\\.)*)>, )?"((?:[^"\\]|\\.)*)"')
HERE = re.compile(r"AT_FDCWD<((?:[^>\\]|\\.)*)>")          # the process's own working folder, as strace names it
HANDLE = re.compile(r"\d+<((?:[^>\\]|\\.)*)>")
SEEN = re.compile(r"/\* (\d+) in strace's PID NS \*/")          # "= 2 /* 36227 in strace's PID NS */": the number that the lines of a sandbox's process begin with
FRONT = re.compile(r"^(\.\.?(/+|$))+")          # "../../" at the front of a name
ESCAPE = re.compile(r"\\([0-7]{1,3}|.)", re.DOTALL)
LETTERS = {"n": "\n", "t": "\t", "r": "\r", "v": "\v", "f": "\f"}


def plain(text):
    """A name as it is, from the way strace writes it out."""
    def letter(code):
        return chr(int(code[1], 8)) if code[1][0] in "01234567" else LETTERS.get(code[1], code[1])
    return ESCAPE.sub(letter, text).encode("latin-1", "replace").decode("utf-8", "surrogateescape")


def path_of(name, arguments, opened, folder):
    """The whole path that a call wrote: the file that was really opened, where strace says it. folder: where the process is; where that is not known, a name with no folder stays as it is.
    A way up ("..") stays in the path, since from a link it does not lead to the folder that holds the link; only at the front of a name it is taken off a folder that strace names, which is a real one."""
    if name in OPENS and opened and opened.startswith("/"):
        return plain(opened)
    given, last = PATHS.findall(arguments)[-1]
    name = plain(last)
    path = os.path.join(plain(given) or folder or "", name)
    if ".." not in (FRONT.sub("", name, count=1) if given else path).split("/"):
        return os.path.normpath(path)
    return path.rstrip("/")


class _Process:
    """Where a process is: its working folder, in a list that its threads share (None: not known), and whether it has a sandbox's folders of its own."""

    def __init__(self, folder, own):
        self.folder, self.own = folder, own

    def child(self, flags):
        """The process or thread that this one starts with these flags."""
        return _Process(self.folder if "CLONE_FS" in flags else list(self.folder), self.own or "CLONE_NEWNS" in flags)

    def move(self, name):
        """Go to another folder; None: to one that is not known."""
        known = name and (name.startswith("/") or self.folder[0])
        self.folder[0] = os.path.join(self.folder[0] or "", name) if known else None


class Record:
    """What strace's lines say was written, and by which processes with a sandbox's folders of their own. folder: where the command was started; None where that is not known."""

    def __init__(self, folder=None):
        self.cut, self.count = {}, 0
        self.paths = {}                       # (path, whether it is not known to be this machine's): how often
        self.processes, self.waiting = {}, {}     # by number; the calls of those whose start has not been said yet
        self.start = _Process([folder], False)
        self.rings = {}                       # (entries, flags as strace writes them, None where it showed none): how often io_uring was set up so

    @property
    def unseen(self):
        """Whether io_uring was used, whose writes strace does not see."""
        return bool(self.rings)

    def take(self, line):
        """Take one line of the record."""
        found = LINE.fullmatch(line.rstrip("\n"))
        if not found:
            return
        self.count += 1
        number, words = int(found[1]), found[2]
        if not self.processes:
            self.processes[number] = self.start
        rest = RESUMED.fullmatch(words)
        if words.endswith(CUT):
            self.cut[number] = words[:-len(CUT)]
        elif rest and number in self.cut:
            self._call(number, self.cut.pop(number) + rest[1])
        else:
            self._call(number, words)

    def _call(self, number, words):
        call = CALL.match(words)
        if not call or call[1] not in CALLS:
            return
        if number not in self.processes:
            self.waiting.setdefault(number, []).append(words)
            return
        process, result = self.processes[number], RESULT.search(words)
        name, arguments = call[1], call[2][:len(call[2]) - len(result[0])] if result else call[2]
        here = HERE.match(arguments)
        if here:
            process.folder[0] = plain(here[1])
        if result and result[1].startswith("-"):
            return
        if name in STARTS:
            if result:
                seen = SEEN.search(result[0])
                self._begin(int(seen[1] if seen else result[1]), process.child(arguments))
        elif name in SPACES:
            self._leave(process, name, arguments)
        elif name in MOVES:
            process.move(self._folder_named(name, arguments))
        elif name == RING:
            shape = RING_SHAPE.match(arguments)
            size = re.match(r"\d+", arguments)
            ring = (int(shape[1]), shape[2]) if shape else (int(size[0]) if size else None, None)
            self.rings[ring] = self.rings.get(ring, 0) + 1
        elif (name in MAKES or name == "creat" or WRITES.search(arguments)) and PATHS.search(arguments):
            path = path_of(name, arguments, result[2] if result else None, process.folder[0])
            key = (path, process.own or not path.startswith("/"))
            self.paths[key] = self.paths.get(key, 0) + 1

    def _begin(self, number, process):
        """A process whose start is known now: its calls until here are taken."""
        self.processes[number] = process
        for words in self.waiting.pop(number, ()):
            self._call(number, words)

    @staticmethod
    def _folder_named(name, arguments):
        """The folder that a chdir or an fchdir names, as it names it; None where it cannot be read."""
        found = PATHS.search(arguments) if name == "chdir" else HANDLE.match(arguments)
        return plain(found[found.lastindex]) if found else None

    @staticmethod
    def _leave(process, name, arguments):
        """A process that no longer shares its working folder, or the machine's folders."""
        if "CLONE_NEWNS" in arguments or "CLONE_FS" in arguments:
            process.folder = list(process.folder)
        if "CLONE_NEWNS" in arguments:
            process.own = True
            if name == "setns":
                process.folder[0] = None          # it is at the top of the folders that it joined

    def written(self):
        """Every path written: (path, whether it is not known to be a place of this machine, how often), in order."""
        cut, self.cut = self.cut, {}
        for number, words in cut.items():          # a call whose end never came may have been done
            self._call(number, words)
        while self.waiting:                        # a process whose start was not said may be a sandbox's
            self._begin(next(iter(self.waiting)), _Process([None], True))
        return [(path, own, often) for (path, own), often in sorted(self.paths.items())]


@contextlib.contextmanager
def _pipe_in(folder):
    """A named pipe in a folder of its own in memory, opened to read: what goes through it is kept nowhere."""
    own = tempfile.mkdtemp(prefix="leak-check-", dir=folder)
    try:
        pipe = os.path.join(own, "record")
        os.mkfifo(pipe, 0o600)
        reading = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
        try:
            yield pipe, reading
        finally:
            os.close(reading)
    finally:
        shutil.rmtree(own)


def _lines(running, reading):
    """The lines that come through the pipe until strace has ended, which it does after the last program that it follows."""
    rest = b""
    while True:
        ended = running.poll() is not None
        select.select([reading], [], [], 0.2)
        try:
            piece = os.read(reading, 1 << 16)
        except BlockingIOError:
            continue
        if piece:
            *whole, rest = (rest + piece).split(b"\n")
            yield from (line.decode("utf-8", "surrogateescape") for line in whole)
        elif ended:
            return
        else:
            time.sleep(0.01)                 # strace has not opened the pipe yet


def follow(command, folder, start):
    """Run a command under strace, its record read from a pipe in this folder; start: the folder that it is started in: (the Record, the command's exit code). An OSError if strace cannot be started."""
    record = Record(start)
    before = signal.signal(signal.SIGINT, lambda *_: None)         # Ctrl-C is the command's; what it wrote until then is still said
    try:
        with _pipe_in(folder) as (pipe, reading):
            with subprocess.Popen(["strace", "-f", "-y", "-qq", "--pidns-translation", "-e", f"trace={','.join(CALLS)}", "-o", pipe, "--", *command]) as running:
                for line in _lines(running, reading):
                    record.take(line)
            return record, running.returncode
    finally:
        signal.signal(signal.SIGINT, before)
