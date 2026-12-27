"""The loads of accept's burn-in: each starts programs, is stepped on as time passes, and at the end says how it went as checks. A load trusts
no program's word that all is well unless it also ran for its time. PLAN.md, "server-setup accept --burn-in"."""
import os
import re
import shlex
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from servertools import cardapart, cardowner, stops
from servertools.cardbase import format_duration
from servertools.serverplace import last_line
from servertools.serverprograms import answer
from servertools.serverreport import Check

GRACE = 300       # how long stress-ng may go on past its time
SLACK = 2         # how much sooner than its time it may end
STOP_WAIT = 10    # how long a program has to stop when asked
ENDS_ANYHOW = 60  # how long after its time the card's load is ended by a program of its own, should we not have done it
REMOVED_WITHIN = 10          # how long the removal of the scratch file may take
CARD_FREE = 10    # how long the card has to be free of the load once that has ended
PASS_BYTES = 100 * 1000 ** 3
BLOCK = 1024 ** 2
SCRATCH = "server-tools-burn-in"
FAULT = re.compile(r"fail:|verify failed")


def why(text):
    """The line of a program's output that says what went wrong: the first that names a fault, else its last."""
    return next((line.strip() for line in text.splitlines() if FAULT.search(line)), last_line(text))


def _remove(path):
    """Remove a file; why it is still there, in words, or None. By a program of its own: where the disk hangs the kernel would hold ours, and no Ctrl-C reach it."""
    try:
        done = answer(["rm", "-f", "--", str(path)], within=REMOVED_WITHIN)
    except OSError as error:
        return f"rm cannot be started: {error.strerror}"
    if done is None:
        return f"no answer within {format_duration(REMOVED_WITHIN)}"
    return last_line(done.stderr).rpartition(": ")[2] if done.returncode else None


class Load:
    """One program, in a process group of its own, with its output kept in a file."""

    looked = ""
    folder = None          # where it runs: None for where the caller stands

    def __init__(self, argv, environment, seconds):
        self.argv, self.environment, self.seconds = argv, environment, seconds
        self.child = self.output = self.fault = None
        self.left = []          # what stays behind once it is stopped, as checks that are not ok
        self.ended = False
        self.gone = False          # whether nothing of the program's group is left: its number may then be another's

    def command(self):
        return shlex.join(self.argv)

    def start(self):
        """Start the program; one that cannot be started is a load that has failed."""
        self.child, self.gone = None, False
        try:
            self.output = tempfile.TemporaryFile()  # noqa: SIM115 (closed by stop)
            with stops.putting_off_stops():
                self.child = subprocess.Popen(self.argv, stdin=subprocess.DEVNULL, stdout=self.output, stderr=subprocess.STDOUT, env=self.environment,
                                              start_new_session=True, cwd=self.folder)
        except OSError as error:
            self.end(f"{Path(self.argv[0]).name} cannot be started: {error.strerror}")

    def running(self):
        return self.child is not None and not self.ended

    def said(self):
        try:
            self.output.seek(0)
            return self.output.read().decode("utf-8", "replace")
        except OSError as error:          # the disk that is tested may be the system's own
            return f"its output cannot be read: {error.strerror}"

    def end(self, fault=None):
        self.ended, self.fault = True, fault

    def spare(self, gone, why):
        """End the load for the machine's sake."""
        self.end(f"stopped after {format_duration(gone)}: {why}")

    def step(self, gone):
        """Look at the program once, `gone` seconds after the start."""
        code = self.child.poll()
        if code is None:
            self.still_running(gone)
        else:
            self.has_ended(gone, code)

    def ask_to_end(self):
        """Have the program and what it started in its group end, and wait for nothing: `stop` comes later."""
        if self.child is not None:
            self._send(signal.SIGTERM)

    def look_behind(self):
        """Once the load has ended: note whether its group has gone, as from then on its number may be given to another program."""
        if self.ended and self.child is not None:
            self.child.poll()
            self._send(0)

    def _send(self, number):
        """Send the program's group a signal, unless the group is known to be gone."""
        if not self.gone:
            try:
                os.killpg(self.child.pid, number)
            except (ProcessLookupError, PermissionError):   # macOS says the second of a group whose last members are ending
                self.gone = True

    def stop(self):
        """Stop the program and all it started in its group, if it runs; back once they are gone, or after two STOP_WAITs at most."""
        self.ended = True
        if self.child is None:
            return
        if not (self._signalled(signal.SIGTERM) or self._signalled(signal.SIGKILL)):          # the kernel holds what waits for a disk that hangs, and that need not be the first of its group
            self.left.append(Check(f"{self.looked} once it was stopped", "to end", f"something of it does not end, though it was killed (process group {self.child.pid})", "not ok"))
        self.output.close()
        self.child = None

    def _signalled(self, number):
        """Send the program's group a signal; whether the whole group is gone within STOP_WAIT."""
        end = time.monotonic() + STOP_WAIT
        while time.monotonic() < end:
            self.child.poll()
            self._send(number)
            if self.gone:
                return True
            number = 0
            time.sleep(0.01)
        return False

    def check(self, expected, well):
        """The load's own check: the fault, or that all went well."""
        return Check(self.looked, expected, self.fault or well, "not ok" if self.fault else "ok")


class Memory(Load):
    """stress-ng over so many MiB: it writes patterns, reads them back, and ends by itself at its time."""

    looked = "the memory test"

    def __init__(self, program, mib, seconds):
        path, environment = program
        workers = str(os.cpu_count() or 1)
        # It wants a folder it can write, and takes the one it is started in, which may be a read-only drive.
        super().__init__([path, "--vm", workers, "--vm-bytes", f"{mib}M", "--vm-keep", "--verify", "--temp-path", tempfile.gettempdir(),
                          "--timeout", f"{round(seconds)}s"],
                         environment, seconds)

    def still_running(self, gone):
        if gone >= self.seconds + GRACE:
            self.end(f"still going {format_duration(GRACE)} after its time, so it was stopped")

    def has_ended(self, gone, code):
        if code != 0:
            self.end(f"failed after {format_duration(gone)} (exit {code}): {why(self.said())}")
        elif gone < self.seconds - SLACK:
            self.end(f"ended by itself after {format_duration(gone)}")
        else:
            self.end()

    def checks(self):
        time = format_duration(self.seconds)
        return [self.check(f"no errors for {time}", f"no errors in {time}")]


class SecondMemory(Load):
    """One pass of memtester over a slice, however long it takes."""

    looked = "a second memory test"

    def __init__(self, program, mib):
        path, environment = program
        super().__init__([path, f"{mib}M", "1"], environment, 0)
        self.mib = mib

    def still_running(self, gone):
        """It ends by itself."""

    def has_ended(self, gone, code):
        self.end(f"failed (exit {code}): {why(self.said())}" if code else None)

    def checks(self):
        return [self.check("no errors", f"no errors in one pass of {self.mib} MiB")]


class Disk(Load):
    """fio on one disk, pass after pass until the time is up: each pass writes a stretch and reads it back, or (only_read) reads it."""

    def __init__(self, program, target, seconds, size, whole=None, scratch=None, only_read=False, why_not=None):
        """why_not: asked before each pass, with how many there were: why the disk must not be written now, in words, or None."""
        self.target, self.size, self.whole, self.scratch, self.only_read = target, size, whole, scratch, only_read
        self.program, self.passes, self.scratch_stays, self.why_not = program, 0, False, why_not
        self.looked = f"the disk test of {scratch.parent if scratch else target}"
        super().__init__(self.pass_argv(), program[1], seconds)

    def start(self):
        """The next pass, unless the disk must not be written any more."""
        why = self.why_not(self.passes) if self.why_not else None
        if why:
            self.child = None
            self.end(f"stopped before pass {self.passes + 1}: {why}" if self.passes else f"not started: {why}")
        else:
            super().start()

    def pass_argv(self):
        """The next pass; on a whole disk each takes the stretch after the last, round again at the end."""
        stretches = max(1, (self.whole or 0) // self.size)
        name = self.target.replace("\\", "\\\\").replace(":", "\\:")     # fio takes a:b as two files
        argv = [self.program[0], "--name=burn-in", f"--filename={name}", f"--size={self.size}",
                f"--offset={(self.passes % stretches) * self.size}", "--bs=1M", "--direct=1", "--ioengine=libaio", "--iodepth=8",
                "--thread"]          # else fio's worker is a process in a session of its own, out of our sight where the disk holds it
        if self.only_read:
            return [*argv, "--rw=read", "--readonly"]
        return [*argv, "--rw=write", "--verify=crc32c", "--do_verify=1", "--verify_fatal=1"]

    def still_running(self, gone):
        if gone >= self.seconds:
            self.end(None if self.passes else f"not one pass finished in {format_duration(self.seconds)}")

    def has_ended(self, gone, code):
        if code != 0:
            self.end(f"failed in pass {self.passes + 1} (exit {code}): {why(self.said())}")
            return
        self.passes += 1
        if gone >= self.seconds:
            self.end()
            return
        self.output.close()
        self.argv = self.pass_argv()
        self.start()

    def stop(self):
        super().stop()
        if self.scratch and not self.scratch_stays:
            why_stays = _remove(self.scratch)
            if why_stays:
                self.scratch_stays = True
                self.left.append(Check("the scratch file of the disk test", "to be removed", f"{self.scratch} cannot be removed: {why_stays}", "not ok"))

    def checks(self):
        done = "read" if self.only_read else "written and read back"
        time = format_duration(self.seconds)
        passes = f"{self.passes} pass{'' if self.passes == 1 else 'es'}, {self.passes * self.size / 1000 ** 3:.0f} GB"
        return [self.check(f"no errors for {time}", f"{passes} {done} in {time}, no errors")]


class Card(Load):
    """The command the caller gives, run by sh: it must keep going until it is stopped at its time."""

    looked = "the card's load"

    folder = "/"          # not the folder that the caller stands in, which the account may not be let into

    # Given SECONDS and the load: it ends the load, itself and all else of its group after so long, where we cannot, as we were killed or a disk that hangs holds us. root's, so that the account cannot take it away. Not `timeout`: with a signal to ask first it
    # watches only the program that it started, and Ubuntu 26.04's (uutils) ends only that one with KILL
    ENDS = '(sleep "$1"; kill -KILL 0) & shift; "$@"'

    def __init__(self, command, seconds, account, on_card):
        """account: whom the load runs as. on_card: the programs on the card now, by their numbers, or None if it does not say."""
        self.account, self.on_card = account, on_card
        self.before, self.to_look = None, False
        super().__init__(["sh", "-c", self.ENDS, "sh", str(round(seconds) + ENDS_ANYHOW), *cardapart.becomes(account), "sh", "-c", command], cardowner.environment(account), seconds)

    def start(self):
        self.before, self.to_look = self.on_card(), True
        super().start()

    def stop(self):
        """As every load; and what it started in a session of its own is out of our reach, but not out of sight where it is on the card."""
        super().stop()
        if self.to_look:
            found = self._left_on_card()
            self.to_look = False
            self.left += found

    def _left_on_card(self):
        looked, expected = "what the load left on the card", "nothing that was not there before"
        if self.before is None:
            return [Check(looked, "", "not looked at: nvidia-smi does not say", "to note")]
        end = time.monotonic() + CARD_FREE
        while True:
            now = self.on_card()
            if now is None:
                now = self.on_card()          # once more: it answered before the load
            if now is None:
                return [Check(looked, expected, "the card no longer answers nvidia-smi", "not ok")]
            new = {number: name for number, name in now.items() if number not in self.before}
            if not new:
                return []
            if time.monotonic() >= end:
                return [Check(looked, expected, f"still there: {', '.join(f'{number} {name}' for number, name in new.items())}: it was not killed, as it may be another's", "not ok")]
            time.sleep(0.1)

    def command(self):
        return f"{self.argv[-1]} (as {self.account.pw_name})"

    def still_running(self, gone):
        if gone >= self.seconds:
            self.end()

    def has_ended(self, gone, code):
        self.end(f"ended by itself after {format_duration(gone)} (exit {code}): {why(self.said())}")

    def checks(self):
        time = format_duration(self.seconds)
        return [self.check(f"to run for {time}", f"ran for {time}")]


def scratch_size(folder, free):
    """How much one pass writes in a folder with so much room: 100 GB, or half the room if that is less; whole blocks."""
    return min(PASS_BYTES, free // 2) // BLOCK * BLOCK


def disk_number(root, device):
    """The number that the kernel gave a disk when it came, from /sys; None if it is not said. Another disk under the same name has another, and so has the same one when it comes again."""
    try:
        return int((Path(root) / "sys/block" / Path(device).name / "diskseq").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def device_size(root, device):
    """A disk's size in bytes, from /sys; None if it is not said."""
    try:
        return int((Path(root) / "sys/block" / Path(device).name / "size").read_text(encoding="utf-8")) * 512
    except (OSError, ValueError):
        return None
