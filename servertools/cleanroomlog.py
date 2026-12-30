"""Whether the command log took down all that ran while a private drive was open, asked before the log is moved off it. On a full disk auditd drops what it cannot write, runs on, counts nothing as lost, and goes on once there is room
(4.1.2 on Ubuntu 26.04, tried on 30 December 2026). So a line of our own is sent and looked for, and the journal is asked what auditd said meanwhile. PLAN.md, 375."""
import os
import re
import secrets
import subprocess
import time
from time import sleep

from servertools import cleanroomsteps
from servertools.cleanroomchecks import OPENED, at
from servertools.serverplace import last_line
from servertools.serverreadonly import Failed

PROOF = "server-tools-proof-"
LOOKS = 30                       # one every tenth of a second: a line is there at once where the log goes on
WITHIN = 30                      # seconds that auditctl and journalctl are given
TAIL = 256 * 1024
NO_ROOM = "no space left on logging partition"          # auditd's own words, said once each time


def is_whole(say):
    """Whether the command log holds all up to now; what is wrong with it is said. It only tells, so no fault of it keeps a drive open."""
    try:
        stopped = _why_stopped()
        gap = "" if stopped else _gap()
    except Exception as error:  # noqa: BLE001
        say(f"note: whether the command log is whole is not known ({cleanroomsteps.in_plain_words(error)})")
        return False
    if stopped:
        say(f"NOT OK: the command log stopped before the end: {stopped}")
    elif gap:
        say(f"NOT OK: the command log has a gap: {gap}")
    return not (stopped or gap)


def _ask(*argv):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, check=False, timeout=WITHIN)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Failed(f"{argv[0]}: {getattr(error, 'strerror', None) or f'no answer in {WITHIN} seconds'}") from None
    if done.returncode != 0:
        raise Failed(f"{argv[0]}: {last_line(done.stderr)}")
    return done.stdout


def _log_file():
    found = re.findall(r"^\s*log_file\s*=\s*(\S+)", cleanroomsteps.read_audit_conf(), re.MULTILINE)
    if not found:
        raise Failed(f"{cleanroomsteps.AUDIT_CONF} names no log_file")
    return found[-1]


def _tail(path):
    """The end of the log; nothing of one that is not there."""
    try:
        with open(at(path), "rb") as log:
            log.seek(max(0, os.fstat(log.fileno()).st_size - TAIL))
            return log.read().decode("utf-8", "replace")
    except FileNotFoundError:
        return ""
    except OSError as error:
        raise Failed(f"{path} cannot be read: {error.strerror}") from None


def _why_stopped():
    """Why a line that is sent now is not in the log, in words with the time of its last one; "" where it is."""
    path, word = _log_file(), f"{PROOF}{secrets.token_hex(8)}"
    _ask("auditctl", "-m", word)
    for look in range(LOOKS):
        if look:
            sleep(0.1)
        text = _tail(path)
        if word in text:
            return ""
    times = re.findall(r"\bmsg=audit\((\d+)\.", text)
    last = f"its last line is of {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(int(times[-1])))}, so what was run after that is not in it" if times else "it holds no line, so nothing that was run is in it"
    return last + (": its disk is full" if _is_full(path) else "")


def _is_full(path):
    try:
        held = os.statvfs(at(os.path.dirname(path)))
    except OSError:
        return False
    return held.f_bavail * held.f_frsize < 2**20          # not f_bfree: ext4 keeps blocks back that nobody gets


def _gap():
    """What auditd said of a time without room since the drive was opened, in words, or ""."""
    try:
        since = ["--since", f"@{int(at(OPENED).stat().st_mtime)}"]
    except OSError:
        since = []
    said = _ask("journalctl", "-b", "-t", "auditd", *since, "-o", "cat", "--no-pager")
    return "its disk was full for a time (journalctl -t auditd says when), and what was run then is not in it" if NO_ROOM in said.lower() else ""
