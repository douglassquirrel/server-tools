"""Tests for server-run, the given suite (written 4 December 2026).

Run from this folder:  python3 -m unittest -v test_server_run
The program is $SERVER_RUN, or server-run in this folder. It is started with the Python running these tests,
in a temporary folder of its own, with PATH holding only that test's bin folder: `ssh` there is a copy of
standin-ssh (which connects to nothing), and `python3` a link to this Python. See NOTES.md.
"""

import ast
import base64
import datetime
import glob
import json
import os
import random
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
from servertools import serverrun

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAM = os.path.abspath(os.environ.get("SERVER_RUN") or os.path.join(HERE, "server-run"))
STANDIN = os.path.join(HERE, "standin-ssh")
# The program's code, read by the tests of its source; PROGRAM is the launcher that runs it.
SOURCES = sorted(glob.glob(os.path.join(HERE, "..", "..", "servertools", "serverrun*.py"))   # server-run's own modules,
                 + glob.glob(os.path.join(HERE, "..", "..", "servertools", "masking.py")))        # and the masks of its log

ADDRESS = "203.0.113.7"
HOST_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIInventedHostKeyForTestsOnly0000000000"
COMMAND = "nvidia-smi --list-gpus"
WAIT = 20          # the longest a test waits for any condition, in seconds
RUN_TIMEOUT = 90   # the longest a test waits for the program to end
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
SIGNALS = {"SIGINT": int(signal.SIGINT), "SIGTERM": int(signal.SIGTERM), "SIGHUP": int(signal.SIGHUP)}

HEADER_RE = re.compile(r"\[(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) ([0-9a-fA-F]{6}) pid (\d+)\] (.*)\Z")
SECONDS = r"(\d+\.\d) s\]\Z"


# ---- small helpers ----

def b64(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return base64.b64encode(data).decode("ascii")


def out(data):
    return {"do": "out", "data": b64(data)}


def err(data):
    return {"do": "err", "data": b64(data)}


def touch(path):
    return {"do": "touch", "path": path}


def wait_file(path):
    return {"do": "wait_file", "path": path, "timeout": WAIT + 10}


def wait_log(text):
    return {"do": "wait_log", "text": text, "timeout": WAIT}


def hang():
    return {"do": "hang", "timeout": 60}


def wait_until(condition, timeout=WAIT):
    """Wait on a condition (polled), never a fixed sleep; return whether it came true."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def dead_pid():
    """The process number of a process that has ended and been reaped."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc)




HARNESS_START = datetime.datetime(2031, 2, 3, 4, 5, 6, tzinfo=datetime.timezone.utc)


class HarnessClock:
    """The clock an in-process run is given: UTC time from a fixed start, moving on with real time, so no test depends
    on the real date or crosses midnight; seconds are measured on the real clock, as these tests time real processes."""

    def __init__(self):
        self.began = time.monotonic()

    def utc(self):
        return HARNESS_START + datetime.timedelta(seconds=time.monotonic() - self.began)

    def monotonic(self):
        return time.monotonic()


def without_question(command):
    """The command as it was given, out of the one sent: the question for a private drive stands before it there (its own tests: tests/tier2/test_server_run_asks.py)."""
    if not command.startswith("sh -c 'away()"):
        return command
    return shlex.split(command)[-1]


def resolve(cwd, path):
    return os.path.normpath(os.path.join(cwd, path))


def make_tree_removable(root):
    for folder, dirs, _ in os.walk(root):
        for name in dirs:
            try:
                os.chmod(os.path.join(folder, name), 0o700)
            except OSError:
                pass


def remove_tree(root):
    make_tree_removable(root)
    shutil.rmtree(root, ignore_errors=True)


def program_env(bin_dir, home):
    """The program's whole environment: PATH and HOME, and coverage's own variables, so that a run
    under coverage is counted; nothing else of the test's environment."""
    env = {"PATH": bin_dir, "HOME": home}
    env.update({key: value for key, value in os.environ.items() if key.startswith("COVERAGE_")})
    return env


def default_signals():
    """The program and the stand-in start with the default action for the stopping signals, whatever the
    shell that started the tests ignored. A started program takes the default for a signal this process
    handles, but keeps one it ignores: so here, in the tests' own process, an ignored one is set back to the
    default (no code is run in the child between fork and exec, which is unsafe while threads run)."""
    for number in SIGNALS.values():
        if signal.getsignal(number) == signal.SIG_IGN:
            signal.signal(number, signal.SIG_DFL)


def gex(**changes):
    """The settings of server gex, with changes; a value of None leaves the key out."""
    values = {"address": ADDRESS, "user": "root", "key": "keys/id_example"}
    values.update(changes)
    return {key: value for key, value in values.items() if value is not None}


def settings_text(project=None, servers=None):
    project = {"log": "server-log", "known_hosts": "known_hosts"} if project is None else project
    servers = {"gex": gex()} if servers is None else servers
    lines = ["[project]"] + [f"{key} = {value}" for key, value in project.items()] + [""]
    for name, values in servers.items():
        lines += [f"[server {name}]"] + [f"{key} = {value}" for key, value in values.items()] + [""]
    return "\n".join(lines)


class Result:
    def __init__(self, code, out, err, pid, started, ended, seconds):
        self.code, self.out, self.err, self.pid = code, out, err, pid
        self.started, self.ended, self.seconds = started, ended, seconds


class Running:
    """A started run of the program, its output read as it comes."""

    def __init__(self, proc, started, clock, close_stdout=False, close_stderr=False):
        self.proc = proc
        self.started, self.clock = started, clock
        self.out, self.err = bytearray(), bytearray()
        self.changed = threading.Condition()
        self.threads = []
        for stream, buffer, close in ((proc.stdout, self.out, close_stdout), (proc.stderr, self.err, close_stderr)):
            if close:
                stream.close()
            else:
                thread = threading.Thread(target=self._read, args=(stream, buffer), daemon=True)
                thread.start()
                self.threads.append(thread)

    def _read(self, stream, buffer):
        fd = stream.fileno()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            with self.changed:
                buffer.extend(chunk)
                self.changed.notify_all()

    def wait_output(self, which, data, timeout=WAIT):
        buffer = self.out if which == "out" else self.err
        with self.changed:
            return self.changed.wait_for(lambda: data in buffer, timeout)

    def finish(self, timeout=RUN_TIMEOUT):
        try:
            code = self.proc.wait(timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise AssertionError(f"server-run did not end within {timeout} s")
        for thread in self.threads:
            thread.join(WAIT)
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is not None and not stream.closed:
                stream.close()
        seconds = time.monotonic() - self.clock
        return Result(code, bytes(self.out), bytes(self.err), self.proc.pid, self.started, utc_now(), seconds)


# ---- the base of every test: one temporary world each ----

class ServerRunTest(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.clock = HarnessClock()
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="server-run-test-"))
        self.addCleanup(remove_tree, self.root)
        self.runs = []
        self.addCleanup(self.stop_leftovers)
        default_signals()
        self.bin = self.folder("bin")
        os.symlink(STANDIN, os.path.join(self.bin, "ssh"))
        os.symlink(sys.executable, os.path.join(self.bin, "python3"))
        self.home = self.folder("home")
        self.records = self.folder("records")
        self.flags = self.folder("flags")
        self.site = self.folder("site")
        self.folder("site", "keys")
        self.key = self.write(os.path.join(self.site, "keys", "id_example"), "invented key, not a real one\n", 0o600)
        self.known_hosts = self.write(os.path.join(self.site, "known_hosts"), f"{ADDRESS} {HOST_KEY}\n")
        self.settings = self.write(os.path.join(self.site, "servers.conf"), settings_text())
        self.log_dir = os.path.join(self.site, "server-log")
        self.plan()

    # -- the world --

    def folder(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, path, content, mode=None):
        with open(path, "wb") as handle:
            handle.write(content.encode("utf-8") if isinstance(content, str) else content)
        if mode is not None:
            os.chmod(path, mode)
        return path

    def use_settings(self, project=None, servers=None, text=None):
        self.write(self.settings, settings_text(project, servers) if text is None else text)

    def use_known_hosts(self, text):
        self.write(self.known_hosts, text)

    def flag(self, name):
        return os.path.join(self.flags, name)

    def plan(self, steps=(), exit=0, logdir=None):
        plan = {"records": self.records, "logdir": logdir or self.log_dir, "steps": list(steps), "exit": exit}
        self.write(os.path.join(self.bin, "standin-plan.json"), json.dumps(plan))

    def bin_without_ssh(self):
        folder = self.folder("bin-without-ssh")
        if not os.path.exists(os.path.join(folder, "python3")):
            os.symlink(sys.executable, os.path.join(folder, "python3"))
        return folder

    def stop_leftovers(self):
        for running in self.runs:
            if running.proc.poll() is None:
                running.proc.kill()
                running.proc.wait()
        for record in self.standin_records():
            if alive(record["pid"]):
                try:
                    os.kill(record["pid"], signal.SIGKILL)
                except OSError:
                    pass

    # -- running the program --

    def args(self, *words):
        return ["--settings", self.settings] + list(words)

    def start(self, args, cwd=None, bin_dir=None, stdin=subprocess.DEVNULL, close_stdout=False,
              close_stderr=False):
        started, clock = utc_now().replace(microsecond=0), time.monotonic()
        proc = subprocess.Popen([sys.executable, PROGRAM] + list(args), cwd=cwd or self.root,
                                env=dict(program_env(bin_dir or self.bin, self.home), **self.extra_env()),
                                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        running = Running(proc, started, clock, close_stdout, close_stderr)
        self.runs.append(running)
        return running


    # Most tests run the program's main in this process (this project's rule: a program started under coverage pays
    # for coverage starting each time); a test that needs a process of its own (signals, a closed output, its own
    # input, two runs whose log entries are told apart by process number) sets in_process = False or uses start().
    in_process = True

    def main_options(self):
        """Keyword arguments an in-process run passes to main, beside its arguments: the harness's clock."""
        return {"clock": self.clock}

    def now(self):
        """The UTC time now as the next run will see it: the harness's clock in this process, else the real one."""
        return self.clock.utc() if self.in_process else utc_now()

    def today(self):
        return self.now().date()

    def extra_env(self):
        """Variables a subclass adds to the program's environment."""
        return {}

    def run_program(self, args, cwd=None, bin_dir=None, stdin_data=None):
        if self.in_process and stdin_data is None:
            return self.run_in_process(args, cwd=cwd, bin_dir=bin_dir)
        stdin = subprocess.PIPE if stdin_data is not None else subprocess.DEVNULL
        running = self.start(args, cwd=cwd, bin_dir=bin_dir, stdin=stdin)
        if stdin_data is not None:
            try:
                running.proc.stdin.write(stdin_data)
                running.proc.stdin.close()
            except OSError:
                pass
        return running.finish()

    def run_in_process(self, args, cwd=None, bin_dir=None):
        """main(args) here, as a run started by start() would see the world: the same environment, folder and
        umask, its output caught at the file descriptors; everything put back afterwards."""
        args = [os.fsdecode(arg) if isinstance(arg, bytes) else arg for arg in args]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            started, clock = self.clock.utc().replace(microsecond=0), time.monotonic()
            code = self.main_here(args, cwd, bin_dir, out, err)
            seconds = time.monotonic() - clock
            out.seek(0)
            err.seek(0)
            return Result(code, out.read(), err.read(), os.getpid(), started, self.clock.utc(), seconds)

    def main_here(self, args, cwd, bin_dir, out, err):
        """serverrun.main(args) with its world set up as start() sets it, then put back."""
        saved_env, saved_cwd = dict(os.environ), os.getcwd()
        saved_signals = {number: signal.getsignal(number) for number in SIGNALS.values()}
        saved_fds = [os.dup(1), os.dup(2)]
        os.environ.clear()
        os.environ.update(dict(program_env(bin_dir or self.bin, self.home), **self.extra_env()))
        os.chdir(cwd or self.root)
        saved_umask = os.umask(0o022)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(out.fileno(), 1)
            os.dup2(err.fileno(), 2)
            return serverrun.main(args, **self.main_options())
        finally:
            os.dup2(saved_fds[0], 1)
            os.dup2(saved_fds[1], 2)
            for fd in saved_fds:
                os.close(fd)
            os.umask(saved_umask)
            os.chdir(saved_cwd)
            os.environ.clear()
            os.environ.update(saved_env)
            for number, handler in saved_signals.items():
                signal.signal(number, handler)

    # -- what happened --

    def standin_records(self):
        records = []
        for path in sorted(glob.glob(os.path.join(self.records, "*.json"))):
            with open(path, encoding="utf-8") as handle:
                records.append(json.load(handle))
            if "argv" in records[-1]:
                records[-1]["argv"][-1:] = map(without_question, records[-1]["argv"][-1:])
        return records

    def only_record(self):
        records = self.standin_records()
        self.assertEqual(len(records), 1, "ssh should have been started exactly once")
        return records[0]

    def log_files(self, log_dir=None):
        return sorted(glob.glob(os.path.join(glob.escape(log_dir or self.log_dir), "*.log")))

    def read_lines(self, path):
        with open(path, "rb") as handle:
            data = handle.read()
        text = data.decode("utf-8")  # the log must be valid UTF-8
        if text:
            self.assertTrue(text.endswith("\n"), f"{path} does not end with a whole line")
        return text.split("\n")[:-1]

    def log_snapshot(self, log_dir=None):
        snapshot = {}
        for path in self.log_files(log_dir):
            with open(path, "rb") as handle:
                snapshot[path] = handle.read()
        return snapshot

    def entry_of(self, pid, log_dir=None):
        """(entry id, header match, file, the entry's lines after the header) for the run with process pid."""
        for path in self.log_files(log_dir):
            lines = self.read_lines(path)
            for number, line in enumerate(lines):
                match = HEADER_RE.match(line)
                if match and int(match.group(3)) == pid:
                    entry = match.group(2)
                    after = [rest for rest in lines[number + 1:]
                             if rest.startswith((entry + "$ ", entry + "> ", entry + "| ", "[" + entry + " "))
                             or rest in (entry + "$", entry + ">", entry + "|")]
                    return entry, match, path, after
        self.fail(f"no log entry has pid {pid}; the log holds: {self.log_snapshot(log_dir)}")

    def assert_entry(self, result, body, end, where=f"gex (root@{ADDRESS}:22)", only=True, log_dir=None):
        """Check the run's whole entry. body: lines without the id ("$ ...", "| ..."); end: ("exit", N),
        ("signal", N) or ("lost",). With only, the log holds nothing else."""
        entry, header, path, after = self.entry_of(result.pid, log_dir)
        self.assertEqual(header.group(4), where)
        started = datetime.datetime.strptime(header.group(1), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc)
        self.assertTrue(result.started <= started <= result.ended,
                        f"start time {header.group(1)} is not between {result.started} and {result.ended} (UTC)")
        self.assertEqual(os.path.basename(path), header.group(1)[:10] + ".log")
        self.assertEqual(after[:-1], [entry + line for line in body])
        if end[0] == "exit":
            pattern = re.escape(f"[{entry} exit {end[1]}, ") + SECONDS
        elif end[0] == "signal":
            pattern = re.escape(f"[{entry} unfinished: signal {end[1]}, ") + SECONDS
        else:
            pattern = re.escape(f"[{entry} unfinished: connection failed or lost, exit 255, ") + SECONDS
        self.assertTrue(after, "the entry has no last line")
        match = re.match(pattern, after[-1])
        self.assertIsNotNone(match, f"last line {after[-1]!r} does not match {pattern!r}")
        self.assertLessEqual(float(match.group(1)), result.seconds + 0.2)
        if only:
            self.assertEqual(self.read_lines(path), [header.group(0)] + after)
            self.assertEqual(self.log_files(log_dir), [path])
        return entry

    def assert_refused(self, result, code, log_before=None):
        self.assertEqual(result.code, code, f"stderr was {result.err!r}")
        self.assertEqual(result.out, b"")
        self.assertTrue(result.err.startswith(b"server-run: "), f"stderr was {result.err!r}")
        self.assertGreater(len(result.err.strip()), len(b"server-run:"), "the message says nothing")
        self.assertNotIn(b"Traceback", result.err)
        self.assertEqual(self.standin_records(), [], "ssh was started")
        if log_before is None:
            self.assertFalse(os.path.exists(self.log_dir), "the log folder was made")
        else:
            self.assertEqual(self.log_snapshot(), log_before, "the log was written")

    def expected_ssh_args(self, command, key=None, known_hosts=None, port=22, target=f"root@{ADDRESS}"):
        return ["-F", "/dev/null", "-i", key or self.key, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=yes", "-o", f'UserKnownHostsFile="{known_hosts or self.known_hosts}"',
                "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
                "-o", "ServerAliveCountMax=6", "-o", "ConnectTimeout=30", "-p", str(port), "-T", "--", target, command]

    def assert_ssh_args(self, got, expected, cwd=None):
        """Compare argument lists; the key and known_hosts paths may be given relative to the program's folder."""
        cwd = cwd or self.root
        self.assertEqual(len(got), len(expected), f"got {got}")
        for index, (have, want) in enumerate(zip(got, expected)):
            if index == 3:
                self.assertEqual(resolve(cwd, have), want, "the key path")
            elif index == 11:
                inner = re.match(r'UserKnownHostsFile="(.*)"\Z', have, re.DOTALL)
                self.assertIsNotNone(inner, f"argument {have!r}")
                self.assertEqual(resolve(cwd, inner.group(1)), want[len('UserKnownHostsFile="'):-1])
            else:
                self.assertEqual(have, want, f"argument {index + 1}")

    def run_ok(self, command=COMMAND, steps=(), exit=0, **kwargs):
        self.plan(steps=steps, exit=exit)
        return self.run_program(self.args("gex", command), **kwargs)

    def same_day_or_skip(self, day):
        if self.today() != day:
            self.skipTest("the UTC day changed during the test")


# ======================================================================
# The command line
# ======================================================================

class CommandLineTests(ServerRunTest):

    def test_help_prints_usage_naming_every_flag_and_exits_0_without_settings(self):
        empty = self.folder("empty")
        result = self.run_program(["--help"], cwd=empty)
        self.assertEqual(result.code, 0)
        self.assertEqual(result.err, b"")
        for flag in (b"--settings", b"--dry-run", b"--script"):
            self.assertIn(flag, result.out)
        self.assertEqual(self.standin_records(), [])
        self.assertEqual(os.listdir(empty), [])

    def test_help_gives_the_usage_the_arguments_and_every_exit_code(self):
        # Added 6 December 2026 for the corrected task: --help gives the exit codes (the table) too.
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertEqual(result.err, b"")
        text = result.out.decode("utf-8")
        for word in ("NAME", "COMMAND", "FILE", "--settings", "--dry-run", "--script", "--help"):
            self.assertIn(word.lower(), text.lower(), f"--help does not mention {word}")
        for code in ("120", "121", "122", "123", "124", "125", "128"):
            self.assertRegex(text, rf"(?<!\d){code}(?!\d)", f"--help does not give the exit code {code}")
        self.assertEqual(self.standin_records(), [])

    def check_command_line_refused(self, args):
        script = self.write(os.path.join(self.root, "job.sh"), "echo hi\n")
        args = [script if word == "SCRIPT" else word for word in args]
        result = self.run_program(args)
        self.assert_refused(result, 120)

    def test_refuses_no_arguments(self):
        self.check_command_line_refused([])

    def test_refuses_a_name_without_command_or_script(self):
        self.check_command_line_refused(self.args("gex"))

    def test_refuses_both_a_command_and_a_script(self):
        self.check_command_line_refused(self.args("gex", "uptime", "--script", "SCRIPT"))

    def test_refuses_a_command_of_two_arguments(self):
        self.check_command_line_refused(self.args("gex", "ls", "-l"))
        self.check_command_line_refused(self.args("gex", "uptime", "now"))

    def test_refuses_an_empty_command(self):
        self.check_command_line_refused(self.args("gex", ""))

    def test_refuses_a_command_of_only_spaces(self):
        self.check_command_line_refused(self.args("gex", "   "))

    def test_refuses_an_unknown_option(self):
        self.check_command_line_refused(self.args("--verbose", "gex", "uptime"))

    def test_refuses_script_flag_without_its_file(self):
        self.check_command_line_refused(self.args("gex", "--script"))

    def test_refuses_settings_flag_without_its_file(self):
        self.check_command_line_refused(["gex", "uptime", "--settings"])

    def test_refuses_a_command_beginning_with_dash_not_after_double_dash(self):
        self.check_command_line_refused(self.args("gex", "-x"))

    def test_command_beginning_with_dash_after_double_dash_is_sent_unchanged(self):
        result = self.run_program(self.args("gex", "--", "-x"))
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args("-x"))

    def test_an_option_word_after_double_dash_is_the_command(self):
        result = self.run_program(self.args("gex", "--", "--dry-run"))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-1], "--dry-run")
        self.assert_entry(result, ["$ --dry-run"], ("exit", 0))

    def test_settings_default_to_servers_conf_in_the_current_folder(self):
        result = self.run_program(["gex", COMMAND], cwd=self.site)
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND), cwd=self.site)
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_refuses_with_121_when_servers_conf_is_not_in_the_current_folder(self):
        result = self.run_program(["gex", COMMAND], cwd=self.root)
        self.assert_refused(result, 121)

    def test_relative_settings_path_is_from_the_current_folder_and_its_paths_from_its_own_folder(self):
        result = self.run_program(["--settings", os.path.join("site", "servers.conf"), "gex", COMMAND],
                                  cwd=self.root)
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND), cwd=self.root)
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))


# ======================================================================
# The settings file
# ======================================================================

class SettingsRefusedTests(ServerRunTest):

    def check_refused(self, text, name="gex"):
        self.use_settings(text=text)
        result = self.run_program(self.args(name, COMMAND))
        self.assert_refused(result, 121)

    def check_cases(self, cases):
        for label, text in cases:
            with self.subTest(label):
                self.check_refused(text)

    def test_refuses_a_missing_settings_file(self):
        result = self.run_program(["--settings", os.path.join(self.site, "absent.conf"), "gex", COMMAND])
        self.assert_refused(result, 121)

    def test_refuses_a_settings_path_that_is_a_folder(self):
        result = self.run_program(["--settings", self.site, "gex", COMMAND])
        self.assert_refused(result, 121)

    @unittest.skipIf(IS_ROOT, "root can read any file")
    def test_refuses_a_settings_file_that_cannot_be_read(self):
        os.chmod(self.settings, 0)
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 121)

    def test_refuses_text_that_is_not_ini(self):
        self.check_cases([
            ("no section header", "log = server-log\n"),
            ("a line that is neither section nor key", ("[project]\nlog = server-log\nknown_hosts = known_hosts\n"
                                                         "just words\n")),
            ("empty file", ""),
        ])

    def test_refuses_a_project_section_without_exactly_log_and_known_hosts(self):
        self.check_cases([
            ("no project section", settings_text().split("\n\n", 1)[1]),
            ("no log", settings_text(project={"known_hosts": "known_hosts"})),
            ("no known_hosts", settings_text(project={"log": "server-log"})),
            ("an extra key", settings_text(project={"log": "server-log", "known_hosts": "known_hosts",
                                                     "owner": "squirrel"})),
        ])

    def test_refuses_a_server_without_address_user_or_key(self):
        self.check_cases([
            ("no address", settings_text(servers={"gex": gex(address=None)})),
            ("no user", settings_text(servers={"gex": gex(user=None)})),
            ("no key", settings_text(servers={"gex": gex(key=None)})),
        ])

    def test_refuses_any_other_key_in_a_server(self):
        self.check_cases([
            ("identity", settings_text(servers={"gex": gex(identity="keys/id_example")})),
            ("hostname", settings_text(servers={"gex": gex(hostname=ADDRESS)})),
        ])

    def test_refuses_any_other_section(self):
        self.check_cases([
            ("[extras]", settings_text() + "\n[extras]\nnote = hello\n"),
            ("[server] without a name", settings_text() + "\n[server]\naddress = 203.0.113.8\nuser = root\n"
                                                           "key = keys/id_example\n"),
            ("[servers lab]", settings_text() + "\n[servers lab]\naddress = 203.0.113.8\nuser = root\n"
                                                 "key = keys/id_example\n"),
        ])

    def test_refuses_a_file_where_another_server_is_wrong(self):
        self.check_cases([
            ("other server lacks user", settings_text(servers={"gex": gex(), "lab": gex(user=None)})),
            ("other server has unknown key", settings_text(servers={"gex": gex(), "lab": gex(colour="red")})),
        ])

    def test_refuses_server_names_against_the_rules(self):
        for name in ("_lab", "-lab", ".lab", "la b", "la/b", "lab!", "lab@x"):
            with self.subTest(name):
                self.check_refused(settings_text(servers={"gex": gex(), name: gex()}))

    def test_refuses_addresses_against_the_rules(self):
        for address in ("203.0.113.7;id", "-oProxyCommand=x", ".host.example.test", "_host", "host name",
                        "root@203.0.113.7", "203.0.113.7/24", ""):
            with self.subTest(address):
                self.check_refused(settings_text(servers={"gex": gex(address=address)}))

    def test_refuses_users_against_the_rules(self):
        for user in ("1root", "-root", ".root", "ro ot", "root;x", "root@x", ""):
            with self.subTest(user):
                self.check_refused(settings_text(servers={"gex": gex(user=user)}))

    def test_refuses_ports_outside_1_to_65535_or_not_numbers(self):
        for port in ("0", "65536", "100000", "-1", "ssh", "22x", "2.5", ""):
            with self.subTest(port):
                self.check_refused(settings_text(servers={"gex": gex(port=port)}))

    def test_refuses_paths_holding_percent_double_quote_or_control_characters(self):
        cases = [
            ("key with %", "key", "keys/id%example"),
            ("key with \"", "key", 'keys/id"example'),
            ("key with a control character", "key", "keys/id\x01example"),
            ("known_hosts with %", "known_hosts", "known%hosts"),
            ("log with \"", "log", 'server"log'),
        ]
        for label, key, path in cases:
            with self.subTest(label):
                full = os.path.join(self.site, path)
                self.write(full, f"{ADDRESS} {HOST_KEY}\n" if key == "known_hosts" else "invented key\n", 0o600)
                if key == "key":
                    text = settings_text(servers={"gex": gex(key=path)})
                else:
                    project = {"log": "server-log", "known_hosts": "known_hosts"}
                    project[key] = path
                    text = settings_text(project=project)
                self.check_refused(text)
                os.remove(full)

    def test_refuses_a_quoted_value_since_its_quotes_are_part_of_it(self):
        self.check_refused(settings_text(servers={"gex": gex(key='"keys/id_example"')}))


class SettingsAcceptedTests(ServerRunTest):

    def test_port_defaults_to_22(self):
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND, port=22))

    def test_a_port_is_passed_to_ssh_and_shown_in_the_log(self):
        self.use_settings(servers={"gex": gex(port="2222")})
        self.use_known_hosts(f"[{ADDRESS}]:2222 {HOST_KEY}\n")
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND, port=2222))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), where=f"gex (root@{ADDRESS}:2222)")

    def test_ports_1_and_65535_are_accepted(self):
        for port in ("1", "65535"):
            with self.subTest(port):
                shutil.rmtree(self.records)
                os.mkdir(self.records)
                self.use_settings(servers={"gex": gex(port=port)})
                self.use_known_hosts(f"[{ADDRESS}]:{port} {HOST_KEY}\n")
                result = self.run_ok()
                self.assertEqual(result.code, 0, result.err)
                self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND, port=port))

    def test_names_users_and_addresses_at_the_edges_of_their_rules_are_accepted(self):
        address = "gex-1.example.test"
        self.use_settings(servers={"9lab-2.b_c": gex(address=address, user="_svc.deploy-1"),
                                   "a": gex(), "Z": gex()})
        self.use_known_hosts(f"{address} {HOST_KEY}\n")
        self.plan()
        result = self.run_program(self.args("9lab-2.b_c", COMMAND))
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"],
                             self.expected_ssh_args(COMMAND, target=f"_svc.deploy-1@{address}"))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), where=f"9lab-2.b_c (_svc.deploy-1@{address}:22)")

    def test_a_one_letter_user_and_an_ipv6_address_are_accepted(self):
        self.use_settings(servers={"v6": gex(address="2001:db8::7", user="a")})
        self.use_known_hosts(f"2001:db8::7 {HOST_KEY}\n")
        result = self.run_program(self.args("v6", COMMAND))
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND, target="a@2001:db8::7"))

    def test_comments_blank_lines_and_spaces_around_equals_are_accepted(self):
        self.use_settings(text="# settings for the trial\n; another comment\n\n[project]\n"
                               "log   =   server-log\nknown_hosts=known_hosts\n\n\n"
                               "# the rented server\n[server gex]\naddress = 203.0.113.7\n"
                               "user = root   \nkey = keys/id_example\n")
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_absolute_paths_in_the_settings_are_kept(self):
        elsewhere = self.folder("elsewhere")
        key = self.write(os.path.join(elsewhere, "id_other"), "invented key\n", 0o600)
        known_hosts = self.write(os.path.join(elsewhere, "hosts"), f"{ADDRESS} {HOST_KEY}\n")
        log_dir = os.path.join(elsewhere, "logs")
        self.use_settings(project={"log": log_dir, "known_hosts": known_hosts}, servers={"gex": gex(key=key)})
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"],
                             self.expected_ssh_args(COMMAND, key=key, known_hosts=known_hosts))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), log_dir=log_dir)

    def test_a_leading_tilde_is_the_home_folder(self):
        self.folder("home", "keys")
        key = self.write(os.path.join(self.home, "keys", "id_home"), "invented key\n", 0o600)
        known_hosts = self.write(os.path.join(self.home, "hosts"), f"{ADDRESS} {HOST_KEY}\n")
        self.use_settings(project={"log": "server-log", "known_hosts": "~/hosts"},
                          servers={"gex": gex(key="~/keys/id_home")})
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"],
                             self.expected_ssh_args(COMMAND, key=key, known_hosts=known_hosts))

    def test_a_settings_folder_with_spaces_and_unicode_works(self):
        site = self.folder("my servers \u00e9t\u00e9")
        self.folder("my servers \u00e9t\u00e9", "keys")
        key = self.write(os.path.join(site, "keys", "id example"), "invented key\n", 0o600)
        known_hosts = self.write(os.path.join(site, "known hosts"), f"{ADDRESS} {HOST_KEY}\n")
        settings = self.write(os.path.join(site, "servers.conf"),
                              settings_text(project={"log": "server log", "known_hosts": "known hosts"},
                                            servers={"gex": gex(key="keys/id example")}))
        log_dir = os.path.join(site, "server log")
        self.plan(logdir=log_dir)
        result = self.run_program(["--settings", settings, "gex", COMMAND])
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"],
                             self.expected_ssh_args(COMMAND, key=key, known_hosts=known_hosts))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), log_dir=log_dir)

    def test_key_file_names_in_nfc_and_in_nfd_are_passed_as_written(self):
        for form in ("NFC", "NFD"):
            with self.subTest(form):
                shutil.rmtree(self.records)
                os.mkdir(self.records)
                name = unicodedata.normalize(form, "id_caf\u00e9_\u00c5ngstr\u00f6m")
                key = self.write(os.path.join(self.site, "keys", name), "invented key\n", 0o600)
                self.use_settings(servers={"gex": gex(key="keys/" + name)})
                result = self.run_ok()
                self.assertEqual(result.code, 0, result.err)
                self.assertEqual(self.only_record()["argv"][3], key)
                os.remove(key)

    def test_a_log_folder_named_in_nfd_is_made_under_that_name(self):
        name = unicodedata.normalize("NFD", "journ\u00e9e")
        self.use_settings(project={"log": name, "known_hosts": "known_hosts"})
        log_dir = os.path.join(self.site, name)
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assertIn(name.encode("utf-8"), [os.fsencode(entry) for entry in os.listdir(os.fsencode(self.site))])
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), log_dir=log_dir)


# ======================================================================
# Servers refused: unknown, or not in known_hosts
# ======================================================================

class ServerRefusedTests(ServerRunTest):

    def test_refuses_an_unknown_server_and_names_those_there_are(self):
        self.use_settings(servers={"gex": gex(), "lab-2": gex(address="203.0.113.9")})
        for name in ("nope", "ge", "GEX", "project"):
            with self.subTest(name):
                result = self.run_program(self.args(name, COMMAND))
                self.assert_refused(result, 122)
                self.assertIn(b"gex", result.err)
                self.assertIn(b"lab-2", result.err)

    def check_not_known(self, known_hosts, port=None):
        if port is not None:
            self.use_settings(servers={"gex": gex(port=port)})
        self.use_known_hosts(known_hosts)
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 122)

    def test_refuses_a_server_missing_from_known_hosts(self):
        cases = [
            ("empty file", ""),
            ("another host", f"203.0.113.8 {HOST_KEY}\n"),
            ("longer address", f"{ADDRESS}0 {HOST_KEY}\n"),
            ("address with a prefix", f"1{ADDRESS} {HOST_KEY}\n"),
            ("wildcard pattern", f"203.0.113.* {HOST_KEY}\n"),
            ("only in a comment line", f"# {ADDRESS} {HOST_KEY}\n#{ADDRESS} {HOST_KEY}\n"),
            ("only in a hashed line", f"|1|c29tZXNhbHQ=|c29tZWhhc2g= {HOST_KEY}\n"),
            ("only after @cert-authority", f"@cert-authority {ADDRESS} {HOST_KEY}\n"),
            ("only after @revoked", f"@revoked {ADDRESS} {HOST_KEY}\n"),
            ("only in a later field", f"other.example.test {HOST_KEY} {ADDRESS}\n"),
        ]
        for label, text in cases:
            with self.subTest(label):
                self.check_not_known(text)

    def test_refuses_a_bracketed_entry_for_port_22(self):
        self.check_not_known(f"[{ADDRESS}]:22 {HOST_KEY}\n")

    def test_refuses_another_port_than_the_servers(self):
        self.check_not_known(f"[{ADDRESS}]:2223 {HOST_KEY}\n", port="2222")

    def check_known(self, known_hosts):
        self.use_known_hosts(known_hosts)
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND))

    def test_accepts_the_address_in_a_comma_list_among_other_lines(self):
        self.check_known(f"# hosts for the trial\n\nother.example.test {HOST_KEY}\n"
                         f"gex.example.test,{ADDRESS},203.0.113.8 {HOST_KEY}\n")

    def test_never_writes_known_hosts_nor_anything_in_home_ssh(self):
        before = os.stat(self.known_hosts)
        with open(self.known_hosts, "rb") as handle:
            content = handle.read()
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        with open(self.known_hosts, "rb") as handle:
            self.assertEqual(handle.read(), content)
        self.assertEqual(os.stat(self.known_hosts).st_mtime_ns, before.st_mtime_ns)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".ssh")))

    # Added 6 December 2026 for the corrected task: a known_hosts file that is missing or cannot be read
    # refuses the server (122) with its own message, not the message for a server missing from the file.

    def message_when_not_in_known_hosts(self, extra=()):
        """The message for a server missing from known_hosts (an empty file at the same path)."""
        self.use_known_hosts("")
        result = self.run_program(self.args(*extra, "gex", COMMAND))
        self.assert_refused(result, 122)
        return result.err

    def check_known_hosts_cannot_be_read(self, make_unreadable, extra=()):
        not_in_file = self.message_when_not_in_known_hosts(extra)
        make_unreadable()
        result = self.run_program(self.args(*extra, "gex", COMMAND))
        self.assert_refused(result, 122)
        self.assertNotEqual(result.err, not_in_file,
                            "a known_hosts file that cannot be read is reported as the server missing from it")

    def test_refuses_with_122_and_its_own_message_when_known_hosts_is_missing(self):
        self.check_known_hosts_cannot_be_read(lambda: os.remove(self.known_hosts))

    @unittest.skipIf(IS_ROOT, "root can read any file")
    def test_refuses_with_122_and_its_own_message_when_known_hosts_cannot_be_read(self):
        self.check_known_hosts_cannot_be_read(lambda: os.chmod(self.known_hosts, 0))

    def test_refuses_with_122_and_its_own_message_when_known_hosts_is_a_folder(self):
        def make_folder():
            os.remove(self.known_hosts)
            os.mkdir(self.known_hosts)
        self.check_known_hosts_cannot_be_read(make_folder)

    def test_dry_run_refuses_a_missing_known_hosts_with_its_own_message(self):
        self.check_known_hosts_cannot_be_read(lambda: os.remove(self.known_hosts), extra=("--dry-run",))


# ======================================================================
# The key and the script file
# ======================================================================

class KeyAndScriptRefusedTests(ServerRunTest):

    def test_refuses_a_missing_key_and_never_makes_one(self):
        os.remove(self.key)
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 123)
        self.assertEqual(os.listdir(os.path.join(self.site, "keys")), [])

    def test_refuses_a_key_that_is_a_folder(self):
        os.remove(self.key)
        os.mkdir(self.key)
        self.assert_refused(self.run_program(self.args("gex", COMMAND)), 123)

    @unittest.skipIf(IS_ROOT, "root can read any file")
    def test_refuses_a_key_that_cannot_be_read(self):
        os.chmod(self.key, 0)
        self.assert_refused(self.run_program(self.args("gex", COMMAND)), 123)

    def test_refuses_a_missing_script(self):
        result = self.run_program(self.args("gex", "--script", os.path.join(self.root, "absent.sh")))
        self.assert_refused(result, 123)

    def test_refuses_a_script_that_is_a_folder(self):
        self.assert_refused(self.run_program(self.args("gex", "--script", self.site)), 123)

    @unittest.skipIf(IS_ROOT, "root can read any file")
    def test_refuses_a_script_that_cannot_be_read(self):
        script = self.write(os.path.join(self.root, "job.sh"), "echo hi\n", 0)
        self.assert_refused(self.run_program(self.args("gex", "--script", script)), 123)


# ======================================================================
# How ssh is started
# ======================================================================

class SshStartTests(ServerRunTest):

    def test_ssh_gets_exactly_the_fixed_arguments(self):
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND))
        self.assertEqual(self.only_record()["argv"][3], self.key)
        self.assertEqual(self.only_record()["argv"][11], f'UserKnownHostsFile="{self.known_hosts}"')

    def test_ssh_is_the_one_found_on_path(self):
        self.run_ok()
        argv0 = self.only_record()["argv0"]
        self.assertEqual(os.path.basename(argv0), "ssh")
        self.assertEqual(os.path.realpath(os.path.dirname(resolve(self.root, argv0))), self.bin)

    def test_a_command_with_shell_characters_is_one_argument_unchanged(self):
        command = "echo \"$HOME\" | tr a-z A-Z; ls *.log && exit 3 # 'quoted' `x` \\ > out"
        self.run_ok(command)
        self.assertEqual(self.only_record()["argv"][-1], command)

    def test_a_command_with_newlines_tabs_and_unicode_is_one_argument_unchanged(self):
        command = "echo caf\u00e9\n\tprintf '%s' \u2713\r\necho cafe\u0301"
        self.run_ok(command)
        self.assertEqual(self.only_record()["argv"][-1], command)

    def test_ssh_input_is_dev_null_without_a_script_and_own_input_is_not_read(self):
        self.plan()
        result = self.run_program(self.args("gex", COMMAND), stdin_data=b"do not read me\n" * 100)
        self.assertEqual(result.code, 0, result.err)
        record = self.only_record()
        self.assertTrue(record["stdin_is_dev_null"], "ssh's standard input is not /dev/null")
        self.assertEqual(base64.b64decode(record["stdin"]), b"")

    def test_a_script_is_sent_unchanged_to_bash_s(self):
        content = (b"#!/bin/bash\r\necho caf\xc3\xa9\n\x1b[31mred\x1b[0m\n\xff\xfe raw bytes\n"
                   b"export HF_TOKEN=hf_AbCdEfGhIjKlMnOpQrStUvWx\nno final newline")
        script = self.write(os.path.join(self.root, "job.sh"), content)
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(result.code, 0, result.err)
        record = self.only_record()
        self.assert_ssh_args(record["argv"], self.expected_ssh_args("bash -s"))
        self.assertEqual(base64.b64decode(record["stdin"]), content)

    def test_a_large_script_is_sent_whole(self):
        content = b"".join(b"echo line %06d %s\n" % (i, b"y" * 50) for i in range(6000))
        script = self.write(os.path.join(self.root, "big.sh"), content)
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(base64.b64decode(self.only_record()["stdin"]), content)

    def test_an_empty_script_sends_nothing(self):
        script = self.write(os.path.join(self.root, "empty.sh"), b"")
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(base64.b64decode(self.only_record()["stdin"]), b"")
        self.assert_entry(result, ["$ bash -s"], ("exit", 0))

    def test_a_relative_script_path_is_from_the_current_folder(self):
        work = self.folder("work")
        self.write(os.path.join(work, "job.sh"), b"echo from work\n")
        self.write(os.path.join(self.site, "job.sh"), b"echo from site\n")
        result = self.run_program(self.args("gex", "--script", "job.sh"), cwd=work)
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(base64.b64decode(self.only_record()["stdin"]), b"echo from work\n")

    def test_refuses_with_125_when_ssh_is_not_on_path(self):
        result = self.run_program(self.args("gex", COMMAND), bin_dir=self.bin_without_ssh())
        self.assert_refused(result, 125)
        self.assertIn(b"ssh", result.err[len(b"server-run: "):])


# ======================================================================
# Output passed through, and the exit code
# ======================================================================

class PassThroughTests(ServerRunTest):

    def test_stdout_and_stderr_pass_through_byte_for_byte_and_unmasked(self):
        stdout = (b"plain\r\n10%\r100%\n\x1b[31mred\x1b[0m caf\xc3\xa9 \xff bad\n"
                  b"--token abc123 hf_AbCdEfGhIjKlMnOpQrStUvWx https://al:pw@x.example.test/\nno newline")
        stderr = b"warning: \x07bell\r\nDB_PASSWORD=hunter2\n\x00nul"
        result = self.run_ok(steps=[out(stdout), err(stderr)])
        self.assertEqual(result.code, 0)
        self.assertEqual(result.out, stdout)
        self.assertEqual(result.err, stderr)

    def test_large_binary_output_passes_through_unchanged(self):
        generator = random.Random(4)
        stdout = bytes(generator.getrandbits(8) for _ in range(300000))
        stderr = bytes(generator.getrandbits(8) for _ in range(100000))
        result = self.run_ok(steps=[out(stdout), err(stderr)])
        self.assertEqual(result.code, 0)
        self.assertTrue(result.out == stdout, "standard output was changed")
        self.assertTrue(result.err == stderr, "standard error was changed")

    def check_passes_part_line_at_once(self, which):
        go = self.flag("go")
        write = out if which == "out" else err
        self.plan(steps=[write("half a line, "), wait_file(go), write("the rest\n")])
        running = self.start(self.args("gex", COMMAND))
        arrived = running.wait_output(which, b"half a line, ")
        with open(go, "w"):
            pass
        result = running.finish()
        self.assertTrue(arrived, f"output without a newline was held back on std{which}")
        self.assertEqual(result.code, 0)

    def test_stdout_without_a_newline_passes_through_before_more_arrives(self):
        self.check_passes_part_line_at_once("out")

    def test_stderr_without_a_newline_passes_through_before_more_arrives(self):
        self.check_passes_part_line_at_once("err")

    def test_exits_with_the_commands_own_exit_code(self):
        self.in_process = False   # its runs' entries are told apart by process number
        for code in (0, 1, 3, 42, 120, 125, 254):
            with self.subTest(code):
                result = self.run_ok(exit=code)
                self.assertEqual(result.code, code)
                self.assert_entry(result, ["$ " + COMMAND], ("exit", code), only=False)

    def check_goes_on_when_closed(self, which):
        go = self.flag("go")
        lines = "".join(f"line {i:04d} {'z' * 70}\n" for i in range(2000))
        write = out if which == "out" else err
        self.plan(steps=[wait_file(go), write(lines), write("the end")], exit=7)
        running = self.start(self.args("gex", COMMAND), close_stdout=(which == "out"),
                             close_stderr=(which == "err"))
        open(go, "w").close()
        result = running.finish()
        self.assertEqual(result.code, 7, f"it did not go on to the end when std{which} was closed")
        body = ["$ " + COMMAND] + [f"| line {i:04d} {'z' * 70}" for i in range(2000)] + ["| the end"]
        self.assert_entry(result, body, ("exit", 7))

    def test_goes_on_running_and_logging_when_stdout_is_closed(self):
        self.check_goes_on_when_closed("out")

    def test_goes_on_running_and_logging_when_stderr_is_closed(self):
        self.check_goes_on_when_closed("err")


# ======================================================================
# The log
# ======================================================================

class LogTests(ServerRunTest):

    def test_an_entry_has_the_header_command_output_and_exit_lines(self):
        result = self.run_ok(steps=[out("GPU 0: Example\n")])
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(result.out, b"GPU 0: Example\n")
        self.assert_entry(result, ["$ " + COMMAND, "| GPU 0: Example"], ("exit", 0))

    def test_the_first_line_is_written_before_ssh_starts(self):
        result = self.run_ok()
        logs = self.only_record()["logs_at_start"]
        lines = [line for text in logs.values() for line in text.split("\n")]
        headers = [line for line in lines if HEADER_RE.match(line) and int(HEADER_RE.match(line).group(3)) == result.pid]
        self.assertEqual(len(headers), 1, f"the logs when ssh started: {logs}")
        self.assertEqual(HEADER_RE.match(headers[0]).group(4), f"gex (root@{ADDRESS}:22)")

    def test_the_log_folder_is_made_with_mode_700_and_a_new_file_with_mode_600(self):
        self.assertFalse(os.path.exists(self.log_dir))
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(stat.S_IMODE(os.stat(self.log_dir).st_mode), 0o700)
        files = self.log_files()
        self.assertEqual(len(files), 1)
        self.assertEqual(stat.S_IMODE(os.stat(files[0]).st_mode), 0o600)

    def test_an_existing_log_file_is_only_appended_to(self):
        day = self.today()
        os.mkdir(self.log_dir, 0o700)
        earlier = (f"[{day}T00:00:01Z 0a0b0c pid {dead_pid()}] gex (root@{ADDRESS}:22)\n0a0b0c$ uptime\n"
                   "0a0b0c| up 3 days\n[0a0b0c exit 0, 0.4 s]\n")
        path = self.write(os.path.join(self.log_dir, f"{day}.log"), earlier, 0o600)
        result = self.run_ok(steps=[out("hello\n")])
        self.same_day_or_skip(day)
        self.assertEqual(result.code, 0, result.err)
        with open(path, encoding="utf-8") as handle:
            self.assertTrue(handle.read().startswith(earlier), "earlier lines were changed")
        self.assert_entry(result, ["$ " + COMMAND, "| hello"], ("exit", 0), only=False)
        new_header = HEADER_RE.match(self.read_lines(path)[4])
        self.assertTrue(new_header and int(new_header.group(3)) == result.pid, "the new entry is not appended")

    def test_two_runs_append_two_entries_with_different_ids(self):
        self.in_process = False   # its runs' entries are told apart by process number
        first = self.run_ok(steps=[out("one\n")])
        second = self.run_ok(steps=[out("two\n")])
        first_id = self.assert_entry(first, ["$ " + COMMAND, "| one"], ("exit", 0), only=False)
        second_id = self.assert_entry(second, ["$ " + COMMAND, "| two"], ("exit", 0), only=False)
        self.assertNotEqual(first_id, second_id)
        if len(self.log_files()) == 1:
            lines = self.read_lines(self.log_files()[0])
            self.assertEqual(len(lines), 8)
            self.assertEqual(HEADER_RE.match(lines[0]).group(2), first_id)
            self.assertEqual(HEADER_RE.match(lines[4]).group(2), second_id)

    def test_a_command_with_several_lines_gets_one_dollar_line_for_each(self):
        result = self.run_ok("cd /srv\nls -l\n\necho done")
        self.assert_entry(result, ["$ cd /srv", "$ ls -l", "$ ", "$ echo done"], ("exit", 0))

    def test_a_script_is_logged_as_bash_s_and_one_greater_than_line_for_each_line(self):
        script = self.write(os.path.join(self.root, "job.sh"), b"set -e\n\ncd /srv\r\necho done\n")
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(result.code, 0, result.err)
        self.assert_entry(result, ["$ bash -s", "> set -e", "> ", "> cd /srv", "> echo done"], ("exit", 0))

    def test_a_script_without_a_final_newline_logs_its_last_line(self):
        script = self.write(os.path.join(self.root, "job.sh"), b"echo one\necho two")
        result = self.run_program(self.args("gex", "--script", script))
        self.assert_entry(result, ["$ bash -s", "> echo one", "> echo two"], ("exit", 0))

    def test_output_of_both_streams_is_logged_together_in_the_order_it_arrived(self):
        steps = [out("o1\n"), wait_log("| o1"), err("e1\n"), wait_log("| e1"), out("o2\n"), wait_log("| o2"),
                 err("e2\n"), wait_log("| e2"), out("o3\n")]
        result = self.run_ok(steps=steps)
        self.assertEqual(self.only_record()["timeouts"], [], "lines were not logged as they arrived")
        self.assertEqual(result.out, b"o1\no2\no3\n")
        self.assertEqual(result.err, b"e1\ne2\n")
        self.assert_entry(result, ["$ " + COMMAND, "| o1", "| e1", "| o2", "| e2", "| o3"], ("exit", 0))

    def test_a_line_is_logged_as_soon_as_its_newline_arrives(self):
        result = self.run_ok(steps=[out("first\n"), wait_log("| first"), out("second\n")])
        self.assertEqual(self.only_record()["timeouts"], [], "the line was not logged when its newline came")
        self.assert_entry(result, ["$ " + COMMAND, "| first", "| second"], ("exit", 0))

    def test_output_without_a_final_newline_is_logged_as_a_last_line(self):
        result = self.run_ok(steps=[out("a\nlast words")])
        self.assert_entry(result, ["$ " + COMMAND, "| a", "| last words"], ("exit", 0))

    def test_a_command_with_no_output_logs_no_output_lines(self):
        result = self.run_ok()
        self.assertEqual((result.out, result.err), (b"", b""))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_an_empty_output_line_is_logged_as_the_bare_prefix(self):
        result = self.run_ok(steps=[out("a\n\nb\n")])
        self.assert_entry(result, ["$ " + COMMAND, "| a", "| ", "| b"], ("exit", 0))

    def test_a_character_split_across_two_chunks_is_logged_whole(self):
        go = self.flag("go")
        self.plan(steps=[out(b"caf\xc3"), wait_file(go), out(b"\xa9\n")])
        running = self.start(self.args("gex", COMMAND))
        running.wait_output("out", b"caf\xc3")
        open(go, "w").close()
        result = running.finish()
        self.assert_entry(result, ["$ " + COMMAND, "| caf\u00e9"], ("exit", 0))

    def test_bytes_that_are_not_utf8_are_logged_as_replacement_characters(self):
        result = self.run_ok(steps=[out(b"bad \xff byte\n"), err(b"\xfe\n")])
        self.assert_entry(result, ["$ " + COMMAND, "| bad \ufffd byte", "| \ufffd"], ("exit", 0))

    def test_unicode_in_nfc_and_nfd_is_logged_unchanged(self):
        nfc, nfd = "caf\u00e9 \u00c5 \u2713 \u65e5\u672c", unicodedata.normalize("NFD", "caf\u00e9 \u00c5")
        result = self.run_ok("echo " + nfd, steps=[out(nfc + "\n" + nfd + "\n")])
        self.assert_entry(result, ["$ echo " + nfd, "| " + nfc, "| " + nfd], ("exit", 0))

    def test_two_runs_at_once_never_cut_into_each_others_lines(self):
        template = "{pid} line {i:05d} " + "w" * 64
        self.plan(steps=[touch(os.path.join(self.flags, "ready-{pid}")),
                         {"do": "wait_count", "pattern": os.path.join(self.flags, "ready-*"), "count": 2,
                          "timeout": WAIT},
                         {"do": "lines", "count": 2500, "template": template}])
        first = self.start(self.args("gex", COMMAND))
        second = self.start(self.args("gex", COMMAND))
        results = [first.finish(), second.finish()]
        self.assertEqual([result.code for result in results], [0, 0])
        records = self.standin_records()
        self.assertEqual(len(records), 2)
        self.assertEqual([record["timeouts"] for record in records], [[], []], "the two runs did not overlap")
        expected = {str(record["pid"]): [template.format(pid=record["pid"], i=i) for i in range(2500)]
                    for record in records}
        logged = {}
        for result in results:
            entry, _, _, after = self.entry_of(result.pid)
            lines = [line[len(entry) + 2:] for line in after if line.startswith(entry + "| ")]
            self.assertTrue(lines, "no output was logged")
            logged[lines[0].split(" ")[0]] = lines
        self.assertEqual(logged, expected)
        for path in self.log_files():
            for line in self.read_lines(path):
                self.assertRegex(line, r"\A(\[|[0-9a-fA-F]{6}[$|] )", "a line was cut into")


# ======================================================================
# Cleaning as a terminal would show it
# ======================================================================

class CleaningTests(ServerRunTest):

    def check_logged(self, data, expected):
        result = self.run_ok(steps=[out(data)])
        self.assertEqual(result.out, data if isinstance(data, bytes) else data.encode("utf-8"))
        self.assert_entry(result, ["$ " + COMMAND] + ["| " + line for line in expected], ("exit", 0))

    def test_crlf_counts_as_a_newline(self):
        self.check_logged(b"one\r\ntwo\r\n", ["one", "two"])

    def test_only_what_follows_the_last_carriage_return_is_kept(self):
        self.check_logged(b"10%\r50%\r100%\nabc\rxy\n\rlead\n", ["100%", "xy", "lead"])

    def test_trailing_carriage_returns_are_dropped_first(self):
        self.check_logged(b"done\r\r\nstep 1\rstep 2\r\n", ["done", "step 2"])

    def test_a_last_line_ending_in_carriage_return_keeps_its_text(self):
        self.check_logged(b"working\rfinished\r", ["finished"])

    def test_csi_colour_and_cursor_sequences_are_dropped(self):
        self.check_logged(b"\x1b[31mred\x1b[0m text\n\x1b[1;32mbold green\x1b[m\n\x1b[2Kerased\x1b[10A\x1b[1;1H\n",
                          ["red text", "bold green", "erased"])

    def test_osc_sequences_ending_in_bel_or_esc_backslash_are_dropped(self):
        self.check_logged(b"\x1b]0;window title\x07after\n"
                          b"\x1b]8;;https://example.test/\x1b\\link\x1b]8;;\x1b\\ text\n",
                          ["after", "link text"])

    def test_other_control_characters_are_dropped_but_tab_is_kept(self):
        self.check_logged(b"bell\x07 nul\x00 back\x08 vt\x0b ff\x0c\ttab\n", ["bell nul back vt ff\ttab"])

    def test_leading_spaces_are_kept(self):
        self.check_logged(b"    indented\n\tby tab\n", ["    indented", "\tby tab"])

    def test_the_command_is_cleaned_in_the_log_but_sent_unchanged(self):
        command = "echo \x1b[31mred\x1b[0m\r\nprintf 'a\\rb'\nps\x07 aux"
        result = self.run_ok(command)
        self.assertEqual(self.only_record()["argv"][-1], command)
        self.assert_entry(result, ["$ echo red", "$ printf 'a\\rb'", "$ ps aux"], ("exit", 0))

    def test_the_script_is_cleaned_in_the_log(self):
        script = self.write(os.path.join(self.root, "job.sh"),
                            b"echo \x1b[1mbold\x1b[0m\r\nold\rnew\n\x07ding\n")
        result = self.run_program(self.args("gex", "--script", script))
        self.assert_entry(result, ["$ bash -s", "> echo bold", "> new", "> ding"], ("exit", 0))


# ======================================================================
# Masking secrets
# ======================================================================

class MaskingTests(ServerRunTest):

    def check_masked(self, cases):
        data = "".join(text + "\n" for text, _ in cases)
        result = self.run_ok(steps=[out(data)])
        self.assertEqual(result.out, data.encode("utf-8"), "what is passed through must not be masked")
        self.assert_entry(result, ["$ " + COMMAND] + ["| " + masked for _, masked in cases], ("exit", 0))

    @unittest.expectedFailure  # waiting for the code
    def test_api_keys_and_a_bearer_line_are_masked_in_the_command_and_the_output(self):
        command = "OPENAI_API_KEY=sk-1 serve --api-key sk-2\ncurl -H 'Authorization: Bearer sk-3' https://x.example.test/"
        result = self.run_ok(command, steps=[out("AWS_SECRET_ACCESS_KEY=sk-4 HOME=/root\n")])
        self.assertEqual(self.only_record()["argv"][-1], command)
        self.assert_entry(result, ["$ OPENAI_API_KEY=*** serve --api-key ***",
                                   "$ curl -H 'Authorization: Bearer ***' https://x.example.test/",
                                   "| AWS_SECRET_ACCESS_KEY=*** HOME=/root"], ("exit", 0))

    @unittest.expectedFailure  # waiting for the code
    def test_hugging_face_tokens_of_10_or_more_letters_and_digits_are_masked(self):
        self.check_masked([
            ("token hf_AbCdEfGhIjKlMnOpQrSt here", "token hf_*** here"),
            ("hf_abcdefghijklmnopqrstuvwxyz0123456789", "hf_***"),
            ("(hf_ABCDEFGHIJ0123456789xyz).", "(hf_***)."),
            ("ten hf_AbCdEfGhIj now", "ten hf_*** now"),
            ("too short hf_AbCdEfGhI stays", "too short hf_AbCdEfGhI stays"),
        ])

    def test_values_of_password_passwd_and_token_options_are_masked(self):
        self.check_masked([
            ("login --password=hunter2 next", "login --password=*** next"),
            ("login --passwd   hunter2 next", "login --passwd   *** next"),
            ("api --token abc123", "api --token ***"),
            ("api --TOKEN=abc123 --Password xyz", "api --TOKEN=*** --Password ***"),
            ("login --password 'two words' next", "login --password *** next"),
            ('api --token="two words here" next', "api --token=*** next"),
            ("read --password-file=/srv/pw stays", "read --password-file=/srv/pw stays"),
        ])

    def test_values_of_names_ending_in_password_passwd_token_or_secret_are_masked(self):
        self.check_masked([
            ("DB_PASSWORD=hunter2 next", "DB_PASSWORD=*** next"),
            ("export api_token='a b c' done", "export api_token=*** done"),
            ('MY_PASSWD="x y" z', "MY_PASSWD=*** z"),
            ("aws_Secret=abc", "aws_Secret=***"),
            ("PASSWORD=x TOKEN=y", "PASSWORD=*** TOKEN=***"),
            ("SECRETS=visible TOKENIZER=visible", "SECRETS=visible TOKENIZER=visible"),
            ("HF_TOKEN=hf_AbCdEfGhIjKlMnOpQrStUvWx", "HF_TOKEN=***"),
        ])

    def test_the_password_in_a_url_is_masked(self):
        self.check_masked([
            ("git clone https://alice:s3cr3t@git.example.test/r.git", "git clone https://alice:***@git.example.test/r.git"),
            ("db postgres://app:pa55w0rd@203.0.113.9:5432/main", "db postgres://app:***@203.0.113.9:5432/main"),
            ("no password https://alice@example.test/x", "no password https://alice@example.test/x"),
            ("port only https://example.test:8443/a", "port only https://example.test:8443/a"),
        ])

    def test_secrets_in_the_command_are_masked_in_the_log_but_sent_unchanged(self):
        command = "huggingface-cli login --token hf_AbCdEfGhIjKlMnOpQrStUvWx\nexport DB_PASSWORD='p w' && run"
        result = self.run_ok(command)
        self.assertEqual(self.only_record()["argv"][-1], command)
        self.assert_entry(result, ["$ huggingface-cli login --token ***", "$ export DB_PASSWORD=*** && run"],
                          ("exit", 0))

    def test_secrets_in_the_script_are_masked_in_the_log_but_sent_unchanged(self):
        content = b"export HF_TOKEN=hf_AbCdEfGhIjKlMnOpQrStUvWx\ncurl https://u:pw@x.example.test/ --token t1\n"
        script = self.write(os.path.join(self.root, "job.sh"), content)
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(base64.b64decode(self.only_record()["stdin"]), content)
        self.assert_entry(result, ["$ bash -s", "> export HF_TOKEN=***",
                                   "> curl https://u:***@x.example.test/ --token ***"], ("exit", 0))

    def test_secrets_on_stderr_are_masked_in_the_log(self):
        result = self.run_ok(steps=[err("error: SERVICE_TOKEN=abc123 refused\n")])
        self.assertEqual(result.err, b"error: SERVICE_TOKEN=abc123 refused\n")
        self.assert_entry(result, ["$ " + COMMAND, "| error: SERVICE_TOKEN=*** refused"], ("exit", 0))


# ======================================================================
# Unfinished entries
# ======================================================================

class SignalTests(ServerRunTest):

    def check_stopped_by(self, number):
        started = self.flag("started")
        self.plan(steps=[out("seen\n"), out("partial"), touch(started), hang()])
        running = self.start(self.args("gex", "long-job"))
        self.assertTrue(wait_until(lambda: os.path.exists(started)), "ssh did not start")
        self.assertTrue(running.wait_output("out", b"seen\npartial"), "output did not pass through")
        running.proc.send_signal(number)
        result = running.finish()
        self.assertEqual(result.code, 128 + number)
        self.assert_entry(result, ["$ long-job", "| seen", "| partial"], ("signal", number))
        standin = self.only_record()["pid"]
        self.assertTrue(wait_until(lambda: not alive(standin)), "ssh was not stopped")

    def test_sigint_stops_ssh_logs_unfinished_and_exits_130(self):
        self.check_stopped_by(SIGNALS["SIGINT"])

    def test_sigterm_stops_ssh_logs_unfinished_and_exits_143(self):
        self.check_stopped_by(SIGNALS["SIGTERM"])

    def test_sighup_stops_ssh_logs_unfinished_and_exits_129(self):
        self.check_stopped_by(SIGNALS["SIGHUP"])

    # Added 6 December 2026 for the corrected task: a stop is never lost. A stop that comes after the
    # entry's first line is written but before ssh has started must not start ssh (or must stop it at
    # once), must end the entry with the signal line and exit 128 + N. The signal is sent the moment the
    # first line is seen in the log (polled without a fixed sleep). The command or script is long, so a
    # program that logs its lines after the first line is still busy logging them when the signal comes:
    # that is the window. A correct program passes wherever the signal lands; the stand-in hangs, so a
    # program that starts ssh after the stop and does not stop it does not end.

    def wait_first_line(self, pid):
        """Wait until the run's first log line is there; return whether it came."""
        marker = f" pid {pid}] ".encode("ascii")
        deadline = time.monotonic() + WAIT
        while time.monotonic() < deadline:
            for path in self.log_files():
                with open(path, "rb") as handle:
                    if marker in handle.read(4096):
                        return True
            time.sleep(0.001)
        return False

    def check_stop_after_first_line(self, number, words, body):
        self.plan(steps=[hang()])
        running = self.start(self.args("gex", *words))
        self.assertTrue(self.wait_first_line(running.proc.pid), "the entry's first line was not written")
        running.proc.send_signal(number)
        try:
            result = running.finish(timeout=WAIT)
        except AssertionError:
            self.fail("the run did not end after the stop: ssh was started and not stopped")
        self.assertEqual(result.code, 128 + number, f"stderr was {result.err!r}")
        entry, header, _, after = self.entry_of(result.pid)
        self.assertEqual(header.group(4), f"gex (root@{ADDRESS}:22)")
        self.assertTrue(after, "the stop was lost: the entry has nothing after its first line")
        pattern = re.escape(f"[{entry} unfinished: signal {number}, ") + SECONDS
        match = re.match(pattern, after[-1])
        self.assertIsNotNone(match, f"last line {after[-1][:200]!r} does not match {pattern!r}")
        self.assertLessEqual(float(match.group(1)), result.seconds + 0.2)
        logged = after[:-1]
        self.assertTrue(logged == [entry + line for line in body[:len(logged)]],
                        "the lines between the first and the last are not the command's lines in order")
        for record in self.standin_records():
            self.assertFalse(record["finished"], "ssh ran to its end after the stop")
            self.assertTrue(wait_until(lambda pid=record["pid"]: not alive(pid)), "ssh was not stopped")

    def long_script(self):
        lines = [f"echo step {i:06d}" for i in range(200000)]
        script = self.write(os.path.join(self.root, "long.sh"), "".join(line + "\n" for line in lines))
        return ["--script", script], ["$ bash -s"] + ["> " + line for line in lines]

    def long_command(self):
        # About 100 KB: within Linux's limit of 128 KB for one argument.
        lines = [f"e{i:05d}" for i in range(14000)]
        return ["\n".join(lines)], ["$ " + line for line in lines]

    def test_sigint_after_the_first_line_before_ssh_starts_is_not_lost(self):
        self.check_stop_after_first_line(SIGNALS["SIGINT"], *self.long_script())

    def test_sigterm_after_the_first_line_before_ssh_starts_is_not_lost(self):
        self.check_stop_after_first_line(SIGNALS["SIGTERM"], *self.long_script())

    def test_sighup_after_the_first_line_before_ssh_starts_is_not_lost(self):
        self.check_stop_after_first_line(SIGNALS["SIGHUP"], *self.long_script())

    def test_a_stop_while_a_long_command_is_logged_is_not_lost(self):
        self.check_stop_after_first_line(SIGNALS["SIGTERM"], *self.long_command())


class ConnectionLostTests(ServerRunTest):

    def test_exit_255_is_logged_as_connection_failed_or_lost(self):
        result = self.run_ok(steps=[out("before the drop\n"), err("Connection reset by peer\r\n")], exit=255)
        self.assertEqual(result.code, 255)
        self.assert_entry(result, ["$ " + COMMAND, "| before the drop", "| Connection reset by peer"], ("lost",))


class NoEndRecordedTests(ServerRunTest):

    def header(self, day, entry, pid):
        return f"[{day}T00:00:01Z {entry} pid {pid}] gex (root@{ADDRESS}:22)"

    def write_log(self, day, lines):
        if not os.path.isdir(self.log_dir):
            os.mkdir(self.log_dir, 0o700)
        return self.write(os.path.join(self.log_dir, f"{day}.log"), "".join(line + "\n" for line in lines), 0o600)

    def test_an_entry_with_no_end_whose_process_is_gone_is_marked_before_the_new_entry(self):
        day = self.today()
        old = [self.header(day, "0d0e0f", dead_pid()), "0d0e0f$ train", "0d0e0f| epoch 1"]
        path = self.write_log(day, old)
        result = self.run_ok()
        self.same_day_or_skip(day)
        lines = self.read_lines(path)
        self.assertEqual(lines[:4], old + ["[0d0e0f unfinished: no end was recorded]"])
        self.assertEqual(HEADER_RE.match(lines[4]).group(3), str(result.pid))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), only=False)

    def test_entries_whose_process_is_still_running_are_left_alone(self):
        self.in_process = False   # its runs' entries are told apart by process number
        day = self.today()
        old = [self.header(day, "1a1a1a", os.getpid()), "1a1a1a$ serve",
               self.header(day, "1b1b1b", 1), "1b1b1b$ init"]
        path = self.write_log(day, old)
        result = self.run_ok()
        self.same_day_or_skip(day)
        lines = self.read_lines(path)
        self.assertEqual(lines[:4], old)
        self.assertNotIn("unfinished", "\n".join(lines))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), only=False)

    def test_entries_with_an_exit_or_unfinished_line_are_left_alone(self):
        day, gone = self.today(), dead_pid()
        old = [self.header(day, "2a2a2a", gone), "2a2a2a$ ls", "[2a2a2a exit 0, 0.1 s]",
               self.header(day, "2b2b2b", gone), "2b2b2b$ ls", "[2b2b2b unfinished: signal 2, 1.0 s]",
               self.header(day, "2c2c2c", gone), "[2c2c2c unfinished: connection failed or lost, exit 255, 9.9 s]",
               self.header(day, "2d2d2d", gone), "[2d2d2d unfinished: no end was recorded]"]
        path = self.write_log(day, old)
        result = self.run_ok()
        self.same_day_or_skip(day)
        lines = self.read_lines(path)
        self.assertEqual(lines[:len(old)], old)
        self.assertTrue(HEADER_RE.match(lines[len(old)]), "something was written before the new entry")
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), only=False)

    def test_each_stale_entry_among_interleaved_lines_is_marked_once(self):
        day, gone = self.today(), dead_pid()
        old = [self.header(day, "3a3a3a", gone), self.header(day, "3b3b3b", gone), "3a3a3a$ one",
               "3b3b3b$ two", self.header(day, "3c3c3c", gone), "3a3a3a| out", "[3b3b3b exit 1, 2.0 s]",
               "3c3c3c$ three"]
        path = self.write_log(day, old)
        self.run_ok()
        self.same_day_or_skip(day)
        lines = self.read_lines(path)
        self.assertEqual(lines[:len(old)], old)
        self.assertEqual(sorted(lines[len(old):len(old) + 2]),
                         ["[3a3a3a unfinished: no end was recorded]", "[3c3c3c unfinished: no end was recorded]"])
        self.assertTrue(HEADER_RE.match(lines[len(old) + 2]))

    def test_a_stale_entry_in_yesterdays_file_is_marked_in_that_file(self):
        today = self.today()
        yesterday = today - datetime.timedelta(days=1)
        old = [self.header(yesterday, "4a4a4a", dead_pid()), "4a4a4a$ backup"]
        path = self.write_log(yesterday, old)
        result = self.run_ok()
        self.same_day_or_skip(today)
        self.assertEqual(self.read_lines(path), old + ["[4a4a4a unfinished: no end was recorded]"])
        _, _, new_path, _ = self.entry_of(result.pid)
        self.assertEqual(os.path.basename(new_path), f"{today}.log")
        self.assertNotIn("4a4a4a", "\n".join(self.read_lines(new_path)))

    def test_files_older_than_yesterday_are_left_alone(self):
        today = self.today()
        older = today - datetime.timedelta(days=2)
        old = [self.header(older, "5a5a5a", dead_pid()), "5a5a5a$ backup"]
        path = self.write_log(older, old)
        self.run_ok()
        self.same_day_or_skip(today)
        self.assertEqual(self.read_lines(path), old)

    def test_the_entry_of_a_run_killed_outright_is_marked_by_the_next_run(self):
        self.in_process = False   # the killed run has a process of its own, so the next run must see its (real) day
        started = self.flag("started")
        self.plan(steps=[out("working\n"), touch(started), hang()])
        running = self.start(self.args("gex", "long-job"))
        self.assertTrue(wait_until(lambda: os.path.exists(started)), "ssh did not start")
        self.assertTrue(running.wait_output("out", b"working\n"))
        self.assertTrue(wait_until(lambda: any("| working" in line for path in self.log_files()
                                               for line in self.read_lines(path))))   # before the kill: a line reaches the screen first, then the log
        running.proc.kill()
        killed = running.finish()
        standin = self.only_record()["pid"]
        os.kill(standin, signal.SIGKILL)
        self.assertTrue(wait_until(lambda: not alive(standin)))
        entry = self.entry_of(killed.pid)[0]
        result = self.run_ok()
        self.assertEqual(result.code, 0, result.err)
        lines = [line for path in self.log_files() for line in self.read_lines(path)]
        marks = [line for line in lines if line == f"[{entry} unfinished: no end was recorded]"]
        self.assertEqual(len(marks), 1)
        new_header = next(n for n, line in enumerate(lines)
                          if HEADER_RE.match(line) and int(HEADER_RE.match(line).group(3)) == result.pid)
        self.assertLess(lines.index(marks[0]), new_header)
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), only=False)

    def test_a_refused_run_marks_nothing(self):
        day = self.today()
        self.write_log(day, [self.header(day, "6a6a6a", dead_pid()), "6a6a6a$ train"])
        before = self.log_snapshot()
        os.remove(self.key)
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 123, log_before=before)


# ======================================================================
# The dry run
# ======================================================================

class DryRunTests(ServerRunTest):

    def dry_lines(self, result):
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(result.err, b"")
        self.assertEqual(self.standin_records(), [], "ssh was started")
        text = result.out.decode("utf-8")
        self.assertTrue(text.endswith("\n"))
        return text.split("\n")[:-1]

    def check_would_run(self, line, expected_args, cwd=None):
        prefix = "would run: "
        self.assertTrue(line.startswith(prefix), line)
        words = shlex.split(line[len(prefix):])
        self.assertEqual(line[len(prefix):], shlex.join(words), "each argument is quoted with shlex.quote")
        self.assertEqual(words[0], "ssh")
        self.assert_ssh_args(words[1:], expected_args, cwd=cwd)

    def test_dry_run_prints_the_command_and_the_log_path_and_starts_nothing(self):
        day = self.today()
        result = self.run_program(self.args("--dry-run", "gex", COMMAND))
        self.same_day_or_skip(day)
        lines = self.dry_lines(result)
        self.assertEqual(len(lines), 3, lines)
        self.check_would_run(lines[0], self.expected_ssh_args(COMMAND))
        self.assertTrue(lines[0].endswith(f" -- root@{ADDRESS} 'nvidia-smi --list-gpus'"), lines[0])
        self.assertEqual(lines[1], f"would log to: {os.path.join(self.log_dir, f'{day}.log')}")
        self.assertFalse(os.path.exists(self.log_dir), "the log folder was made")

    def test_dry_run_quotes_each_argument_exactly_with_shlex_quote(self):
        site = self.folder("my site")
        self.folder("my site", "keys")
        key = self.write(os.path.join(site, "keys", "id example"), "invented key\n", 0o600)
        known_hosts = self.write(os.path.join(site, "known_hosts"), f"[{ADDRESS}]:2222 {HOST_KEY}\n")
        settings = self.write(os.path.join(site, "servers.conf"),
                              settings_text(servers={"gex": gex(key="keys/id example", port="2222")}))
        result = self.run_program(["--settings", settings, "--dry-run", "gex", "echo it's done"])
        lines = self.dry_lines(result)
        args = self.expected_ssh_args("echo it's done", key=key, known_hosts=known_hosts, port=2222)
        self.assertEqual(lines[0], "would run: " + shlex.join(["ssh"] + args))

    def test_dry_run_with_a_script_says_what_it_would_send(self):
        day = self.today()
        content = "echo caf\u00e9\n".encode("utf-8")
        script = self.write(os.path.join(self.root, "job.sh"), content)
        result = self.run_program(self.args("--dry-run", "gex", "--script", script))
        self.same_day_or_skip(day)
        lines = self.dry_lines(result)
        self.assertEqual(len(lines), 4, lines)
        self.check_would_run(lines[0], self.expected_ssh_args("bash -s"))
        self.assertEqual(lines[1], f"would send: {script} ({len(content)} bytes)")
        self.assertEqual(lines[2], f"would log to: {os.path.join(self.log_dir, f'{day}.log')}")

    def test_dry_run_masks_secrets_in_the_command(self):
        command = "deploy --token s3cr3t now DB_PASSWORD=hunter2 again hf_AbCdEfGhIjKlMnOpQrStUvWx https://u:pw@h.example.test/ end"
        masked = "deploy --token *** now DB_PASSWORD=*** again hf_*** https://u:***@h.example.test/ end"
        result = self.run_program(self.args("--dry-run", "gex", command))
        lines = self.dry_lines(result)
        self.check_would_run(lines[0], self.expected_ssh_args(masked))

    def test_dry_run_writes_nothing_and_marks_nothing(self):
        day = self.today()
        os.mkdir(self.log_dir, 0o700)
        self.write(os.path.join(self.log_dir, f"{day}.log"),
                   f"[{day}T00:00:01Z 7a7a7a pid {dead_pid()}] gex (root@{ADDRESS}:22)\n7a7a7a$ train\n", 0o600)
        before = self.log_snapshot()
        result = self.run_program(self.args("--dry-run", "gex", COMMAND))
        self.dry_lines(result)
        self.assertEqual(self.log_snapshot(), before)
        self.assertEqual(os.listdir(self.log_dir), [f"{day}.log"])

    def test_dry_run_makes_the_checks_a_real_run_makes(self):
        def no_server():
            pass

        def key_missing():
            os.remove(self.key)

        def not_known():
            self.use_known_hosts(f"203.0.113.8 {HOST_KEY}\n")

        def bad_settings():
            self.use_settings(servers={"gex": gex(port="0")})

        cases = [("unknown server", no_server, ["nope", COMMAND], None, 122),
                 ("key missing", key_missing, ["gex", COMMAND], None, 123),
                 ("not in known_hosts", not_known, ["gex", COMMAND], None, 122),
                 ("settings wrong", bad_settings, ["gex", COMMAND], None, 121),
                 ("script missing", no_server, ["gex", "--script", os.path.join(self.root, "absent.sh")], None, 123),
                 ("empty command", no_server, ["gex", " "], None, 120),
                 ("ssh not on PATH", no_server, ["gex", COMMAND], "nossh", 125)]
        for label, change, words, bin_dir, code in cases:
            with self.subTest(label):
                self.restore_world()
                change()
                result = self.run_program(self.args("--dry-run", *words),
                                          bin_dir=self.bin_without_ssh() if bin_dir else None)
                self.assert_refused(result, code)

    def restore_world(self):
        self.write(self.key, "invented key, not a real one\n", 0o600)
        self.use_known_hosts(f"{ADDRESS} {HOST_KEY}\n")
        self.use_settings()


# ======================================================================
# The log cannot be written
# ======================================================================

class LogRefusedTests(ServerRunTest):

    def test_refuses_with_124_when_the_log_folder_is_a_file(self):
        self.write(self.log_dir, "not a folder\n")
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 124, log_before={})
        with open(self.log_dir, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "not a folder\n")

    @unittest.skipIf(IS_ROOT, "root can write anywhere")
    def test_refuses_with_124_when_the_log_folder_cannot_be_written(self):
        os.mkdir(self.log_dir, 0o500)
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 124, log_before={})

    @unittest.skipIf(IS_ROOT, "root can write anywhere")
    def test_refuses_with_124_when_todays_log_file_cannot_be_written(self):
        day = self.today()
        os.mkdir(self.log_dir, 0o700)
        self.write(os.path.join(self.log_dir, f"{day}.log"), "", 0o400)
        before = self.log_snapshot()
        result = self.run_program(self.args("gex", COMMAND))
        self.same_day_or_skip(day)
        self.assert_refused(result, 124, log_before=before)


# ======================================================================
# The rules for the code, read from its source
# ======================================================================

class SourceTests(unittest.TestCase):

    def setUp(self):
        self.tree = ast.Module(body=[], type_ignores=[])    # every module of server-run's, as one
        for source in SOURCES:
            with open(source, encoding="utf-8") as handle:
                self.tree.body += ast.parse(handle.read()).body

    @unittest.expectedFailure  # waiting for the code
    def test_every_module_of_server_run_is_read(self):
        names = [os.path.basename(source) for source in SOURCES]
        self.assertEqual(names, ["masking.py", "serverrun.py","serverrunargs.py", "serverrunbase.py", "serverrunlog.py", "serverrunssh.py"])

    def test_first_line_is_env_python3(self):
        with open(PROGRAM, encoding="utf-8") as handle:
            self.assertEqual(handle.readline(), "#!/usr/bin/env python3\n")

    def test_the_masks_are_in_one_top_level_constant_named_MASKS(self):
        names = []
        for node in self.tree.body:
            if isinstance(node, ast.Assign):
                names += [target.id for target in node.targets if isinstance(target, ast.Name)]
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.append(node.target.id)
        self.assertIn("MASKS", names)

    def test_never_starts_a_shell(self):
        for node in ast.walk(self.tree):
            if (isinstance(node, ast.keyword) and node.arg == "shell"
                    and not (isinstance(node.value, ast.Constant) and node.value.value is False)):
                self.fail("a call passes shell= with something other than False")
            if isinstance(node, ast.Attribute) and node.attr in ("system", "popen", "getoutput",
                                                                 "getstatusoutput", "spawnl", "spawnlp"):
                self.fail(f"uses .{node.attr}")

    def imported(self):
        modules = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
        return modules

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "needs Python 3.10 or later to know the standard library")
    def test_imports_only_the_standard_library(self):
        # and this project's own package: server-run reads its settings through servertools.servers (PLAN.md)
        self.assertEqual(self.imported() - set(sys.stdlib_module_names) - {"servertools"}, set())

    def test_has_no_network_code_of_its_own(self):
        network = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib",
                   "xmlrpc", "socketserver", "asyncssh", "paramiko"}
        self.assertEqual(self.imported() & network, set())

    def test_never_names_ssh_by_an_absolute_path(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertIsNone(re.search(r"/ssh\Z", node.value), f"names {node.value!r}")


if __name__ == "__main__":
    unittest.main()
