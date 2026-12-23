"""server-run's log: a day's file, an entry for each run, its lines cleaned and their secrets masked, and runs left unfinished marked."""
import base64
import codecs
import contextlib
import os
import re
from datetime import timedelta

from servertools.serverrunbase import EXIT_LOG, explain, refuse, utf8_bytes

LOG_FOLDER_MODE = 0o700
LOG_FILE_MODE = 0o600

DAYS_TO_MARK = (0, 1)
ENTRY_ID_LENGTH = 3
HEADER_PATTERN = re.compile(r"\A\[\S+ ([0-9a-fA-F]{6}) pid (\d+)\] ")
END_PATTERN = re.compile(r"\A\[([0-9a-fA-F]{6}) (?:exit |unfinished: )")
CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

OSC_PATTERN = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
CSI_PATTERN = re.compile(r"\x1b\[[0-9:;<=>? -]*[A-Za-z@-~]")

# How secrets are masked, in this order, in the log and in a dry run. A value is either a run of
# characters that are not spaces, or a string in single or double quotes, which is masked whole.
MASKS = (
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}"), "hf_***"),
    (re.compile(r"(?i)(--(?:password|passwd|token))(=|\s+)"
                r"(?:'[^']*'|\"[^\"]*\"|[^\s]*)"), r"\1\2***"),
    (re.compile(r"(?i)([A-Za-z0-9_-]*(?:password|passwd|token|secret)=)"
                r"(?:'[^']*'|\"[^\"]*\"|[^\s]*)"), r"\1***"),
    (re.compile(r"(?i)(://[^/\s:@]*:)[^@\s]*@"), r"\1***@"),
)


def clean_line(line):
    """One line as a terminal would show it: carriage returns settled, escapes and controls gone."""
    line = line.rstrip("\r")
    if "\r" in line:
        line = line[line.rindex("\r") + 1:]
    line = OSC_PATTERN.sub("", line)
    line = CSI_PATTERN.sub("", line)
    return CONTROL_PATTERN.sub("", line)


def clean_lines(text):
    """Every line of this text, cleaned; a last empty line is not a line of its own."""
    lines = [clean_line(line) for line in text.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def mask(text):
    """This text with each secret in MASKS replaced; only the log and a dry run are masked."""
    for pattern, replacement in MASKS:
        text = pattern.sub(replacement, text)
    return text


def logged_lines(text):
    """The lines to log for this text: cleaned as a terminal shows them, then masked."""
    return [mask(line) for line in clean_lines(text)]


def utc_day(day):
    """One UTC day as the name of its log file."""
    return day.strftime("%Y-%m-%d")


def log_path(project, day):
    """The log file of one UTC day."""
    return os.path.join(project["log"], f"{utc_day(day)}.log")


def make_log_folder(folder):
    """Make the log folder when it is not there, keeping other users out of it."""
    if os.path.isdir(folder):
        return
    try:
        os.makedirs(folder, LOG_FOLDER_MODE, exist_ok=True)
        os.chmod(folder, LOG_FOLDER_MODE)
    except OSError as error:
        refuse(EXIT_LOG, f"the log folder {folder} cannot be made ({explain(error)}); make it "
                         "writable, or name another log folder with log in the settings file")


def log_write_failure(path, reason):
    """The message for a log that cannot be written: the reason, and what to do about it."""
    return (f"the log {path} cannot be written ({reason}); make the log folder writable, "
            "or name another log folder with log in the settings file")


def open_log(path):
    """Today's log, open for appending only, with the modes that keep other users out."""
    make_log_folder(os.path.dirname(path))
    existed = os.path.exists(path)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, LOG_FILE_MODE)
    except OSError as error:
        refuse(EXIT_LOG, log_write_failure(path, explain(error)))
    if not existed:
        os.chmod(path, LOG_FILE_MODE)
    return descriptor


def write_lines(descriptor, lines):
    """Whole lines only, in one write, so that two runs at once never cut into each other's."""
    data = utf8_bytes("\n".join(lines) + "\n")
    while data:
        data = data[os.write(descriptor, data):]


def new_entry_id():
    """Six hex digits, new for each entry."""
    return base64.b16encode(os.urandom(ENTRY_ID_LENGTH)).decode("ascii").lower()


def process_is_running(pid):
    """Whether this process number still belongs to a live process."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stale_entries(lines):
    """The entries in these log lines that recorded no end and whose process number is gone."""
    started, ended = {}, set()
    for line in lines:
        header, end = HEADER_PATTERN.match(line), END_PATTERN.match(line)
        if header:
            started[header.group(1)] = int(header.group(2))
        elif end:
            ended.add(end.group(1))
    return sorted(entry for entry, pid in started.items()
                  if entry not in ended and not process_is_running(pid))


def mark_stale(path):
    """Mark, in this log file, each entry whose run was killed outright and recorded no end."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            stale = stale_entries(handle.read().split("\n"))
    except OSError:
        return
    if not stale:
        return
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND)
    except OSError:
        return
    with contextlib.suppress(OSError):
        write_lines(descriptor, [f"[{entry} unfinished: no end was recorded]" for entry in stale])
    os.close(descriptor)


def mark_unfinished_runs(project, today):
    """Mark the unfinished entries of today and yesterday: the days a killed run can start on."""
    for offset in DAYS_TO_MARK:
        path = log_path(project, today - timedelta(days=offset))
        if os.path.isfile(path):
            mark_stale(path)


class LineReader:
    """One output stream's bytes, kept until whole lines of them are there, decoded as they come."""

    def __init__(self):
        self.pending = b""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def feed(self, data):
        """The lines these bytes finished; what has no newline yet is kept for the next call."""
        self.pending += data
        cut = self.pending.rfind(b"\n")
        if cut < 0:
            return []
        whole, self.pending = self.pending[:cut + 1], self.pending[cut + 1:]
        return logged_lines(self.decoder.decode(whole))

    def last(self):
        """The last line, when the stream ended without a newline; nothing when it ended at one."""
        rest, self.pending = self.decoder.decode(self.pending, True), b""
        return logged_lines(rest)


class Log:
    """The log file of a run, open for appending whole lines only, and the reason it failed.

    A log that stops taking lines is not a failure of the run: the reason is kept here, said once
    at the end, and the log is left alone. Only refuse_if_failed can still turn it into a refusal,
    which is what a run that has not started ssh yet does (see Run.run).
    """

    def __init__(self, path, descriptor):
        self.path = path
        self.descriptor = descriptor
        self.failed = None

    def write(self, lines):
        """Append these whole lines, or keep the reason once when the log stops taking them."""
        if not lines or self.failed is not None:
            return
        try:
            write_lines(self.descriptor, lines)
        except OSError as error:
            self.failed = explain(error)

    def refuse_if_failed(self):
        """Refuse with the reason the log failed, while 124 still means ssh was never started."""
        if self.failed is not None:
            reason, self.failed = self.failed, None
            refuse(EXIT_LOG, log_write_failure(self.path, reason))

    def close(self):
        """Let go of the log file."""
        with contextlib.suppress(OSError):
            os.close(self.descriptor)
