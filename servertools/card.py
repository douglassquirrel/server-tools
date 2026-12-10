"""card: share one graphics card on a server between projects and its owner.

One folder of state on the server; no background process: each `card run` waits its own turn.
PLAN.md, "card", says what it does.
"""
import argparse
import calendar
import contextlib
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

UNITS = {"s": 1, "m": 60, "h": 3600}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smh])")
POLL = 1.0
KEEP_ENDED = 50
NAME_LONGEST = 40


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
        key, equals, raw = line.partition("=")
        key, value = key.strip(), unquote(raw.strip())
        if not equals:
            raise CardError(f"card: card.conf line {number}: not KEY=value: '{line}'")
        if key not in ("OWNER", "SHORT", "GRACE", "FREE", "MEMORY", "SHUTDOWN", "SHUTDOWN_CANCEL", "SERVICES"):
            raise CardError(
                f"card: card.conf line {number}: unknown setting '{key}': "
                "the settings are OWNER, SHORT, GRACE, FREE, MEMORY, SHUTDOWN, SHUTDOWN_CANCEL and SERVICES"
            )
        if key in ("OWNER", "SERVICES"):
            conf[key] = value
        elif key in ("FREE", "MEMORY", "SHUTDOWN", "SHUTDOWN_CANCEL"):
            conf[key] = split_setting(raw.strip(), number, key)
        else:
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


SERVICE_KEYS = ("START", "STOP", "HEALTH", "MAINTAINER", "NEEDS")


def service_error(name, message):
    """A CardError with exit code 129 and the standard prefix for service errors."""
    return CardError(f"card: service {name}: {message}", 129)


def parse_service(text, name):
    """Parse the text of a service file NAME.conf into its parts. Raises CardError (code 129) on problems."""
    data = {"name": name, "start": None, "stop": None, "health": None, "maintainer": None, "needs": None}
    keys_seen = set()

    for number, line in enumerate(text.splitlines(), 1):
        line_stripped = line.strip()
        if not line_stripped or line_stripped.startswith("#"):
            continue
        key, raw_value = parse_service_line(line_stripped, number, name)
        value = unquote(raw_value)
        if not value:
            raise service_error(name, f"{name}.conf: {key} is empty")
        keys_seen.add(key)
        if key in ("START", "STOP", "HEALTH"):
            data[key.lower()] = split_service_command(value, number, key, name)
        elif key == "MAINTAINER":
            data["maintainer"] = value
        elif key == "NEEDS":
            data["needs"] = value

    for required in ("START", "STOP", "HEALTH", "MAINTAINER"):
        if required not in keys_seen:
            raise service_error(name, f"{name}.conf has no {required}: a service file needs START, STOP, HEALTH and MAINTAINER")

    return data


def split_service_command(value, number, key, name):
    """Split a command string from a service file into words; raises CardError if it fails."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise service_error(
            name,
            f'{name}.conf line {number}: {key}: "{value}" cannot be split into words: {error}'
        ) from None


def parse_service_line(line, number, name):
    """Split one non-blank line of a service file into KEY and raw VALUE; raises CardError if bad."""
    if "=" not in line:
        raise service_error(name, f"{name}.conf line {number}: not KEY=value: '{line}'")
    key, _, raw_value = line.partition("=")
    key = key.strip()
    raw_value = raw_value.strip()
    if key not in SERVICE_KEYS:
        raise service_error(
            name,
            f"{name}.conf line {number}: unknown setting '{key}': a service file has START, STOP, HEALTH, MAINTAINER and NEEDS"
        )
    return key, raw_value


def check_service_folder(folder_path):
    """Check that the services folder exists and is safe. Returns path or raises CardError."""
    if not folder_path.exists():
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    st = os.lstat(folder_path)
    if not stat.S_ISDIR(st.st_mode):
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    uid = os.getuid()
    if st.st_uid != uid:
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    return folder_path


def check_service_file(file_path):
    """Check that the service file is safe. Returns True if usable, False if unusable (logging reason)."""
    name = file_path.stem

    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        return False, f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"

    try:
        st = os.lstat(file_path)
    except OSError:
        return False, f"{file_path.name} cannot be read"

    if not stat.S_ISREG(st.st_mode):
        return False, f"{file_path.name} is a link, not a plain file"

    uid = os.getuid()
    if st.st_uid != uid:
        return False, f"{file_path.name} can be written by others than card's user"

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False, f"{file_path.name} can be written by others than card's user"

    return True, None


def format_command(command):
    """Format a command list as a string suitable for display."""
    return " ".join(shlex.quote(part) for part in command)


def get_services_list(folder):
    """Get the list of usable services and unusable files from the configured folder."""
    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        return [], [], None

    services_dir = resolve_services_folder(services_dir_str, folder.path)

    try:
        check_service_folder(services_dir)
    except CardError as e:
        return [], [], e

    usable = []
    unusable = []

    for entry in sorted(services_dir.iterdir()):
        if entry.suffix != ".conf":
            continue
        process_service_entry(entry, usable, unusable)

    return usable, unusable, None


def resolve_services_folder(services_dir_str, base_path):
    """Resolve the SERVICES path relative to card's folder if needed."""
    services_dir = Path(services_dir_str)
    if not services_dir.is_absolute():
        services_dir = base_path / services_dir_str
    return services_dir


def process_service_entry(entry, usable, unusable):
    """Check safety and parse one service file entry; add to usable or unusable lists."""
    ok, why = check_service_file(entry)
    if not ok:
        unusable.append({"name": entry.stem, "why": why})
        return

    try:
        content = entry.read_text(encoding="utf-8")
        service_data = parse_service(content, entry.stem)
        usable.append(service_data)
    except CardError as e:
        msg = e.message.replace(f"card: service {entry.stem}: ", "", 1)
        unusable.append({"name": entry.stem, "why": msg})


def command_services(folder, args, clock):
    """card services: list services or check one."""
    if args.check:
        return do_check_service(folder, args.check)

    usable, unusable, err = get_services_list(folder)

    if err:
        print(err.message, file=sys.stderr)
        return err.code

    if not folder.conf.get("SERVICES"):
        print("No services: card.conf names no SERVICES folder.")
        return 0

    if args.json:
        print(json.dumps({"services": usable, "unusable": unusable}))
        return 129 if unusable else 0

    for service in usable:
        maintainer_part = f" ({service['maintainer']})"
        needs_part = f", needs {service['needs']}" if service['needs'] else ""
        print(f"{service['name']}{maintainer_part}{needs_part}")
        print(f"  start: {format_command(service['start'])}")
        print(f"  stop: {format_command(service['stop'])}")
        print(f"  health: {format_command(service['health'])}")
    for bad in unusable:
        print(f"{bad['name']}: cannot be used: {bad['why']}")

    return 129 if unusable else 0


def do_check_service(folder, name):
    """Check a specific service."""
    file_path = find_service_file(folder, name)
    ok, why = check_service_file(file_path)
    if not ok:
        raise service_error(name, why)

    content = file_path.read_text(encoding="utf-8")
    service_data = parse_service(content, name)

    programs = []
    for key in ("start", "stop", "health"):
        cmd = service_data[key]
        program = cmd[0]
        programs.append(program)
        check_program_exists(name, key.upper(), program)

    progs_str = ", ".join(programs)
    print(f"card: service {name}: the file is right, and its programs are there ({progs_str}).")
    return 0


def find_service_file(folder, name):
    """Find the path to a service file, checking name validity and folder safety. Raises CardError if not found."""
    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        raise service_error(
            name,
            f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"
        )

    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        raise CardError(f"card: there is no service '{name}': card.conf names no SERVICES folder", 121)

    services_dir = resolve_services_folder(services_dir_str, folder.path)
    check_service_folder(services_dir)

    file_path = services_dir / f"{name}.conf"
    if not file_path.exists():
        all_names = [p.stem for p in services_dir.glob("*.conf") if check_service_file(p)[0]]
        all_names.sort()
        if not all_names:
            raise CardError(f"card: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)

        list_str = format_name_list(all_names)
        raise CardError(f"card: there is no service '{name}': the services are {list_str}", 121)

    return file_path


def format_name_list(names):
    """Format a list of names as 'A', 'A and B' or 'A, B and C'."""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f" and {names[-1]}"


def check_program_exists(name, key, program):
    """Check if a program exists; raise CardError if not."""
    if "/" in program:
        if not os.path.isfile(program) or not os.access(program, os.X_OK):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)
    else:
        if not shutil.which(program):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)


def pending_words(reservation):
    """The words for a pending reservation's end: 'for ana for 15m once job 1 ends'."""
    return (f"for {reservation['who']} for {format_duration(reservation['duration'])} "
            f"once job {reservation['after_job']} ends")


def active_reservation(state, now):
    """The reservation still holding the card, or None."""
    reservation = state["reservation"]
    if not reservation:
        return None
    if reservation.get("until") is None:
        return reservation
    if reservation["until"] > now:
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


def split_setting(value, number, key):
    """A command from card.conf, split into words as a shell would; it is never run by one."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise CardError(f'card: card.conf line {number}: {key}: "{value}" cannot be split into '
                        f"words: {error}") from None


def unquote(value):
    """A value without the one pair of matching quotes around it, if it has them."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def format_duration(seconds):
    """A duration for people: 12s, 41m, 2h, 2h05m."""
    seconds = round(seconds)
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
            return {"next": 1, "jobs": [], "reservation": None, "ended": [], "reserve_queue": []}
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            state.setdefault("reserve_queue", [])
            return state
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
            expire_reservation(state, now)
            yield state
            check_stop(self, state, now)
            uses = state.pop("_uses", [])
            forgotten = state.pop("_forgotten", [])
            temporary = self.state_path.with_name("state.json.new")
            temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
            os.replace(temporary, self.state_path)
            if uses:
                with open(self.path / "usage.log", "a", encoding="utf-8") as log:
                    log.write("".join(json.dumps(use) + "\n" for use in uses))
            for number in forgotten:
                with contextlib.suppress(FileNotFoundError):
                    self.output_path(number).unlink()

    def output_path(self, number):
        """The file that keeps job number's output."""
        return self.path / "output" / f"{number}.log"

    def open_output(self, number):
        """job number's output file, made empty, readable by card's user only, for appending."""
        folder = self.path / "output"
        folder.mkdir(mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        handle = os.open(self.output_path(number), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_APPEND,
                         0o600)
        os.fchmod(handle, 0o600)
        return os.fdopen(handle, "ab", buffering=0)


def end_plan(state, now, how):
    """The planned server stop is over (lapsed, cancelled, failed): kept among the last ten, and cleared."""
    stops = state.setdefault("stops", [])
    stops.append({**state["stop_after"], "ended": now, "how": how})
    del stops[:-KEEP_ENDED]
    state["stop_after"] = None


def check_stop(folder, state, now):
    """At every change to card's state: run SHUTDOWN once, if a stop is planned, its job has ended and the card is
    empty (nothing running or waiting, no reservation, none waiting to reserve); let a plan past its time lapse."""
    plan = state.get("stop_after")
    if not plan or plan["shutdown_at"] is not None:
        return
    if now >= plan["until"]:
        end_plan(state, now, "lapsed")
        return
    if state["jobs"] or active_reservation(state, now) or state["reserve_queue"]:
        return
    if not folder.conf.get("SHUTDOWN"):
        why = "card.conf has no SHUTDOWN"
    else:
        try:
            code, lines = run_setting(folder.conf["SHUTDOWN"], "SHUTDOWN")
            why = None if code == 0 else f"SHUTDOWN exit {code}"
        except CardError:
            why = "SHUTDOWN could not start"
    if why:
        say(f"the planned server stop after job {plan['job']} failed: {why}")
        end_plan(state, now, f"failed: {why}")
        return
    plan["shutdown_at"] = now
    say(f"the server is being stopped, as planned after job {plan['job']}: {' '.join(lines) or 'SHUTDOWN ran'}")


def note_use(state, use):
    """Keep a line for the log of use; Folder.changing writes it, with the state, under the lock."""
    state.setdefault("_uses", []).append(use)


def end_reservation(state, now):
    """Log the reservation's use of the card, up to now."""
    held = state["reservation"]
    if state.get("reservation_since") is not None:
        note_use(state, {"kind": "reservation", "who": held["who"],
                         "from": state["reservation_since"], "to": now})
    state["reservation_since"] = None


def expire_reservation(state, now):
    """A reservation that has run out is logged to its end and cleared."""
    held = state["reservation"]
    if held and held.get("until") is not None and held["until"] <= now:
        end_reservation(state, held["until"])
        state["reservation"] = None


def begin_pending_reservation(state, job_id, now):
    """If a reservation is pending after this job, it begins now."""
    res = state.get("reservation")
    if res and res.get("until") is None and res.get("after_job") == job_id:
        state["reservation"] = {"who": res["who"], "until": now + res["duration"]}
        state["reservation_since"] = now


def record_end(state, job, now, how, code):
    """Take the job off the queue and keep a line about its end."""
    state["jobs"] = [other for other in state["jobs"] if other["id"] != job["id"]]
    state["ended"].append({"id": job["id"], "who": job["who"], "command": job["command"],
                           "exit": code, "how": how, "started": job.get("started"), "ended": now,
                           "name": job.get("name")})
    if job.get("started") is not None:
        note_use(state, {"kind": "job", "who": job["who"], "id": job["id"], "from": job["started"],
                         "to": now})
    begin_pending_reservation(state, job["id"], now)
    state.setdefault("_forgotten", []).extend(entry["id"] for entry in state["ended"][:-KEEP_ENDED])
    del state["ended"][:-KEEP_ENDED]


def clear_gone(state, now):
    """Take off the queue every job whose card process has gone, and record it as gone."""
    for job in list(state["jobs"]):
        if not is_alive(job["pid"]):
            record_end(state, job, now, "gone", None)
    state["reserve_queue"] = [entry for entry in state["reserve_queue"] if is_alive(entry["pid"])]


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
        return (f"{label(other)} is running, "
                f"since {clock_time(other['started'])}")
    reservation = active_reservation(state, now)
    if reservation and reservation["who"] != job["who"]:
        if reservation.get("until") is None:
            return f"the card is reserved {pending_words(reservation)}"
        return (f"the card is reserved for {reservation['who']} "
                f"until {clock_time(reservation['until'])}")
    ahead = sum(1 for other in state["jobs"]
                if other["state"] == "waiting" and turn_key(other, conf) < turn_key(job, conf))
    return f"{ahead} job goes first" if ahead == 1 else f"{ahead} jobs go first"


STOPPED = {"signal": None}
SIGNALS = (signal.SIGINT, signal.SIGTERM)
# Where the job's output is kept while card run runs it, and card's own outputs found gone (Settled 37).
KEPT = {"file": None, "lock": threading.Lock()}
GONE = set()
RUN_CODES = {"stopped at limit": 122, "could not start": 123, "card stopped": 124, "gone": 127,
             "stopped by card stop": 128}


def on_signal(number, _frame):
    """Only record that card was asked to stop; the loops act on it."""
    STOPPED["signal"] = number


def on_hangup(_number, _frame):
    """A hang-up (the connection that started card gone) changes nothing: the job goes on.

    A handler, not SIG_IGN, so that the job's own command starts with the default again.
    """


def stop_signal():
    """The name of the signal that stopped card, or None."""
    number = STOPPED["signal"]
    return signal.Signals(number).name if number else None


def keep(data):
    """Add bytes to the kept output of the job card run is running, if there is one."""
    with KEPT["lock"]:
        if KEPT["file"] is not None:
            KEPT["file"].write(data)


def gone(fd):
    """card's own output fd failed (its caller has gone): send it to /dev/null from now on."""
    GONE.add(fd)
    with contextlib.suppress(OSError):
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, fd)
        os.close(null)


def to_caller(fd, data):
    """Write bytes to card's own output while that works; never an error when it does not."""
    if fd in GONE:
        return
    try:
        while data:
            data = data[os.write(fd, data):]
    except OSError:
        gone(fd)


def say(message):
    line = f"card: {message}\n"
    keep(line.encode("utf-8"))
    if 2 in GONE:
        return
    try:
        sys.stderr.write(line)
        sys.stderr.flush()
    except OSError:
        gone(2)


def new_job(state, args, now):
    """A job for `card run`'s arguments, numbered next."""
    return {"id": state["next"], "who": args.who, "command": args.command, "limit": args.limit,
            "stoppable": args.stoppable, "added": now, "state": "waiting", "pid": os.getpid(),
            "started": None, "requeued": False, "name": args.name,
            "uses": dedupe(args.uses), "keeps": dedupe(args.keeps)}


def dedupe(names):
    """The names given, each once, in the order first given."""
    seen = []
    for name in names or []:
        if name not in seen:
            seen.append(name)
    return seen


def check_services(folder, uses, keeps):
    """Check that the named services are usable; raise CardError on the first problem."""
    if not uses and not keeps:
        return
    overlap = set(uses) & set(keeps)
    if overlap:
        name = next(n for n in uses if n in overlap)
        raise CardError(f"card: {name} is named by both --uses and --keeps: a job uses a service or keeps it, not both", 2)
    if not folder.conf.get("SERVICES"):
        raise CardError(f"card: --uses {uses[0]}: card.conf names no SERVICES folder" if uses else
                        f"card: --keeps {keeps[0]}: card.conf names no SERVICES folder", 121)
    usable, unusable, err = get_services_list(folder)
    if err:
        raise err
    usable_names = {service["name"] for service in usable}
    services_dir_str = folder.conf.get("SERVICES")
    services_dir = resolve_services_folder(services_dir_str, folder.path)
    for kind, names in (("uses", uses), ("keeps", keeps)):
        for name in names:
            if name in usable_names:
                continue
            bad = next((item for item in unusable if item["name"] == name), None)
            if bad:
                raise CardError(f"card: --{kind} {name}: service {name} cannot be used: {bad['why']}", 121)
            all_names = sorted(usable_names)
            if not all_names:
                raise CardError(f"card: --{kind} {name}: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)
            list_str = format_name_list(all_names)
            raise CardError(f"card: --{kind} {name}: there is no service '{name}': the services are {list_str}", 121)


def describe(job):
    """The job's command, as it could be typed."""
    return " ".join(shlex.quote(part) for part in job["command"])


def label(job):
    """How card speaks of a job: its number, its short name if it has one, and whose it is."""
    name = job.get("name")
    return f'job {job["id"]} "{name}" ({job["who"]})' if name else f"job {job['id']} ({job['who']})"


def check_name(name):
    """A job's short name as given (Settled 47); a CardError if it is not 1 to 40 characters on one line."""
    if not name.strip() or len(name) > NAME_LONGEST or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise CardError(f"card: --name: give the job a short name, 1 to {NAME_LONGEST} characters on one line, "
                        'such as "edit-video test"', 2)
    return name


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
            job = next((other for other in state["jobs"] if other["id"] == number), None)
            if job is None:
                say(f"job {number} was taken off the queue by card stop before it started.")
                raise CardError("", RUN_CODES["stopped by card stop"])
            reason = why_waiting(state, folder.conf, job, clock.now())
            if reason is None:
                job["state"], job["started"] = "running", clock.now()
                return job
            if stop_signal():
                record_end(state, job, clock.now(), "card stopped", None)
        if stop_signal():
            raise CardError(f"card: job {number} was taken off the queue before it started, "
                            f"as card itself was stopped ({stop_signal()}).", 124)
        if reason != said:
            say(f"job {number} waits: {reason}.")
            said = reason
        clock.sleep(POLL)


def exit_code(code):
    """A child's return code as a shell gives it: 128 and the signal for one killed by a signal."""
    return 128 - code if code < 0 else code


def signal_group(child, signal_number):
    """Send the signal to the child's process group, which card made; gone already is fine."""
    try:
        os.killpg(child.pid, signal_number)
    except (ProcessLookupError, PermissionError):
        pass


def stop(child, number, grace, clock):
    """Ask the job to stop (SIGTERM), kill it (SIGKILL) if it has not after grace; its exit code."""
    signal_group(child, signal.SIGTERM)
    asked = clock.now()
    while clock.now() - asked < grace:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return exit_code(code)
    signal_group(child, signal.SIGKILL)
    say(f"job {number} did not stop within {format_duration(grace)} of being asked, "
        "so it was killed.")
    return exit_code(child.wait())


def command_run(folder, args, clock):
    """card run: queue the job, wait its turn, run it, record its end."""
    check_services(folder, dedupe(args.uses), dedupe(args.keeps))
    if args.dry_run:
        state = looking(folder, clock.now())
        job = new_job(state, args, clock.now())
        state["jobs"].append(job)
        reason = why_waiting(state, folder.conf, job, clock.now())
        stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
        part = services_part(job)
        tail = f"; {part}" if part else ""
        print(f"card: would queue job {job['id']} for {job['who']}: {describe(job)} "
              f"(limit {format_duration(job['limit'])}, {stopping}{tail}); "
              + (f"it would wait: {reason}." if reason else "nothing ahead of it."))
        return 0
    job = queue(folder, args, clock)
    with folder.open_output(job["id"]) as kept:
        KEPT["file"] = kept
        try:
            return run_queued(folder, job, clock)
        finally:
            with KEPT["lock"]:
                KEPT["file"] = None


def run_queued(folder, job, clock):
    """card run, once its job is queued: wait its turn, run it, record its end; run's exit code."""
    number = job["id"]
    say(f"{label(job)} is queued.")
    if not job["stoppable"]:
        say(f"job {number} cannot be stopped: a reservation will wait for it to end, "
            f"at most {format_duration(job['limit'])}.")
    while True:
        job = wait_turn(folder, number, clock)
        say(f"job {number} starts: {describe(job)}")
        child = start(folder, job, clock)
        outcome, code = watch(folder, job, child, clock)
        end_leftovers(child, number, folder.conf["GRACE"], clock)
        finish_copying(child)
        if outcome != "reserved":
            break
        reservation = put_back(folder, number, clock)
        say(f"job {number} is stopped for {reservation['who']}'s reservation until "
            f"{clock_time(reservation['until'])}; it will start again after it.")
    with folder.changing(clock.now()) as state:
        record_end(state, job, clock.now(), outcome, code)
    if outcome == "stopped at limit":
        say(f"job {number} was stopped at its limit of {format_duration(job['limit'])}.")
    elif outcome == "card stopped":
        say(f"job {number} was stopped and taken off the queue, as card itself was stopped "
            f"({stop_signal()}).")
    elif outcome == "stopped by card stop":
        say(f"job {number} was stopped by card stop.")
    else:
        say(f"job {number} ended with exit {code} after "
            f"{format_duration(clock.now() - job['started'])}.")
        return code
    return RUN_CODES[outcome]


def start(folder, job, clock):
    """The job's command, started in a process group of its own, its output copied to card's own
    and kept; exit 123 if it cannot start."""
    try:
        child = subprocess.Popen(job["command"], start_new_session=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
    except OSError as error:
        with folder.changing(clock.now()) as state:
            record_end(state, job, clock.now(), "could not start", None)
        reason = "no such program" if isinstance(error, FileNotFoundError) else error.strerror
        say(f"job {job['id']} could not start '{job['command'][0]}': {reason}. Check the "
            "command's name and path.")
        raise CardError("", 123) from None
    child.copiers = [threading.Thread(target=copy_output, args=(pipe, fd), daemon=True)
                     for pipe, fd in ((child.stdout, 1), (child.stderr, 2))]
    for copier in child.copiers:
        copier.start()
    return child


def copy_output(pipe, fd):
    """Copy one of the job's outputs, as it comes, to the kept output and to card's own fd."""
    with pipe:
        for data in iter(lambda: os.read(pipe.fileno(), 65536), b""):
            keep(data)
            to_caller(fd, data)


def finish_copying(child, seconds=10):
    """Let the copying catch up once the job has ended; a process the job left behind holding its
    output open is not waited for longer than seconds."""
    for copier in child.copiers:
        copier.join(seconds)


def group_alive(pid):
    """Whether any process is in the group led by pid, ignoring zombies."""
    try:
        done = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "pgid=", "-o", "stat="],
                              capture_output=True, text=True, check=False)
    except OSError:
        return False
    if done.returncode != 0:
        return False
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and int(parts[1]) == pid and not parts[2].startswith("Z"):
            return True
    return False


def end_leftovers(child, number, grace, clock):
    """End any processes left in the job's group; say so if there were any."""
    if not group_alive(child.pid):
        return
    signal_group(child, signal.SIGTERM)
    asked = clock.now()
    while clock.now() - asked < grace:
        if not group_alive(child.pid):
            break
        clock.sleep(POLL)
    else:
        if group_alive(child.pid):
            signal_group(child, signal.SIGKILL)
    say(f"job {number} left processes running in its process group; card ended them.")


def watch(folder, job, child, clock):
    """Wait for the job to end, stopping it at its limit, for card stop or for a reservation;
    (outcome, code)."""
    grace = folder.conf["GRACE"]
    while True:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return "ended", exit_code(code)
        if stop_signal():
            return "card stopped", stop(child, job["id"], grace, clock)
        if clock.now() - job["started"] >= job["limit"]:
            return "stopped at limit", stop(child, job["id"], grace, clock)
        state = folder.load()
        if any(other["id"] == job["id"] and other.get("stop") for other in state["jobs"]):
            return "stopped by card stop", stop(child, job["id"], grace, clock)
        reservation = active_reservation(state, clock.now())
        if job["stoppable"] and reservation and reservation["who"] != job["who"] and reservation.get("until") is not None:
            return "reserved", stop(child, job["id"], grace, clock)


def put_back(folder, number, clock):
    """Put a job stopped for a reservation back at the head of the queue; the reservation."""
    with folder.changing(clock.now()) as state:
        job = next(other for other in state["jobs"] if other["id"] == number)
        job["state"], job["started"], job["requeued"] = "waiting", None, True
        return active_reservation(state, clock.now())


def what_blocks(state, conf, who, entry, now):
    """Why who may not take the card now, in words; None if it may.

    entry is who's own place in the queue of reservations, if it has one.
    """
    held = active_reservation(state, now)
    if held and held["who"] != who:
        if held.get("until") is None:
            return f"it is reserved {pending_words(held)}"
        return f"it is reserved for {held['who']} until {clock_time(held['until'])}"
    queue = state["reserve_queue"]
    ahead = queue[:queue.index(entry)] if entry in queue else (
        [other for other in queue if other["who"] == conf["OWNER"]] if who == conf["OWNER"]
        else queue)
    if ahead:
        return ("1 reservation waits ahead" if len(ahead) == 1
                else f"{len(ahead)} reservations wait ahead")
    return None


def join_queue(state, conf, args, now):
    """Put a reservation in the queue: the owner's ahead of the others', first come first."""
    entry = {"who": args.who, "duration": args.duration, "pid": os.getpid(), "added": now}
    queue = state["reserve_queue"]
    place = len(queue)
    if args.who == conf["OWNER"]:
        place = sum(1 for other in queue if other["who"] == conf["OWNER"])
    queue.insert(place, entry)
    return entry


def pending_effect(job):
    """What a pending reservation does to the job running, in words."""
    return (f"it is left to run, and ends by "
            f"{clock_time(job['started'] + job['limit'])} at the latest.")


def take_reservation(state, args, now):
    """Set the reservation in state; returns (running_jobs, pending)."""
    running = [job for job in state["jobs"] if job["state"] == "running"]
    pending = False
    if args.after_current and running and running[0]["who"] != args.who:
        state["reservation"] = {"who": args.who, "until": None, "after_job": running[0]["id"],
                                "duration": args.duration}
        pending = True
    else:
        state["reservation"] = {"who": args.who, "until": now + args.duration}
    return running, pending


def command_reserve(folder, args, clock):
    """card reserve: hold the card for a name (with --wait, once its turn comes), and say what
    happens to the job running."""
    if args.dry_run:
        return dry_reserve(folder, args, clock)
    entry, said = None, None
    while True:
        now = clock.now()
        with folder.changing(now) as state:
            blocked = what_blocks(state, folder.conf, args.who, entry, now)
            if blocked is None:
                if entry in state["reserve_queue"]:
                    state["reserve_queue"].remove(entry)
                if not (state["reservation"] and state["reservation"]["who"] == args.who):
                    state["reservation_since"] = now
                running, pending = take_reservation(state, args, now)
                break
            if not args.wait:
                raise refusal(blocked, args.who)
            if entry is None:
                entry = join_queue(state, folder.conf, args, now)
            if stop_signal():
                state["reserve_queue"].remove(entry)
        if stop_signal():
            raise CardError(f"card: {args.who} is out of the queue for the card, as card itself "
                            f"was stopped ({stop_signal()}).", 124)
        if blocked != said:
            say(f"{args.who} waits for the card: {blocked}.")
            said = blocked
        clock.sleep(POLL)
    if pending:
        job = running[0]
        print(f"card: reserved for {args.who} for {format_duration(args.duration)} once job {job['id']} "
              f"({job['who']}) ends; {pending_effect(job)}")
    else:
        print(f"card: reserved for {args.who} until {clock_time(now + args.duration)}. "
              f"{effect_on(running, args.who)}")
    return 0


def refusal(blocked, who):
    """The refusal of a reservation that may not be had now and is not to wait."""
    reason = blocked.replace("it is reserved", "the card is reserved", 1)
    return CardError(f"card: {reason}: it cannot be reserved for {who} as well. Queue with "
                     "--wait, or ask for it to be released.", 121)


def dry_reserve(folder, args, clock):
    """card reserve --dry-run: say what would be done; change nothing."""
    now = clock.now()
    state = looking(folder, now)
    blocked = what_blocks(state, folder.conf, args.who, None, now)
    if blocked and args.wait:
        print(f"card: would wait for the card for {args.who}: {blocked}.")
        return 0
    if blocked:
        raise refusal(blocked, args.who)
    running = [job for job in state["jobs"] if job["state"] == "running"]
    if args.after_current and running and running[0]["who"] != args.who:
        job = running[0]
        print(f"card: would reserve for {args.who} for {format_duration(args.duration)} once job {job['id']} "
              f"({job['who']}) ends; it is left to run.")
    else:
        print(f"card: would reserve for {args.who} until {clock_time(now + args.duration)}. "
              f"{effect_on(running, args.who)}")
    return 0


def effect_on(running, who):
    """What a reservation for who does to the job running, in words."""
    if not running:
        return "Nothing is running."
    job = running[0]
    if job["stoppable"] and job["who"] != who:
        return (f"Job {job['id']} ({job['who']}) will be stopped and put back at the head of "
                "the queue.")
    return (f"Job {job['id']} ({job['who']}) cannot be stopped: the reservation waits for it to "
            f"end, by {clock_time(job['started'] + job['limit'])} at the latest.")


def command_release(folder, args, clock):
    """card release: end the reservation now; with --free, then empty the card."""
    if args.free and not folder.conf.get("FREE"):
        raise CardError("card: card.conf has no FREE: add a line FREE=THE COMMAND THAT EMPTIES "
                        "THE CARD")
    if args.dry_run:
        held = active_reservation(folder.load(), clock.now())
        print(f"card: would end the reservation for {held['who']}." if held
              else "card: the card is not reserved.")
        if args.free:
            print(f"card: would empty the card: {' '.join(shlex.quote(part) for part in folder.conf['FREE'])}")
        return 0
    with folder.changing(clock.now()) as state:
        held = active_reservation(state, clock.now())
        if held and args.who and held["who"] != args.who:
            raise CardError(f"card: the card is reserved for {held['who']}, not {args.who}: "
                            "nothing released.", 121)
        if held:
            end_reservation(state, clock.now())
        state["reservation"] = None
    print(f"card: the reservation for {held['who']} is ended." if held
          else "card: the card is not reserved.")
    if args.free:
        code, lines = run_setting(folder.conf["FREE"], "FREE")
        for line in lines:
            print(f"card: free: {line}")
        if code:
            raise CardError(f"card: the FREE command failed (exit {code}).", 126)
        print("card: the card is emptied (FREE ran).")
    return 0


def run_setting(command, key):
    """Run a command from card.conf, without a shell; (exit code, its lines of output)."""
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              check=False)
    except OSError as error:
        raise CardError(f"card: the {key} command could not start ({error.strerror}): check it "
                        "in card.conf.", 126) from None
    return done.returncode, [line for line in done.stdout.splitlines() if line.strip()]


def memory_now(conf):
    """The card's memory in use, as the MEMORY command says it; None without one."""
    if not conf.get("MEMORY"):
        return None
    try:
        code, lines = run_setting(conf["MEMORY"], "MEMORY")
    except CardError:
        return "cannot be read (it could not start)."
    if code:
        return f"cannot be read (exit {code})."
    return lines[0].strip() if lines else "cannot be read (it said nothing)."


def looking(folder, now):
    """The state as it is now, gone jobs counted as gone, for reading only: nothing is written."""
    state = folder.load()
    clear_gone(state, now)
    return state


def ending_line(entry):
    """One line about a job's end; a job that ended before it started has no start time."""
    head = label(entry)
    when = clock_time(entry["ended"])
    if entry["how"] == "gone":
        middle = f"gone at {when}, its card process ended"
    elif entry["how"] == "could not start":
        middle = f"could not start at {when}"
    elif entry.get("started") is None and entry["how"] == "card stopped":
        middle = f"taken off at {when} before it started, as card itself was stopped"
    elif entry.get("started") is None and entry["how"] == "stopped by card stop":
        middle = f"taken off at {when} by card stop, before it started"
    elif entry.get("started") is None:
        how = {"stopped at limit": "stopped at its limit"}.get(entry["how"], entry["how"])
        middle = f"{how} at {when}, with no start time recorded"
    else:
        took = format_duration(entry["ended"] - entry["started"])
        middle = {"stopped at limit": f"stopped at its limit at {when} after {took}",
                  "card stopped": f"stopped with card at {when} after {took}",
                  "stopped by card stop": f"stopped by card stop at {when} after {took}"}.get(
                      entry["how"], f"ended at {when} with exit {entry['exit']} after {took}")
    return f"{head} {middle}: {describe(entry)}"


def job_line(job):
    """The facts about a job waiting or running, after its number and who."""
    stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
    part = services_part(job)
    tail = f"; {part}" if part else ""
    return f"limit {format_duration(job['limit'])}, {stopping}{tail}: {describe(job)}"


def services_part(job):
    """The '; uses ... ; keeps ...' part of a job line, or '' if neither."""
    parts = []
    uses = job.get("uses", [])
    keeps = job.get("keeps", [])
    if uses:
        parts.append(f"uses {format_name_list(uses)}")
    if keeps:
        parts.append(f"keeps {format_name_list(keeps)}")
    return "; ".join(parts)


def command_status(folder, args, clock):
    """card status: what is reserved, what runs, what waits, what has ended. Reads only."""
    now = clock.now()
    state = looking(folder, now)
    held = active_reservation(state, now)
    running = [job for job in state["jobs"] if job["state"] == "running"]
    waiting = sorted((job for job in state["jobs"] if job["state"] == "waiting"),
                     key=lambda job: turn_key(job, folder.conf))
    if args.json:
        print(json.dumps({"reservation": held, "running": running[0] if running else None,
                          "waiting": waiting, "ended": state["ended"][-10:],
                          "reservations_waiting": [{"who": entry["who"], "duration": entry["duration"]}
                                                   for entry in state["reserve_queue"]],
                          "memory": memory_now(folder.conf), "stop_after": state.get("stop_after")}))
        return 0
    memory = memory_now(folder.conf)
    if memory is not None:
        print(f"Memory in use: {memory}")
    if held:
        if held.get("until") is None:
            print(f"Reserved: {pending_words(held)}.")
        else:
            print(f"Reserved: for {held['who']} until {clock_time(held['until'])}.")
    else:
        print("Reserved: no.")
    if state["reserve_queue"]:
        turns = ", ".join(f"{entry['who']} ({format_duration(entry['duration'])})"
                          for entry in state["reserve_queue"])
        print(f"Reservations waiting, in turn order: {turns}.")
    if state.get("stop_after"):
        print(plan_line(state["stop_after"]))
    if running:
        job = running[0]
        print(f"Running: {label(job)} since {clock_time(job['started'])}, "
              f"{job_line(job)}")
    else:
        print("Running: nothing.")
    print("Waiting, in turn order:" if waiting else "Waiting: nothing.")
    for job in waiting:
        print(f"  {label(job)}, {job_line(job)}")
    print("Ended lately:" if state["ended"] else "Ended lately: nothing.")
    for entry in state["ended"][-10:]:
        print(f"  {ending_line(entry)}")
    return 0


def no_such_job(number):
    return CardError(f"card: there is no job {number}: card status lists the jobs waiting, "
                     "running and ended lately.", 125)


def run_code(entry):
    """The exit code card run gave, or would have given, for a job that ended so."""
    return entry["exit"] if entry["how"] == "ended" else RUN_CODES[entry["how"]]


def end_of(state, number):
    """The record of job number's end, or None if it has not ended (or is forgotten)."""
    return next((entry for entry in state["ended"] if entry["id"] == number), None)


def command_wait(folder, args, clock):
    """card wait: return when the job has ended, saying how, with the code card run gave it;
    with --output, its kept output first."""
    while True:
        state = looking(folder, clock.now())
        entry = end_of(state, args.job)
        if entry:
            break
        if not any(job["id"] == args.job for job in state["jobs"]):
            raise no_such_job(args.job)
        clock.sleep(POLL)
    if not args.output:
        print(ending_line(entry))
        return run_code(entry)
    path = folder.output_path(args.job)
    if path.exists():
        sys.stdout.flush()
        sys.stdout.buffer.write(path.read_bytes())
        sys.stdout.buffer.flush()
    else:
        say(f"job {args.job} kept no output.")
    print(ending_line(entry), file=sys.stderr)
    return run_code(entry)


def command_stop(folder, args, clock):
    """card stop: take a waiting job off the queue, or have its card run stop a running one."""
    with folder.changing(clock.now()) as state:
        job = next((other for other in state["jobs"] if other["id"] == args.job), None)
        if job is None and end_of(state, args.job):
            raise CardError(f"card: job {args.job} has already ended: nothing to stop. "
                            f"{ending_line(end_of(state, args.job))}", 125)
        if job is None:
            raise no_such_job(args.job)
        if args.who and job["who"] != args.who:
            raise CardError(f"card: job {args.job} is {job['who']}'s, not {args.who}'s: it was not "
                            "stopped.", 121)
        if job["state"] == "waiting":
            record_end(state, job, clock.now(), "stopped by card stop", None)
        else:
            job["stop"] = True
    if job["state"] == "running":
        say(f"{label(job)} is being stopped.")
    while True:
        entry = end_of(looking(folder, clock.now()), args.job)
        if entry:
            print(ending_line(entry))
            return 0
        clock.sleep(POLL)


def planned_job(state, number):
    """The job a server stop may be planned after: waiting or running; else a refusal."""
    plan = state.get("stop_after")
    if plan:
        raise CardError(f"card: a server stop is already planned, after job {plan['job']} ({plan['who']}): cancel it "
                        "first with card cancel-stop", 121)
    job = next((other for other in state["jobs"] if other["id"] == number), None)
    if job is None and end_of(state, number):
        raise CardError(f"card: job {number} has already ended: name a job that waits or runs", 121)
    if job is None:
        raise no_such_job(number)
    return job


def command_stop_after(folder, args, clock):
    """card stop-after: plan that the server stops itself once this job has ended and the card is empty."""
    if not folder.conf.get("SHUTDOWN"):
        raise CardError("card: card.conf has no SHUTDOWN: add a line SHUTDOWN=THE COMMAND THAT STOPS THE SERVER "
                        "(such as shutdown -h +10)", 121)
    now = clock.now()
    until = now + args.within
    if args.dry_run:
        job = planned_job(looking(folder, now), args.job)
        print(f"card: would stop the server after {label(job)} ends and the card is empty, until "
              f"{clock_time(until)}, with: {' '.join(shlex.quote(part) for part in folder.conf['SHUTDOWN'])}")
        return 0
    with folder.changing(now) as state:
        job = planned_job(state, args.job)
        state["stop_after"] = {"job": args.job, "who": args.who, "given": now, "until": until, "shutdown_at": None}
    print(f"card: the server will stop after {label(job)} ends and the card is empty, until {clock_time(until)}.")
    return 0


def command_cancel_stop(folder, args, clock):
    """card cancel-stop: end the planned server stop; if SHUTDOWN has already run, call it off."""
    with folder.changing(clock.now()) as state:
        plan = state.get("stop_after")
        if plan and args.who and plan["who"] != args.who:
            raise CardError(f"card: the planned server stop is {plan['who']}'s, not {args.who}'s: it was not "
                            "cancelled.", 121)
        if plan:
            end_plan(state, clock.now(), "cancelled")
    if not plan:
        print("card: no server stop is planned.")
        return 0
    if plan["shutdown_at"] is None:
        print(f"card: the planned server stop after job {plan['job']} is cancelled.")
        return 0
    if not folder.conf.get("SHUTDOWN_CANCEL"):
        raise CardError("card: the server's shutdown has already been asked for, and card.conf has no "
                        "SHUTDOWN_CANCEL: call it off on the server by hand (shutdown -c)", 126)
    code, _lines = run_setting(folder.conf["SHUTDOWN_CANCEL"], "SHUTDOWN_CANCEL")
    if code:
        raise CardError(f"card: SHUTDOWN_CANCEL failed (exit {code}): the server may still stop", 126)
    print(f"card: the planned server stop after job {plan['job']} is cancelled; the server's shutdown was called "
          "off (SHUTDOWN_CANCEL ran).")
    return 0


def plan_line(plan):
    """status's line about a planned server stop."""
    if plan["shutdown_at"] is None:
        return (f"Server stop: after job {plan['job']} ends and the card is empty, until "
                f"{clock_time(plan['until'])} ({plan['who']}).")
    return f"Server stop: asked of the server at {clock_time(plan['shutdown_at'])}, after job {plan['job']} ({plan['who']})."


EXIT_CODES = """exit codes:
  0    done (for run: the command's own exit code; for wait: the code run gave the job)
  2    bad arguments
  120  the folder or its card.conf is missing or wrong
  121  refused: --no-wait and the job cannot start now, or reserved for another name; stop: the
       job is another name's; stop-after, cancel-stop: no SHUTDOWN, a stop already planned, a job not
       waiting or running, or another name's plan
  122  the job was stopped at its limit
  123  the command could not be started
  124  card itself was stopped (Ctrl-C, SIGTERM); its job was stopped and taken off. A hang-up
       does not stop it: the job goes on, and its output is kept for card wait --output
  125  no such job (wait, stop)
  126  the FREE command in card.conf failed or could not start (release --free), or
       SHUTDOWN_CANCEL (cancel-stop)
  127  the job's card process had gone (wait)
  128  the job was stopped with card stop
  129  a service file is wrong, unsafe, or names a program that is not there (services)"""


def command_usage(folder, args, clock):
    """card usage: the card's finished use, summed by name, from the log of use. Reads only."""
    since = None
    if args.since is not None:
        try:
            since = calendar.timegm(time.strptime(args.since, "%Y-%m-%d"))
        except ValueError:
            raise CardError(f"card: --since '{args.since}' is not a date: give it as YYYY-MM-DD, "
                            "such as 2026-12-07", 2) from None
    path = folder.path / "usage.log"
    uses = ([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if path.exists() else [])
    by = {}
    for use in uses:
        start = use["from"] if since is None else max(use["from"], since)
        if use["to"] <= start:
            continue
        sums = by.setdefault(use["who"], {"jobs": 0, "job_count": 0, "reserved": 0,
                                          "reservation_count": 0})
        time_key, count_key = (("jobs", "job_count") if use["kind"] == "job"
                               else ("reserved", "reservation_count"))
        sums[time_key] += use["to"] - start
        sums[count_key] += 1
    if args.json:
        print(json.dumps({"since": args.since, "by": by}))
        return 0
    if not by:
        print("No use of the card recorded yet.")
        return 0
    print(f"Use of the card{f' since {args.since}' if args.since else ''}, finished jobs and "
          "reservations:")
    for who in sorted(by):
        sums = by[who]
        print(f"  {who}: jobs {format_duration(sums['jobs'])} ({sums['job_count']}), reserved "
              f"{format_duration(sums['reserved'])} ({sums['reservation_count']})")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="card",
        description="Share one graphics card on a server: one job at a time, the owner's first, "
                    "then short jobs, then long ones, with reservations. The folder (--dir or "
                    "CARD_DIR) holds card.conf (OWNER=NAME; SHORT and GRACE optional) and card's "
                    "state.",
        epilog=EXIT_CODES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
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
    run.add_argument("--name", help="(needed) a very short name for the job, 1 to 40 characters, shown with its "
                                    'number wherever card speaks of it: "edit-video test"')
    run.add_argument("--uses", action="append", metavar="NAME",
                     help="a service this job uses (again for more)")
    run.add_argument("--keeps", action="append", metavar="NAME",
                     help="a service to leave loaded, though this job does not use it (again for more)")
    run.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    run.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND [ARG ...]")
    status = verbs.add_parser("status", help="what runs, what waits, what is reserved")
    status.add_argument("--json", action="store_true", help="the same facts as JSON, for programs")
    reserve = verbs.add_parser("reserve", help="hold the card for a name for a while")
    reserve.add_argument("duration", help="for how long: 90s, 45m, 2h")
    reserve.add_argument("--who", help="for whom (default: OWNER in card.conf)")
    reserve.add_argument("--wait", action="store_true",
                         help="if another holds the card, queue for the next turn instead of refusing")
    reserve.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    reserve.add_argument("--after-current", action="store_true",
                         help="do not stop the job running now: the reservation begins when it ends")
    release = verbs.add_parser("release", help="end the reservation now")
    release.add_argument("--who", help="end it only if this name holds it")
    release.add_argument("--free", action="store_true",
                         help="then empty the card, with the FREE command in card.conf")
    release.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    wait = verbs.add_parser("wait", help="return when a job has ended, saying how, with the code "
                                         "run gave it")
    wait.add_argument("job", type=int, help="the job's number")
    wait.add_argument("--output", action="store_true",
                      help="print the job's kept output on stdout, and the line on stderr")
    stop_verb = verbs.add_parser("stop", help="take a job off the queue, or stop it if it runs")
    stop_verb.add_argument("job", type=int, help="the job's number")
    stop_verb.add_argument("--who", help="stop it only if it is this name's")
    stop_after = verbs.add_parser("stop-after", help="plan that the server stops itself after this job, once "
                                                     "the card is empty (SHUTDOWN in card.conf)")
    stop_after.add_argument("job", type=int, help="the job's number")
    stop_after.add_argument("--who", required=True, help="who asks for the stop")
    stop_after.add_argument("--within", default="12h", help="the plan lapses after this long: 90m, 12h; at most 24h")
    stop_after.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    cancel_stop = verbs.add_parser("cancel-stop", help="end the planned server stop, calling it off if asked")
    cancel_stop.add_argument("--who", help="cancel it only if it is this name's")
    usage = verbs.add_parser("usage", help="who has used the card, and for how long")
    usage.add_argument("--since", metavar="YYYY-MM-DD", help="count only use after this day began")
    usage.add_argument("--json", action="store_true", help="the same as JSON, for programs")

    services = verbs.add_parser("services", help="list services or check one")
    services.add_argument("--json", action="store_true", help="the same facts as JSON, for programs")
    services.add_argument("--check", metavar="NAME", help="check if a service is correct and its programs exist")

    return parser


VERBS = {"run": command_run, "status": command_status, "reserve": command_reserve,
         "release": command_release, "wait": command_wait, "usage": command_usage,
         "stop": command_stop, "stop-after": command_stop_after, "cancel-stop": command_cancel_stop,
         "services": command_services}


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
                            "card run --who NAME --name TEXT --limit DURATION -- COMMAND", 2)
        args.limit = parse_duration(args.limit)
        if args.name is None:
            raise CardError(f"card: give the job a short name with --name, 1 to {NAME_LONGEST} characters on one "
                            'line, such as "edit-video test": card run --who NAME --name TEXT --limit DURATION -- '
                            "COMMAND", 2)
        check_name(args.name)
    if args.verb == "stop-after":
        args.within = parse_duration(args.within)
        if args.within > 86400:
            raise CardError("card: --within: at most 24h", 2)
    if args.verb == "reserve":
        args.duration = parse_duration(args.duration)
    return args


def main(argv, clock=None):
    """Run card with these arguments; returns the exit code."""
    clock = clock or Clock()
    STOPPED["signal"] = None
    GONE.clear()
    before = {number: signal.signal(number, on_signal) for number in SIGNALS}
    before[signal.SIGHUP] = signal.signal(signal.SIGHUP, on_hangup)
    try:
        args = parse(argv)
        where = args.dir or os.environ.get("CARD_DIR")
        if not where:
            raise CardError("card: no folder: give --dir DIR or set CARD_DIR to the folder that "
                            "holds card.conf")
        folder = Folder(where)
        if args.verb == "reserve" and not args.who:
            args.who = folder.conf["OWNER"]
        return VERBS[args.verb](folder, args, clock)
    except CardError as error:
        if error.message and 2 not in GONE:
            print(error.message, file=sys.stderr)
        return error.code
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
