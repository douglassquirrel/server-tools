"""card's groundwork: its error, clock, durations, card.conf, its output and signals, and a command from card.conf."""
import contextlib
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time

UNITS = {"s": 1, "m": 60, "h": 3600}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smh])")
WINDOW = re.compile(r"(\d\d):(\d\d)-(\d\d):(\d\d)")
POLL = 1.0
KEEP_ENDED = 50
NAME_LONGEST = 40


class Clock:
    """The real clock; tests hand main a fake one."""

    def now(self):
        return time.time()

    def steady(self):
        """Seconds that only go on, whoever sets the machine's clock: for what has gone by, never for a time of day."""
        return time.monotonic()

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
    """The settings in card.conf's text: OWNER, SHORT and GRACE in seconds, LONG_WINDOW as (start, end) minutes."""
    conf = {"SHORT": 1800, "GRACE": 60}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, equals, raw = line.partition("=")
        key, value = key.strip(), unquote(raw.strip())
        if not equals:
            raise CardError(f"card: card.conf line {number}: not KEY=value: '{line}'")
        if key not in ("OWNER", "SHORT", "GRACE", "FREE", "MEMORY", "SHUTDOWN", "SHUTDOWN_CANCEL", "SERVICES",
                       "LONG_WINDOW", "SCOPE", "WORK_DISK", "HOLDERS"):
            raise CardError(
                f"card: card.conf line {number}: unknown setting '{key}': the settings are OWNER, SHORT, GRACE, "
                "FREE, MEMORY, SHUTDOWN, SHUTDOWN_CANCEL, SERVICES, LONG_WINDOW, SCOPE, WORK_DISK and HOLDERS"
            )
        if key in ("OWNER", "SERVICES"):
            conf[key] = value
        elif key == "LONG_WINDOW":
            conf[key] = parse_window(value, number)
        elif key == "SCOPE":
            conf[key] = parse_scope(value, number)
        elif key == "WORK_DISK":
            conf[key] = parse_work_disk(value, number)
        elif key in ("FREE", "MEMORY", "SHUTDOWN", "SHUTDOWN_CANCEL", "HOLDERS"):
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


def parse_work_disk(value, number):
    """WORK_DISK's value: a full path starting with a slash; otherwise a CardError."""
    if not value.startswith("/"):
        raise CardError(f"card: card.conf line {number}: WORK_DISK: '{value}' is not a full path: give the folder as "
                        "/data/work, starting with a slash")
    return value


def parse_window(value, number):
    """LONG_WINDOW's HH:MM-HH:MM (UTC; it may cross midnight) as minutes of the day, (start, end)."""
    match = WINDOW.fullmatch(value)
    if match:
        start_hour, start_minute, end_hour, end_minute = (int(part) for part in match.groups())
        start, end = start_hour * 60 + start_minute, end_hour * 60 + end_minute
        if max(start_hour, end_hour) < 24 and max(start_minute, end_minute) < 60 and start != end:
            return start, end
    raise CardError(f"card: card.conf line {number}: LONG_WINDOW: '{value}' is not a window: give its start and "
                    "end in UTC as HH:MM-HH:MM, such as 00:00-06:30 (it may cross midnight)")


def format_name_list(names):
    """Format a list of names as 'A', 'A and B' or 'A, B and C'."""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f" and {names[-1]}"


def parse_scope(value, number):
    """SCOPE's value: yes gives True, no gives False, user gives 'user'; anything else is refused naming its line."""
    if value == "yes":
        return True
    if value == "no":
        return False
    if value == "user":
        return "user"
    raise CardError(f"card: card.conf line {number}: SCOPE: '{value}' is not yes, no or user")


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


def clock_time(moment):
    """A moment as people read it here: 07:59Z."""
    return time.strftime("%H:%MZ", time.gmtime(moment))


def day_time(moment):
    """A moment with its day, for words that may be read days later: 07:59Z on 25 December."""
    at = time.gmtime(moment)
    return f"{clock_time(moment)} on {at.tm_mday} {time.strftime('%B', at)}"


STOPPED = {"signal": None, "times": 0}          # the last signal that asked card to stop, and how often one did: a second Ctrl-C has the number of the first
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGQUIT)          # Ctrl-\ is what a person tries after a Ctrl-C that seems to do nothing: by itself it would end card and leave the job running, with no limit and beside the next
# Where the job's output is kept while card run runs it, and card's own outputs found gone (Settled 37).
KEPT = {"file": None, "lock": threading.Lock()}
GONE = set()
RUN_CODES = {"stopped at limit": 122, "could not start": 123, "card stopped": 124, "gone": 127,
             "stopped by card stop": 128, "stopped, idle": 135}


def on_signal(number, _frame):
    """Only record that card was asked to stop; the loops act on it."""
    STOPPED.update(signal=number, times=STOPPED["times"] + 1)


def on_hangup(_number, _frame):
    """A hang-up (the connection that started card gone) changes nothing: the job goes on.

    A handler, not SIG_IGN, so that the job's own command starts with the default again. Ctrl-Z neither: while card is paused nobody keeps the job's limit, and all that wait behind it wait on.
    """


def stop_signal():
    """The name of the signal that stopped card, or None."""
    number = STOPPED["signal"]
    return signal.Signals(number).name if number else None


def keep(data):
    """Add bytes to the kept output of the job card run is running, if there is one. Where that fails, as on a full disk, nothing is kept from then on, and that is said once: the job and its messages go on."""
    with KEPT["lock"]:
        if KEPT["file"] is None:
            return
        try:
            while data:
                data = data[KEPT["file"].write(data):]
            return
        except OSError as error:
            KEPT["file"], why = None, error.strerror
    _to_the_screen(f"card: what the job says is kept no further, as the queue's disk cannot be written ({why}): it goes on, and here all of it is shown\n")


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
    _to_the_screen(line)


def _to_the_screen(line):
    if 2 in GONE:
        return
    try:
        sys.stderr.write(line)
        sys.stderr.flush()
    except OSError:
        gone(2)


def run_setting(command, key):
    """Run a command from card.conf, without a shell; (exit code, its lines of output). It has a session of its own: an account's command could write into the terminal of a person who calls card, root's say, and read what they type.
    It hears no Ctrl-C there, so card ends it when it is stopped itself meanwhile."""
    before = STOPPED["times"]
    try:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    except OSError as error:
        raise CardError(f"card: the {key} command could not start ({error.strerror}): check it "
                        "in card.conf.", 126) from None
    while True:
        try:
            said, _ = child.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            if STOPPED["times"] != before:
                _end_session(child)
    return child.returncode, [line for line in said.splitlines() if line.strip()]


def _end_session(child):
    """End a command of card.conf with all that it started in its session, as far as we may."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(child.pid, signal.SIGKILL)
