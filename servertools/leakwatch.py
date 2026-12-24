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
CALLS = (*OPENS, *MAKES, *STARTS, *SPACES)
WRITES = re.compile(r"\bO_(WRONLY|RDWR|CREAT|TMPFILE)\b")
LINE = re.compile(r"(\d+)\s+(.*)")
CUT, RESUMED = " <unfinished ...>", re.compile(r"<\.\.\. \w+ resumed>(.*)")
CALL = re.compile(r"(\w+)\((.*)")
RESULT = re.compile(r"\)\s+= (-?\d+)(?:<((?:[^>\\]|\\.)*)>)?[^\")]*(?:\([^\"]*\))?$")      # ") = 3</tmp/a>(deleted)", ") = -1 ENOENT (No such file or directory)"
PATHS = re.compile(r'(?:(?:AT_FDCWD|\d+)<((?:[^>\\]|\\.)*)>, )?"((?:[^"\\]|\\.)*)"')
ESCAPE = re.compile(r"\\([0-7]{1,3}|.)", re.DOTALL)
LETTERS = {"n": "\n", "t": "\t", "r": "\r", "v": "\v", "f": "\f"}


def plain(text):
    """A name as it is, from the way strace writes it out."""
    def letter(code):
        return chr(int(code[1], 8)) if code[1][0] in "01234567" else LETTERS.get(code[1], code[1])
    return ESCAPE.sub(letter, text).encode("latin-1", "replace").decode("utf-8", "surrogateescape")


def path_of(name, arguments, opened):
    """The whole path that a call wrote: the file that was really opened, where strace says it."""
    if name in OPENS and opened and opened.startswith("/"):
        return plain(opened)
    folder, last = PATHS.findall(arguments)[-1]
    return os.path.normpath(os.path.join(plain(folder) or "/", plain(last)))


class Record:
    """What strace's lines say was written, and by which processes with a sandbox's folders of their own."""

    def __init__(self):
        self.cut, self.count = {}, 0
        self.paths = {}                       # (process, path): how often, and the number of the last line
        self.parents, self.spaces = {}, {}    # process: (its parent, the line it was started at, whether with folders of its own); process: the line from which it had folders of its own

    def take(self, line):
        """Take one line of the record."""
        found = LINE.fullmatch(line.rstrip("\n"))
        if not found:
            return
        self.count += 1
        process, words = int(found[1]), found[2]
        rest = RESUMED.fullmatch(words)
        if words.endswith(CUT):
            self.cut[process] = (words[:-len(CUT)], self.count)
        elif rest and process in self.cut:
            first, number = self.cut.pop(process)
            self._call(process, first + rest[1], number)
        else:
            self._call(process, words, self.count)

    def _call(self, process, words, number):
        call, result = CALL.match(words), RESULT.search(words)
        if not call or call[1] not in CALLS or (result and result[1].startswith("-")):
            return
        name, arguments = call[1], call[2][:len(call[2]) - len(result[0])] if result else call[2]
        if name in STARTS:
            if result:
                self.parents[int(result[1])] = (process, number, "CLONE_NEWNS" in arguments)
        elif name in SPACES:
            if "CLONE_NEWNS" in arguments:
                self.spaces.setdefault(process, number)
        elif (name in MAKES or name == "creat" or WRITES.search(arguments)) and PATHS.search(arguments):
            key = (process, path_of(name, arguments, result[2] if result else None))
            self.paths[key] = (self.paths.get(key, (0, 0))[0] + 1, number)

    def _in_a_space(self, process, number):
        """Whether a process had folders of its own at a line: made by itself, or by one it comes from."""
        while True:
            if self.spaces.get(process, number) < number:
                return True
            if process not in self.parents:
                return False
            process, number, own = self.parents[process]
            if own:
                return True

    def written(self):
        """Every path written: (path, whether by a process with folders of its own, how often), in order."""
        for process, (words, number) in self.cut.items():          # a call whose end never came may have been done
            self._call(process, words, number)
        self.cut = {}
        found = {}
        for (process, path), (often, number) in self.paths.items():
            key = (path, self._in_a_space(process, number))
            found[key] = found.get(key, 0) + often
        return [(path, own, often) for (path, own), often in sorted(found.items())]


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


def follow(command, folder):
    """Run a command under strace, its record read from a pipe in this folder: (the Record, the command's exit code). An OSError if strace cannot be started."""
    record = Record()
    before = signal.signal(signal.SIGINT, lambda *_: None)         # Ctrl-C is the command's; what it wrote until then is still said
    try:
        with _pipe_in(folder) as (pipe, reading):
            with subprocess.Popen(["strace", "-f", "-y", "-qq", "-e", f"trace={','.join(CALLS)}", "-o", pipe, "--", *command]) as running:
                for line in _lines(running, reading):
                    record.take(line)
            return record, running.returncode
    finally:
        signal.signal(signal.SIGINT, before)
