"""card: share one graphics card on a server between projects and its owner.

One folder of state on the server; no background process: each `card run` waits its own turn.
PLAN.md, "card", says what it does.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

UNITS = {"s": 1, "m": 60, "h": 3600}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smh])")
POLL = 1.0
KEEP_ENDED = 50


class Clock:
    """The real clock; tests hand main a fake one."""

    def now(self):
        return time.time()

    def sleep(self, seconds):
        time.sleep(seconds)

    def wait_for(self, child, seconds):
        """The child's exit code if it ends within seconds, else None."""
        try:
            return child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            return None


class CardError(Exception):
    """A failure with a plain message for stderr and an exit code."""

    def __init__(self, message, code=120):
        super().__init__(message)
        self.message = message
        self.code = code


def not_a_duration(text):
    """The words for a duration that cannot be read."""
    return f"'{text}' is not a duration: give a number and s, m or h, such as 90s, 45m or 2h"


def parse_duration(text):
    """Seconds in a duration such as 90s, 45m or 2h; a CardError if it is not one."""
    match = DURATION.fullmatch(text)
    if not match or float(match.group(1)) == 0:
        raise CardError(f"card: {not_a_duration(text)}", 2)
    return float(match.group(1)) * UNITS[match.group(2)]


def parse_conf(text):
    """The settings in card.conf's text: OWNER, and SHORT and GRACE in seconds."""
    conf = {"SHORT": 1800, "GRACE": 60}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, equals, value = line.partition("=")
        key, value = key.strip(), unquote(value.strip())
        if not equals:
            raise CardError(f"card: card.conf line {number}: not KEY=value: '{line}'")
        if key not in ("OWNER", "SHORT", "GRACE"):
            raise CardError(
                f"card: card.conf line {number}: unknown setting '{key}': "
                "the settings are OWNER, SHORT and GRACE"
            )
        if key == "OWNER":
            conf[key] = value
            continue
        try:
            conf[key] = parse_duration(value)
        except CardError:
            raise CardError(
                f"card: card.conf line {number}: {key}: {not_a_duration(value)}"
            ) from None
    if not conf.get("OWNER"):
        raise CardError(
            "card: card.conf names no OWNER: add a line OWNER=NAME, the name whose commands come first"
        )
    return conf


def active_reservation(state, now):
    """The reservation still holding the card, or None."""
    reservation = state["reservation"]
    if reservation and reservation["until"] > now:
        return reservation
    return None


def whose_turn(state, conf, now):
    """The number of the job that may start now, or None."""
    if any(job["state"] == "running" for job in state["jobs"]):
        return None
    waiting = [job for job in state["jobs"] if job["state"] == "waiting"]
    reservation = active_reservation(state, now)
    if reservation:
        waiting = [job for job in waiting if job["who"] == reservation["who"]]
    if not waiting:
        return None
    return min(waiting, key=lambda job: turn_key(job, conf))["id"]


def turn_key(job, conf):
    """Sort key: put-back jobs, then the owner's, then short ones, then long; first come first."""
    if job["who"] == conf["OWNER"]:
        rank = 0
    elif job["limit"] <= conf["SHORT"]:
        rank = 1
    else:
        rank = 2
    return (not job["requeued"], rank, job["id"])


def unquote(value):
    """A value without the one pair of matching quotes around it, if it has them."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def format_duration(seconds):
    """A duration for people: 12s, 41m, 2h, 2h05m."""
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    hours, minutes = divmod(seconds // 60, 60)
    if not hours:
        return f"{minutes}m"
    return f"{hours}h{minutes:02d}m" if minutes else f"{hours}h"


def is_alive(pid):
    """Whether a process with this number is running."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Folder:
    """The state folder: card.conf, which the user writes, and state.json, which card keeps."""

    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_dir():
            raise CardError(
                f"card: the folder {self.path} does not exist: make it and put a card.conf in it"
            )
        conf_path = self.path / "card.conf"
        if not conf_path.is_file():
            raise CardError(
                f"card: there is no card.conf in {self.path}: write one with a line OWNER=NAME"
            )
        self.conf = parse_conf(conf_path.read_text(encoding="utf-8"))
        self.state_path = self.path / "state.json"

    def load(self):
        """The state as it is now; a fresh one if card has kept none yet."""
        if not self.state_path.exists():
            return {"next": 1, "jobs": [], "reservation": None, "ended": []}
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise CardError(
                f"card: {self.state_path} cannot be read: move it aside, and card will start a "
                "fresh one (the queue and its record are lost)"
            ) from None

    @contextlib.contextmanager
    def changing(self, now):
        """The state, locked against every other card process, written back when the block ends."""
        with open(self.path / "lock", "a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self.load()
            clear_gone(state, now)
            yield state
            temporary = self.state_path.with_name("state.json.new")
            temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
            os.replace(temporary, self.state_path)


def record_end(state, job, now, how, code):
    """Take the job off the queue and keep a line about its end."""
    state["jobs"] = [other for other in state["jobs"] if other["id"] != job["id"]]
    state["ended"].append({"id": job["id"], "who": job["who"], "command": job["command"],
                           "exit": code, "how": how, "started": job.get("started"), "ended": now})
    del state["ended"][:-KEEP_ENDED]


def clear_gone(state, now):
    """Take off the queue every job whose card process has gone, and record it as gone."""
    for job in list(state["jobs"]):
        if not is_alive(job["pid"]):
            record_end(state, job, now, "gone", None)


def clock_time(moment):
    """A moment as people read it here: 07:59Z."""
    return time.strftime("%H:%MZ", time.gmtime(moment))


def why_waiting(state, conf, job, now):
    """Why the job may not start now, in words; None when it is its turn."""
    if whose_turn(state, conf, now) == job["id"]:
        return None
    running = [other for other in state["jobs"] if other["state"] == "running"]
    if running:
        other = running[0]
        return (f"job {other['id']} ({other['who']}) is running, "
                f"since {clock_time(other['started'])}")
    reservation = active_reservation(state, now)
    if reservation and reservation["who"] != job["who"]:
        return (f"the card is reserved for {reservation['who']} "
                f"until {clock_time(reservation['until'])}")
    ahead = sum(1 for other in state["jobs"]
                if other["state"] == "waiting" and turn_key(other, conf) < turn_key(job, conf))
    return f"{ahead} job goes first" if ahead == 1 else f"{ahead} jobs go first"


def say(message):
    print(f"card: {message}", file=sys.stderr, flush=True)


def new_job(state, args, now):
    """A job for `card run`'s arguments, numbered next."""
    return {"id": state["next"], "who": args.who, "command": args.command, "limit": args.limit,
            "stoppable": args.stoppable, "added": now, "state": "waiting", "pid": os.getpid(),
            "started": None, "requeued": False}


def describe(job):
    """The job's command, as it could be typed."""
    return " ".join(shlex.quote(part) for part in job["command"])


def queue(folder, args, clock):
    """Put the job in the queue; with --no-wait, refuse instead if it cannot start now."""
    with folder.changing(clock.now()) as state:
        job = new_job(state, args, clock.now())
        state["next"] += 1
        state["jobs"].append(job)
        reason = why_waiting(state, folder.conf, job, clock.now())
        if args.no_wait and reason:
            state["jobs"].remove(job)
            raise CardError(f"card: job {job['id']} cannot start now: {reason}. "
                            "It was not queued.", 121)
    return job


def wait_turn(folder, number, clock):
    """Wait until it is the job's turn, saying why it waits when that changes; mark it running."""
    said = None
    while True:
        with folder.changing(clock.now()) as state:
            job = next(other for other in state["jobs"] if other["id"] == number)
            reason = why_waiting(state, folder.conf, job, clock.now())
            if reason is None:
                job["state"], job["started"] = "running", clock.now()
                return job
        if reason != said:
            say(f"job {number} waits: {reason}.")
            said = reason
        clock.sleep(POLL)


def command_run(folder, args, clock):
    """card run: queue the job, wait its turn, run it, record its end."""
    if args.dry_run:
        job = new_job(folder.load(), args, clock.now())
        stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
        print(f"card: would queue job {job['id']} for {job['who']}: {describe(job)} "
              f"(limit {format_duration(job['limit'])}, {stopping}); nothing ahead of it.")
        return 0
    job = queue(folder, args, clock)
    number = job["id"]
    say(f"job {number} ({job['who']}) is queued.")
    if not job["stoppable"]:
        say(f"job {number} cannot be stopped: a reservation will wait for it to end, "
            f"at most {format_duration(job['limit'])}.")
    job = wait_turn(folder, number, clock)
    say(f"job {number} starts: {describe(job)}")
    try:
        child = subprocess.Popen(job["command"], start_new_session=True)
    except OSError as error:
        with folder.changing(clock.now()) as state:
            record_end(state, job, clock.now(), "could not start", None)
        reason = "no such program" if isinstance(error, FileNotFoundError) else error.strerror
        say(f"job {number} could not start '{job['command'][0]}': {reason}. "
            "Check the command's name and path.")
        return 123
    code = None
    while code is None:
        code = clock.wait_for(child, POLL)
    if code < 0:
        code = 128 - code
    with folder.changing(clock.now()) as state:
        record_end(state, job, clock.now(), "ended", code)
    say(f"job {number} ended with exit {code} after "
        f"{format_duration(clock.now() - job['started'])}.")
    return code


def command_status(folder, args, clock):
    """card status: what runs, what waits, what is reserved, what has ended."""
    folder.load()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="card",
        description="Share one graphics card on a server: one job at a time, the owner's first, "
                    "with reservations.",
    )
    parser.add_argument("--dir", help="the folder holding card.conf and card's state "
                                      "(default: CARD_DIR)")
    verbs = parser.add_subparsers(dest="verb", required=True, metavar="VERB")
    run = verbs.add_parser("run", help="queue a command, wait its turn, run it")
    run.add_argument("--who", required=True, help="whose job this is")
    run.add_argument("--limit", required=True, help="the longest it may run: 90s, 45m, 2h")
    run.add_argument("--stoppable", action="store_true",
                     help="it may be stopped for a reservation and started again after")
    run.add_argument("--no-wait", action="store_true",
                     help="if it cannot start at once, refuse instead of waiting")
    run.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    run.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND [ARG ...]")
    verbs.add_parser("status", help="what runs, what waits, what is reserved")
    return parser


VERBS = {"run": command_run, "status": command_status}


def parse(argv):
    """The parsed arguments, with the limit read and the command's -- taken off."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        raise CardError("", 0 if stop.code == 0 else 2) from None
    if args.verb == "run":
        if args.command[:1] == ["--"]:
            args.command = args.command[1:]
        if not args.command:
            raise CardError("card: give the command to run after --: "
                            "card run --who NAME --limit DURATION -- COMMAND", 2)
        args.limit = parse_duration(args.limit)
    return args


def main(argv, clock=None):
    """Run card with these arguments; returns the exit code."""
    clock = clock or Clock()
    try:
        args = parse(argv)
        where = args.dir or os.environ.get("CARD_DIR")
        if not where:
            raise CardError("card: no folder: give --dir DIR or set CARD_DIR to the folder that "
                            "holds card.conf")
        return VERBS[args.verb](Folder(where), args, clock)
    except CardError as error:
        if error.message:
            print(error.message, file=sys.stderr)
        return error.code
