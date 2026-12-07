"""after-job: wait for a server job, copy its results home, stop the server when it is safe.

Runs on the Mac; connects by ssh only to a server in the project's settings file and known_hosts.
PLAN.md, "after-job", says what it does.
"""
import argparse
import configparser
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

from servertools.card import CardError, format_duration, parse_duration

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.:-]*")
USER = re.compile(r"[A-Za-z_][A-Za-z0-9._-]*")
BAD_PATH = re.compile(r'[%"\x00-\x1f\x7f]')
SERVER_KEYS = ("address", "user", "key", "port", "card", "stop", "state")
COMMAND_KEYS = ("card", "stop", "state")


class AfterJobError(Exception):
    """A failure with a plain message for stderr and an exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def read_settings(path):
    """The project's settings: its log folder, known_hosts and servers, paths made whole."""
    path = Path(path)
    if not path.is_file():
        raise AfterJobError(f"after-job: there is no settings file {path}: write one as the "
                            "README shows", 120)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
    except (configparser.Error, OSError, UnicodeDecodeError) as error:
        first = str(error).splitlines()[0]
        raise AfterJobError(f"after-job: {path} cannot be read as settings: {first}", 120) from None

    def wrong(problem):
        return AfterJobError(f"after-job: {path}: {problem}", 120)

    settings = {"servers": {}}
    for section in parser.sections():
        if section == "project":
            settings.update(read_project(parser[section], path.parent, wrong))
        elif section.startswith("server "):
            name = section[len("server "):]
            settings["servers"][name] = read_server(name, parser[section], path.parent, wrong)
        else:
            raise wrong(f"unknown section [{section}]: the sections are [project] and "
                        "[server NAME]")
    if "log" not in settings:
        raise wrong("[project] needs log and known_hosts")
    return settings


def read_project(section, folder, wrong):
    """The [project] section: the log folder and known_hosts."""
    for key in section:
        if key not in ("log", "known_hosts"):
            raise wrong(f"[project] has an unknown key '{key}': it has log and known_hosts")
    if set(section) != {"log", "known_hosts"}:
        raise wrong("[project] needs log and known_hosts")
    return {key: whole_path(section[key], folder, "[project]", key, wrong) for key in section}


def read_server(name, section, folder, wrong):
    """One [server NAME] section."""
    where = f"[server {name}]"
    if not NAME.fullmatch(name):
        raise wrong(f"{where}: a name is letters, digits, '.', '_' and '-', beginning with a "
                    "letter or digit")
    for key in section:
        if key not in SERVER_KEYS:
            raise wrong(f"{where} has an unknown key '{key}': a server may have address, user, "
                        "key, port, card, stop and state")
    if not {"address", "user", "key"} <= set(section):
        raise wrong(f"{where} needs address, user and key")
    address, user = section["address"], section["user"]
    if not ADDRESS.fullmatch(address):
        raise wrong(f"{where} address '{address}': an address is letters, digits, '.', ':' and "
                    "'-', beginning with a letter or digit")
    if not USER.fullmatch(user):
        raise wrong(f"{where} user '{user}': a user is letters, digits, '.', '_' and '-', "
                    "beginning with a letter or '_'")
    port = section.get("port", "22")
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise wrong(f"{where} port '{port}': a port is a number, 1 to 65535")
    server = {"address": address, "user": user, "port": int(port),
              "key": whole_path(section["key"], folder, where, "key", wrong)}
    for key in COMMAND_KEYS:
        server[key] = split_command(section[key], where, key, wrong) if key in section else None
    return server


def whole_path(value, folder, where, key, wrong):
    """A path from the settings: ~ is the home folder, a relative one is from the settings folder."""
    if BAD_PATH.search(value):
        raise wrong(f"{where} {key} '{value}': a path may not have %, \" or a control character "
                    "in it")
    return folder / Path(value).expanduser()


def split_command(value, where, key, wrong):
    """A command from the settings, split into words as a shell would, never run by one."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise wrong(f'{where} {key}: "{value}" cannot be split into words: {error}') from None


def check_server(settings, name):
    """The server, if it may be reached: in the settings, in known_hosts, its key readable (L1)."""
    servers = settings["servers"]
    if name not in servers:
        raise AfterJobError(f"after-job: there is no server '{name}' in the settings file: it has "
                            f"{', '.join(sorted(servers))}", 121)
    server = servers[name]
    known_hosts = settings["known_hosts"]
    try:
        lines = known_hosts.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise AfterJobError(f"after-job: {known_hosts} cannot be read ({error}): check the "
                            "known_hosts path in the settings file", 121) from None
    host = server["address"] if server["port"] == 22 else f"[{server['address']}]:{server['port']}"
    if not any(host in line.split()[0].split(",") for line in lines
               if line.strip() and line.lstrip()[0] not in "#|@"):
        raise AfterJobError(f"after-job: server {name} ({server['address']}) has no line in "
                            f"{known_hosts}: add its host key there first; after-job never adds "
                            "one", 121)
    try:
        with open(server["key"], "rb"):
            pass
    except OSError:
        raise AfterJobError(f"after-job: the key {server['key']} for server {name} cannot be "
                            "read: check the path in the settings file", 122) from None
    return server


def ssh_argv(settings, server, command):
    """ssh's arguments for one command on the server, as the server-run task gives them."""
    return ["ssh", "-F", "/dev/null", "-i", str(server["key"]), "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{settings["known_hosts"]}"',
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=6", "-o", "ConnectTimeout=30",
            "-p", str(server["port"]), "-T", "--", f"{server['user']}@{server['address']}",
            command]


def remote(parts):
    """A command for the server's shell, each part quoted so it arrives whole."""
    return " ".join(shlex.quote(part) for part in parts)


POLL = 60.0
MARKER_LINES = 5
GAP_CAP = 2 * POLL  # the most one gap between tries counts towards --give-up (not time asleep)
HEARTBEAT = 3600.0  # how often a wait says it is still waiting
CARD_NEEDED = "3959c15"  # the first server-tools commit whose card has status --json
KEEP_AWAKE = "caffeinate"  # macOS: keeps the Mac from idle sleep while after-job runs


class Clock:
    """The real clock; tests hand main a fake one."""

    def now(self):
        return time.time()

    def sleep(self, seconds):
        time.sleep(seconds)


class Finished(Exception):
    """The run is over: the last line to say, and the exit code."""

    def __init__(self, line, code):
        super().__init__(line)
        self.line = line
        self.code = code


class Waiting:
    """A wait, begun once the server has first answered: says so, then once each hour."""

    def __init__(self, run, what, first_line):
        self.run, self.what = run, what
        self.started = run.clock.now()
        self.next_line = self.started + HEARTBEAT
        run.note(first_line)

    def still(self, state):
        """Say it is still waiting, if an hour has gone by since the last time it said so."""
        now = self.run.clock.now()
        if now >= self.next_line:
            self.run.note(f"still waiting for {self.what}, which is {state} "
                          f"({format_duration(now - self.started)} so far).")
            self.next_line += HEARTBEAT


class Run:
    """One run of after-job against one server: its log, its connections, its clock."""

    def __init__(self, settings, name, server, args, clock):
        self.settings, self.name, self.server, self.args, self.clock = (
            settings, name, server, args, clock)
        self.last_try = clock.now()
        self.down_for = None  # seconds of failed tries since the last answer; None while connected
        self.log_path = None
        self.dry = args.dry_run

    def note(self, text):
        """Say one step, with its UTC time, on stdout and in the log."""
        now = self.clock.now()
        print(f"{time.strftime('%H:%M:%SZ', time.gmtime(now))} {self.name}: {text}", flush=True)
        if self.log_path is None:
            folder = self.settings["log"]
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.log_path = folder / f"after-job-{time.strftime('%Y-%m-%d', time.gmtime(now))}.log"
        line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))} {self.name}: {text}\n"
        descriptor = os.open(self.log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as log:
            log.write(line)

    def tried(self, answered):
        """Count a try at the server. Time between tries counts at most GAP_CAP, so that time
        the Mac spent asleep does not count towards giving up; say when the link is back."""
        now = self.clock.now()
        gap = min(now - self.last_try, GAP_CAP)
        self.last_try = now
        if not answered:
            self.down_for = (self.down_for or 0) + gap
        elif self.down_for is not None:
            self.note(f"connected after {format_duration(self.down_for + gap)} without a "
                      "connection.")
            self.down_for = None

    def connection_lost(self):
        """Note a lost connection and wait a minute, or give up after the give-up time."""
        self.tried(answered=False)
        if self.down_for >= self.args.give_up:
            raise Finished(f"not stopped: no connection for {format_duration(self.args.give_up)}, "
                           "so after-job gave up. The server may still be running, and costing: "
                           "stop it by hand.", 123)
        self.note(f"no connection (ssh exit 255); asking again in {format_duration(POLL)}.")
        self.clock.sleep(POLL)

    def ask(self, parts):
        """Run a command on the server; (exit code, output), asking again while the link is down."""
        while True:
            done = subprocess.run(ssh_argv(self.settings, self.server, remote(parts)),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  check=False)
            if done.returncode != 255:
                self.tried(answered=True)
                return done.returncode, done.stdout
            if self.dry:
                raise Finished(f"no connection to {self.name} (ssh exit 255).", 123)
            self.connection_lost()

    def card_status(self):
        """card's status on the server, as JSON."""
        code, output = self.ask(self.server["card"] + ["status", "--json"])
        try:
            if code == 0:
                return json.loads(output)
        except ValueError:
            pass
        if code == 2:
            raise Finished(f"not stopped: card on {self.name} is too old for after-job (it has no "
                           "status --json): bring it up to date on the server (server-tools "
                           f"{CARD_NEEDED} or later).", 124)
        raise Finished(f"not stopped: card on {self.name} did not answer as expected (exit {code}).",
                       124)

    def wait_for_card_job(self):
        """Wait until card says the job has ended; its ending."""
        number = self.args.card_job
        waiting = None
        while True:
            status = self.card_status()
            waiting = waiting or Waiting(self, f"card job {number}", f"waiting for card job {number}.")
            for entry in status["ended"]:
                if entry["id"] == number:
                    if entry["how"] == "ended":
                        self.note(f"job {number} ended with exit {entry['exit']}.")
                    else:
                        self.note(f"job {number} ended: {entry['how']}.")
                    return entry
            jobs = ([status["running"]] if status["running"] else []) + status["waiting"]
            mine = [job for job in jobs if job["id"] == number]
            if not mine:
                raise Finished(f"not stopped: card on {self.name} does not know job {number}.", 124)
            waiting.still(mine[0]["state"])
            self.clock.sleep(POLL)

    def wait_for_tmux(self):
        """Wait until the tmux session on the server has gone."""
        session = self.args.tmux
        waiting = None
        while True:
            code, _output = self.ask(["tmux", "has-session", "-t", f"={session}"])
            waiting = waiting or Waiting(self, f"tmux session {session}",
                                         f"waiting for tmux session {session} to end.")
            if code == 1:
                self.note(f"tmux session {session} has gone.")
                return
            if code != 0:
                raise Finished(f"not stopped: tmux on {self.name} did not answer as expected "
                               f"(exit {code}).", 124)
            waiting.still("running")
            self.clock.sleep(POLL)

    def marker_problem(self):
        """Why the log does not show the job ended as expected; None if its marker is there."""
        log, marker = self.args.log, self.args.marker
        code, output = self.ask(["tail", "-n", str(MARKER_LINES), log])
        if code:
            return f"the log {log} on {self.name} cannot be read (tail: exit {code})"
        if any(marker in line for line in output.splitlines()):
            return None
        return (f"tmux session {self.args.tmux} has gone, but \"{marker}\" is not in the last "
                f"lines of {log}")

    def copy(self, server_path, local):
        """Copy a folder or file from the server into the local folder, by tar over ssh."""
        source = PurePosixPath(server_path)
        parts = (["tar", "-C", str(source.parent), "-cf", "-"]
                 + [f"--exclude={pattern}" for pattern in self.args.exclude] + [source.name])
        local = Path(local)
        while True:
            local.mkdir(parents=True, exist_ok=True)
            ssh = subprocess.Popen(ssh_argv(self.settings, self.server, remote(parts)),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
            here = subprocess.Popen(["tar", "-C", str(local), "-xf", "-"], stdin=ssh.stdout)
            ssh.stdout.close()
            here_code, ssh_code = here.wait(), ssh.wait()
            if ssh_code != 255:
                break
            self.connection_lost()
        self.tried(answered=True)
        if ssh_code or here_code:
            where = f"tar on the server: exit {ssh_code}" if ssh_code else f"tar here: exit {here_code}"
            raise Finished(f"not stopped: the copy of {server_path} failed ({where}).", 125)
        files = [path for path in (local / source.name).rglob("*") if path.is_file()]
        if (local / source.name).is_file():
            files = [local / source.name]
        size = sum(path.stat().st_size for path in files)
        count = "1 file" if len(files) == 1 else f"{len(files)} files"
        self.note(f"copied {server_path} to {local}: {count}, {size} bytes.")


def outcome_problem(args, ending):
    """Why the job did not end as expected, in words; None if it did."""
    number = args.card_job
    if ending["how"] != "ended":
        return f"job {number} did not end by itself: {ending['how']}"
    if ending["exit"] != args.expect_exit:
        return f"job {number} ended with exit {ending['exit']}, not {args.expect_exit}"
    return None


def carry_out(run):
    """Wait, copy, and say how it ended; raises Finished with the last line."""
    args = run.args
    if args.card_job is not None:
        what = f"job {args.card_job}"
        ending = run.wait_for_card_job()
    else:
        what = f"tmux session {args.tmux}"
        run.wait_for_tmux()
    for server_path, local in args.copy:
        run.copy(server_path, local)
    problem = outcome_problem(args, ending) if args.card_job is not None else run.marker_problem()
    if problem:
        raise Finished(f"not stopped: {problem}.", 124)
    if not args.stop:
        raise Finished(f"done: {what} ended as expected; nothing stopped (no --stop).", 0)
    unsafe = why_unsafe(run)
    if unsafe:
        raise Finished(f"not stopped: {unsafe}.", 126)
    run.note("safe to stop: card is idle and nobody is logged in.")
    stop_server(run)
    raise Finished(f"stopped {run.name} after {what}.", 0)


def why_unsafe(run, status=None, leave_out=None):
    """Why stopping the server now would not be safe, in words; None if it would be.

    leave_out is a card job not to count (the one a dry run would wait for).
    """
    status = status or run.card_status()
    name = run.name
    running = [job for job in [status["running"]] if job and job["id"] != leave_out]
    waiting = [job for job in status["waiting"] if job["id"] != leave_out]
    if running:
        job = running[0]
        return f"card on {name} has job {job['id']} ({job['who']}) running"
    if waiting:
        job = waiting[0]
        return f"card on {name} has job {job['id']} ({job['who']}) waiting"
    if status["reservation"]:
        held = status["reservation"]
        until = time.strftime("%H:%MZ", time.gmtime(held["until"]))
        return f"card on {name} is reserved for {held['who']} until {until}"
    _code, output = run.ask(["who"])
    people = sorted({line.split()[0] for line in output.splitlines() if line.strip()}
                    - set(run.args.ignore_user))
    if people:
        verb = "is" if len(people) == 1 else "are"
        return f"{', '.join(people)} {verb} logged in on {name}"
    return None


def dry_run(run):
    """Look once and say what a real run would do; copy, stop and log nothing. Its exit code."""
    args, name = run.args, run.name
    print(f"dry run: {name} is in the settings and in known_hosts, and its key can be read.")
    status = None
    try:
        if args.card_job is not None:
            status = run.card_status()
            where = card_job_now(status, args.card_job, name)
            still_going, then = "has ended" not in where, ""
        else:
            code, _output = run.ask(["tmux", "has-session", "-t", f"={args.tmux}"])
            still_going = code == 0
            where = f"tmux session {args.tmux} {'is running' if still_going else 'has gone'}."
            then = f", then look for \"{args.marker}\" in the last lines of {args.log}"
        print(f"dry run: {where}")
        if still_going:
            print(f"dry run: would wait for it, asking every {format_duration(POLL)}, giving up "
                  f"after {format_duration(args.give_up)} without a connection{then}.")
        for server_path, local in args.copy:
            leaving = f", leaving out {', '.join(args.exclude)}" if args.exclude else ""
            print(f"dry run: would copy {server_path} to {local}{leaving}.")
        if args.stop:
            unsafe = why_unsafe(run, status, leave_out=args.card_job)
            now = f"it would not: {unsafe}" if unsafe else (
                "it would: card is otherwise idle and nobody is logged in")
            ends = (f"job {args.card_job} ends with exit {args.expect_exit}"
                    if args.card_job is not None else "the log has the marker")
            print(f"dry run: would stop {name} if {ends} and every copy succeeds; as things are "
                  f"now, {now}.")
        else:
            print(f"dry run: would not stop {name} (no --stop).")
    except Finished as finished:
        print(f"dry run: {finished.line}")
        return finished.code
    print("dry run: nothing copied, nothing stopped, no log written.")
    return 0


def card_job_now(status, number, name):
    """Where the card job stands now, in words; Finished if card does not know it."""
    for entry in status["ended"]:
        if entry["id"] == number:
            how = f"exit {entry['exit']}" if entry["how"] == "ended" else entry["how"]
            return f"job {number} ({entry['who']}) has ended: {how}."
    for job in [status["running"]] + status["waiting"]:
        if job and job["id"] == number:
            return f"job {number} ({job['who']}) is {job['state']}."
    raise Finished(f"card on {name} does not know job {number}.", 124)


def run_here(run, key):
    """Run the stop or state command from the settings, here, with no shell; (exit code, output)."""
    try:
        done = subprocess.run(run.server[key], stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, check=False)
    except OSError as error:
        raise Finished(f"the {key} command could not start ({error.strerror}): the server may "
                       "still be running.", 127) from None
    for line in (done.stdout + done.stderr).splitlines():
        run.note(f"{key}: {line}")
    return done.returncode


def stop_server(run):
    """Run the stop command, then the state command."""
    code = run_here(run, "stop")
    if code:
        raise Finished(f"the stop command failed (exit {code}): the server may still be running.",
                       127)
    code = run_here(run, "state")
    if code:
        raise Finished(f"the stop command ran, but the state command failed (exit {code}): look "
                       "at the server's state yourself.", 127)


EXIT_CODES = """exit codes:
  0    done: the job ended as expected (and, with --stop, the server was stopped)
  2    bad arguments
  120  the settings file is missing or wrong, or lacks card, stop or state for this run
  121  the server is refused: not in the settings file or not in known_hosts
  122  the server's key cannot be read
  123  gave up: no connection for the --give-up time; nothing stopped
  124  the job did not end as expected, or card or tmux did not answer; nothing stopped
  125  a copy failed; nothing stopped
  126  not safe to stop (a card job, a reservation, someone logged in); nothing stopped
  127  the stop or state command failed or could not start
  130  interrupted (Ctrl-C); nothing stopped"""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="after-job",
        description="Wait for a job on a server to end, copy its results home, and stop the "
                    "server only when it is safe. The server must be in the settings file "
                    "(servers.conf here, unless --settings names another) and in its known_hosts.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", metavar="NAME", help="the server, as the settings file names it")
    parser.add_argument("--settings", default="servers.conf",
                        help="the settings file (default: servers.conf here)")
    parser.add_argument("--card-job", type=int, metavar="N", help="wait for card job N")
    parser.add_argument("--expect-exit", type=int, default=0, metavar="CODE",
                        help="the exit code that counts as ended well (default 0)")
    parser.add_argument("--tmux", metavar="SESSION", help="wait until this tmux session has gone")
    parser.add_argument("--log", metavar="PATH", help="with --tmux: the log on the server")
    parser.add_argument("--marker", metavar="TEXT", help="with --tmux: the line that says it is done")
    parser.add_argument("--copy", nargs=2, action="append", default=[],
                        metavar=("SERVER_PATH", "LOCAL_FOLDER"), help="copy this home afterwards")
    parser.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                        help="leave out what matches, in every copy")
    parser.add_argument("--stop", action="store_true", help="stop the server if it is safe")
    parser.add_argument("--ignore-user", action="append", default=[], metavar="NAME",
                        help="someone logged in who does not stop a stop")
    parser.add_argument("--give-up", default="1h", metavar="DURATION",
                        help="give up after this long with no connection (default 1h)")
    parser.add_argument("--dry-run", action="store_true",
                        help="look once and say what would be done; copy and stop nothing")
    return parser


def parse(argv):
    """The arguments, checked."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        raise AfterJobError("", 0 if stop.code == 0 else 2) from None
    if (args.card_job is None) == (args.tmux is None):
        raise AfterJobError("after-job: say what to wait for: --card-job N, or --tmux SESSION "
                            "--log PATH --marker TEXT", 2)
    if args.tmux is not None and (args.log is None or args.marker is None):
        raise AfterJobError("after-job: --tmux needs --log PATH and --marker TEXT too", 2)
    try:
        args.give_up = parse_duration(args.give_up)
    except CardError as error:
        raise AfterJobError(f"after-job: --give-up: {error.message[len('card: '):]}", 2) from None
    return args


def needed_keys(args):
    """The server's settings keys this run needs."""
    return (["card"] if args.card_job is not None or args.stop else []) + (
        ["stop", "state"] if args.stop else [])


HOW_TO_ADD = {"card": "card = THE CARD COMMAND ON THE SERVER",
              "stop": "stop = THE COMMAND THAT STOPS IT",
              "state": "state = THE COMMAND THAT SAYS ITS STATE"}


def main(argv, clock=None):
    """Run after-job with these arguments; returns the exit code."""
    clock = clock or Clock()
    try:
        args = parse(argv)
        args.settings = Path(args.settings).absolute()
        settings = read_settings(args.settings)
        server = check_server(settings, args.name)
        for key in needed_keys(args):
            if server[key] is None:
                raise AfterJobError(f"after-job: server {args.name} has no {key} in "
                                    f"{args.settings}: add a line {HOW_TO_ADD[key]}", 120)
    except AfterJobError as error:
        if error.message:
            print(error.message, file=sys.stderr)
        return error.code
    run = Run(settings, args.name, server, args, clock)
    try:
        if args.dry_run:
            return dry_run(run)
        keep_awake()
        carry_out(run)  # always ends by raising Finished
    except Finished as finished:
        run.note(finished.line)
        return finished.code
    except KeyboardInterrupt:
        run.note("not stopped: interrupted.")
        return 130


def keep_awake():
    """Keep the Mac from idle sleep for as long as this process lives, where caffeinate exists."""
    program = shutil.which(KEEP_AWAKE)
    if program:
        subprocess.Popen([program, "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
