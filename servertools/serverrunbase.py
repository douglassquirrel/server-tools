"""server-run's groundwork: its exit codes, its refusals and stops, the clock, and what it writes itself."""
import contextlib
import os
import re
import time
from datetime import datetime, timezone
from typing import NoReturn

EXIT_COMMAND_LINE = 120
EXIT_SETTINGS = 121
EXIT_SERVER = 122
EXIT_KEY_OR_SCRIPT = 123
EXIT_LOG = 124
EXIT_NO_SSH = 125
EXIT_TIMEOUT = 126
EXIT_BY_SIGNAL = 128
EXIT_SSH_BROKEN = 255

SCRIPT_COMMAND = "bash -s"
SSH_NAME = "ssh"

SURROGATE_PATTERN = re.compile(r"[\ud800-\udfff]")


class Refusal(Exception):
    """A failure the user must be told about: it carries the exit code and the message for it."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class StopFlag:
    """The number of a stopping signal that has come: the handler writes it, the run acts on it."""

    def __init__(self):
        self._signum = 0

    def record(self, signum):
        """Mark that this signal has come; the run itself deals with it at a safe point."""
        self._signum = signum

    def taken(self):
        """The number of the stop that has come, or 0 when none has."""
        return self._signum


class Stopped(Exception):
    """A stopping signal arrived while a run was going on; it carries the signal number."""

    def __init__(self, signum):
        super().__init__(f"stopped by signal {signum}")
        self.signum = signum


class TimeoutReached(Exception):
    """The run reached its time limit."""

    def __init__(self, duration_text):
        super().__init__(f"time limit {duration_text}")
        self.duration_text = duration_text


def refuse(code, message) -> NoReturn:
    """Raise the one failure for this cause; reporting it and exiting happen at the top."""
    raise Refusal(code, message)


def explain(error):
    """The plain reason a call into the operating system or the codec failed."""
    return getattr(error, "strerror", None) or str(error)


def utf8_bytes(text):
    """These characters as UTF-8 bytes. A command line byte that was not UTF-8 is kept by the
    interpreter as a lone surrogate; here it becomes U+FFFD, as the task asks for text that cannot
    be decoded. The log must be valid UTF-8, so nothing else may reach the file."""
    return SURROGATE_PATTERN.sub("\ufffd", text).encode("utf-8", "replace")


def seconds_taken(started, clock):
    """The seconds since the run began, to one decimal place."""
    return f"{clock.monotonic() - started:.1f}"


class Clock:
    """The real clock: utc() for the time now, monotonic() for measuring."""

    def utc(self):
        return datetime.now(timezone.utc)

    def monotonic(self):
        return time.monotonic()


def write_our_own(descriptor, data):
    """Put these bytes on our own standard output or error, ignoring a reader who has closed it."""
    with contextlib.suppress(OSError):
        while data:
            data = data[os.write(descriptor, data):]


def report_failure(failure):
    """The one place a failure is written: one plain message on standard error, and its code."""
    write_our_own(2, utf8_bytes(f"server-run: {failure.message}\n"))
    return failure.code
