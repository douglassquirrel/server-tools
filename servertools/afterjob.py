"""after-job: wait for a server job, copy its results home, stop the server when it is safe.

Runs on the Mac; connects by ssh only to a server in the project's settings file and known_hosts.
PLAN.md, "after-job", says what it does.
"""
import argparse
import contextlib
import functools
import itertools
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from servertools import copyhome, drivemarks, serverjobruns, servers, stops
from servertools.cardbase import CardError, format_duration, parse_duration
from servertools.cardhold import going_on
from servertools.cardstate import held_words
from servertools.copybase import SAME_NAME, Refused, of_one_name
from servertools.serverrunlog import write_lines
from servertools.servers import ServerError as AfterJobError
from servertools.servers import remote, ssh_argv

read_settings = functools.partial(servers.read_settings, program="after-job")
check_server = functools.partial(servers.check_server, program="after-job")


POLL = 60.0
RUN_MAY_END = 600.0  # how long a run of server-job that alone keeps the server up is waited for: the program that queued the job is often one, and ends soon after it
STALE_FOR = 600.0  # how long all is asked again where the answers of the server take a minute or more together
STOP_MAY_END = 60.0  # how long the stop command is waited for once it was asked to end
ASK_LIMIT = 300.0  # a question that the server does not answer in this time counts as a lost connection
MARKER_LINES = 5
GAP_CAP = 2 * POLL  # the most one gap between tries counts towards --give-up (not time asleep), but for the time that a question was waited for
HEARTBEAT = 3600.0  # how often a wait says it is still waiting
CARD_NEEDED = "3959c15"  # the first server-tools commit whose card has status --json
KEEP_AWAKE = "caffeinate"  # macOS: keeps the Mac from idle sleep while after-job runs


class Clock:
    """The real clock; tests hand main a fake one."""

    def now(self):
        return time.time()

    def sleep(self, seconds):
        time.sleep(seconds)


COSTING = " The server may still be running, and costing"


class Finished(Exception):
    """The run is over: the last line to say, and the exit code. Any code but 0 is an end without a stop that is known, and its last line says what that costs; `then` is what the person is to do about it."""

    def __init__(self, line, code, then=""):
        super().__init__(line)
        self.line = line
        self.code = code
        self.last_line = f"{line}{COSTING}{then}." if code else line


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
        self.log_failed = False
        self.stop_begun = False  # from here on nobody may say "not stopped"
        self.dry = args.dry_run

    def note(self, text):
        """Say one step, with its UTC time, on stdout and in the log. Neither ends the run by failing: hours of waiting and the stop hang on it."""
        now = self.clock.now()
        self.say(now, text)
        if self.log_failed:
            return
        try:
            self.log(now, text)
        except OSError as error:
            self.log_failed = True  # and is left alone from here on, as server-run leaves its own
            self.say(now, f"the log in {self.settings['log']} cannot be written ({error.strerror}): this run goes on without it.")

    def say(self, now, text):
        """One line on stdout; a screen or a file that takes nothing gets it with a later one, if it can by then."""
        with contextlib.suppress(OSError):
            print(f"{time.strftime('%H:%M:%SZ', time.gmtime(now))} {self.name}: {text}", flush=True)

    def log(self, now, text):
        """One line in the day's log; an OSError if it takes none."""
        if self.log_path is None:
            folder = self.settings["log"]
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.log_path = folder / f"after-job-{time.strftime('%Y-%m-%d', time.gmtime(now))}.log"
        descriptor = os.open(self.log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            write_lines(descriptor, [f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))} {self.name}: {text}"])
        finally:
            os.close(descriptor)

    def tried(self, answered, waited=0.0):
        """Count a try at the server. Time between tries counts at most GAP_CAP, and what the question itself was waited for, so that time
        the Mac spent asleep does not count towards giving up; say when the link is back."""
        now = self.clock.now()
        gap = min(now - self.last_try, GAP_CAP + waited)
        self.last_try = now
        if not answered:
            self.down_for = (self.down_for or 0) + gap
        elif self.down_for is not None:
            self.note(f"connected after {format_duration(self.down_for + gap)} without a "
                      "connection.")
            self.down_for = None

    def connection_lost(self, why="ssh exit 255", waited=0.0):
        """Note a lost connection and wait a minute, or give up after the give-up time."""
        self.tried(answered=False, waited=waited)
        if self.down_for >= self.args.give_up:
            raise Finished(f"not stopped: no connection for {format_duration(self.args.give_up)}, "
                           "so after-job gave up.", 123, then=": stop it by hand")
        self.note(f"no connection ({why}); asking again in {format_duration(POLL)}.")
        self.clock.sleep(POLL)

    def ask(self, parts):
        """Run a command on the server; (exit code, output), asking again while the link is down."""
        while True:
            why, waited = "ssh exit 255", 0.0
            try:
                done = servers.run_ssh(ssh_argv(self.settings, self.server, remote(parts)), ASK_LIMIT, stdin=subprocess.DEVNULL)
            except servers.SshNotStarted as error:
                done, why = None, str(error)
            else:
                if done is None:
                    why, waited = f"no answer in {format_duration(ASK_LIMIT)}", ASK_LIMIT
            if done and done.returncode == servers.NOT_FIRST:          # the card that would answer is the session's: another job may have this number there, and a stop would come in the midst
                raise Finished(f"not stopped: {drivemarks.refusal(done.stderr) or f'nothing is to be done on {self.name} now'}.", 124)
            if done and done.returncode != 255:
                self.tried(answered=True)
                return done.returncode, done.stdout
            if self.dry:
                raise Finished(f"no connection to {self.name} ({why}).", 123)
            self.connection_lost(why, waited)

    def card_status(self):
        """card's status on the server, as JSON, in the form that this module reads."""
        code, output = self.ask(self.server["card"] + ["status", "--json"])
        try:
            if code == 0:
                status = json.loads(output)
                if in_cards_form(status):
                    return status
                raise Finished(f"not stopped: card on {self.name} answered in a form that after-job does not know: bring server-tools "
                               "up to date there and on this Mac.", 124)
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
            jobs = jobs_running(status) + status["waiting"]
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
        """Copy a folder or file from the server into the local folder, by rsync."""
        while True:
            try:
                Path(local).mkdir(parents=True, exist_ok=True)
            except OSError as error:
                raise Finished(f"not stopped: the folder {local} cannot be made on this Mac ({error.strerror}): if it is on a drive, "
                               "is the drive in?", 125) from None
            try:
                found = copyhome.bring(self.settings, self.server, self.name, server_path,
                                       str(local), self.args.exclude)
                break
            except OSError as error:
                raise Finished(f"not stopped: {server_path} could not be copied to {local} ({error.strerror}).", 125) from None
            except Refused as refused:
                if refused.code == 153:
                    self.connection_lost()
                    continue
                text = refused.message[13:]
                raise Finished(f"not stopped: {text}.", 125)
        self.tried(answered=True)
        count = "1 file" if len(found["came"]) == 1 else f"{len(found['came'])} files"
        self.note(f"copied {server_path} to {local}: {count} came, {found['bytes']} bytes.")


def jobs_running(status):
    """Every job that has the card now: the first, and those that share a service with it (an older card names no others)."""
    return [status["running"], *status.get("running_beside", [])] if status["running"] else []


def in_cards_form(status):
    """Whether everything that this module reads in card's status is there, in card's form: looked at once, as an answer comes, so that no other place has to."""
    try:
        for job in [*jobs_running(status), *status["waiting"]]:
            _ = job["id"], job["who"], job["state"]
        for entry in status["ended"]:
            _ = entry["id"], entry["who"], entry["how"] != "ended" or entry["exit"]
        _ = status["reservation"] and held_words(status["reservation"])
        _ = going_on(status.get("holds") or [])
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError):
        return False
    return True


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
    wait_until_safe(run)
    run.note("safe to stop: card is idle and nobody is logged in.")
    stop_server(run)
    raise Finished(f"stopped {run.name} after {what}.", 0)


def wait_until_safe(run):
    """Return when stopping the server is safe; Finished if it is not, or not within RUN_MAY_END where only a run of server-job is in the way."""
    end = None
    while True:
        unsafe, only_a_run = why_unsafe(run)
        if not unsafe:
            return
        now = run.clock.now()
        if not only_a_run or (end is not None and now >= end):
            raise Finished(f"not stopped: {unsafe}.", 126)
        if end is None:
            end = now + RUN_MAY_END
            run.note(f"{unsafe}: looking again each minute, for {format_duration(RUN_MAY_END)}.")
        run.clock.sleep(POLL)


def why_unsafe(run, status=None, leave_out=None):
    """Why stopping the server now would not be safe, in words, None if it would be; and whether only a run of server-job is in the way.

    Card is asked last, as its answer changes soonest, and all again when that answer was long in coming (the connection was down). status is an answer that a dry run has already; leave_out is a card job not to count
    (the one a dry run would wait for). Finished where the answers are always long in coming, three times and for STALE_FOR.
    """
    end = None
    for turn in itertools.count(1):
        asked = run.clock.now()
        somebody = _why_logged_in(run)
        goes = serverjobruns.in_words(serverjobruns.told(*run.ask(serverjobruns.question())), f" on {run.name}")
        answer = status or run.card_status()
        now = run.clock.now()
        if status or now - asked < POLL:
            why = _why_card_is_used(run.name, answer, leave_out) or somebody
            return why or goes or None, bool(goes and not why)
        if end is None:
            end = now + STALE_FOR
            if not run.dry:
                run.note(f"the answers of {run.name} took {format_duration(now - asked)}: asking again, for {format_duration(STALE_FOR)}.")
        elif now >= end and turn > 2:
            raise Finished(f"not stopped: {run.name} takes so long to answer that who uses it cannot be told of one moment.", 126)


def _why_card_is_used(name, status, leave_out):
    """What card's status says that a stop would cut off, in words; None if nothing."""
    running = [job for job in jobs_running(status) if job["id"] != leave_out]
    waiting = [job for job in status["waiting"] if job["id"] != leave_out]
    if running:
        job = running[0]
        return f"card on {name} has job {job['id']} ({job['who']}) running"
    if waiting:
        job = waiting[0]
        return f"card on {name} has job {job['id']} ({job['who']}) waiting"
    if status["reservation"]:
        return f"card on {name} is reserved {held_words(status['reservation'])}"
    if status.get("holds"):
        return f"work is going on on {name}: {going_on(status['holds'])}"
    return None


def _why_logged_in(run):
    """Who is logged in on the server, or that it cannot be told, in words; None if nobody is that counts."""
    name = run.name
    code, output = run.ask(["who"])
    if code != 0:
        return f"cannot tell whether anybody is logged in on {name} (who ended with exit {code})"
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
            unsafe, _only_a_run = why_unsafe(run, status, leave_out=args.card_job)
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
    for job in jobs_running(status) + status["waiting"]:
        if job["id"] == number:
            return f"job {number} ({job['who']}) is {job['state']}."
    raise Finished(f"card on {name} does not know job {number}.", 124)


def run_here(run, key):
    """Run the stop or state command from the settings, here, with no shell; its exit code. What ends this run is handed on to it, and its own end waited for: cut off in the midst it would leave behind what it holds, a key say."""
    program = None
    try:
        with stops.putting_off_stops(unheard_too=False):
            program = subprocess.Popen(run.server[key], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
        said = program.communicate()
    except OSError as error:
        raise Finished(f"the {key} command could not start ({error.strerror}).", 127) from None
    except KeyboardInterrupt:
        if program is not None:
            let_it_end(run, key, program)
        raise
    note_all(run, key, said)
    return program.returncode


def let_it_end(run, key, program):
    """Ask this command to end, and wait for it; one that does not is not killed."""
    program.terminate()
    try:
        note_all(run, key, program.communicate(timeout=STOP_MAY_END))
    except subprocess.TimeoutExpired:
        run.note(f"{key}: it was asked to end, and has not yet: it goes on by itself.")


def note_all(run, key, said):
    for line in "".join(said).splitlines():
        run.note(f"{key}: {line}")


def stop_server(run):
    """Run the stop command, then the state command."""
    run.stop_begun = True
    code = run_here(run, "stop")
    if code:
        raise Finished(f"the stop command failed (exit {code}).", 127)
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
  126  not safe to stop (a card job, a reservation, a card hold, someone logged in, a run of server-job); nothing stopped
  127  the stop or state command failed or could not start
  128  after-job itself failed; the last line says whether the stop had been begun
  130  interrupted (Ctrl-C, a kill, a closed window but under nohup); nothing stopped, unless the last line says that the stop had been begun"""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="after-job", allow_abbrev=False,
        description="Wait for a job on a server to end, copy its results home, and stop the "
                    "server only when it is safe. The server must be in the settings file "
                    "(servers.conf here, unless --settings names another) and in its known_hosts.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", metavar="NAME", help="the server, as the settings file names it")
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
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
    for server_path, local in args.copy:
        if not server_path.startswith("/"):
            raise AfterJobError(f"after-job: --copy: {server_path} is not an absolute server "
                                "path: give it from /", 2)
        if os.path.exists(local) and not os.path.isdir(local):
            raise AfterJobError(f"after-job: --copy: {local} is not a folder", 2)
    same = same_names(args.copy)
    if same:
        raise AfterJobError(f"after-job: --copy: {same[0]} and {same[1]} {SAME_NAME}: give each a folder of its own", 2)
    return args


def same_names(pairs):
    """The first two of these (server path, folder here) that would come to one name in one folder; None if no two would."""
    folders = {}
    for server_path, local in pairs:
        folders.setdefault(os.path.realpath(local), []).append(server_path)
    return next(filter(None, map(of_one_name, folders.values())), None)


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
        args.settings = servers.settings_path(args.settings)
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
    with stops.ending_in_words():
        try:
            if args.dry_run:
                return dry_run(run)
            keep_awake()
            carry_out(run)  # always ends by raising Finished
        except Finished as finished:
            end = finished
        except KeyboardInterrupt:
            end = cut_short(run, "interrupted", 130)
        except Exception as error:  # noqa: BLE001 (nobody is there, and a traceback would leave a server up that nobody hears of)
            end = cut_short(run, f"after-job itself failed ({type(error).__name__}: {error})", 128)
        stops.hear_no_more()
        run.note(end.last_line)
    stops.leave_a_gone_screen()
    return end.code


def cut_short(run, why, code):
    """The end of a run that was not brought to its own: once the stop command was begun, whether the server stops is not known."""
    if run.stop_begun:
        return Finished(f"the stop command was begun, and it is not known whether {run.name} stops: {why}.", code)
    return Finished(f"not stopped: {why}.", code)


def keep_awake():
    """Keep the Mac from idle sleep for as long as this process lives, where caffeinate exists and can be started."""
    program = shutil.which(KEEP_AWAKE)
    if program:
        with contextlib.suppress(OSError):
            subprocess.Popen([program, "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
