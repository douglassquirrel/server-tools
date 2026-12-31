"""Whether the command log took down all that ran while a private drive was open, asked before the log is moved off it. On a full disk auditd drops what it cannot write, runs on, counts nothing as lost, and goes on once there is room
(4.1.2 on Ubuntu 26.04, tried on 30 December 2026). So a program of our own is run and looked for in the log, and it is asked whether auditd ran through, and what it said meanwhile. PLAN.md, 375."""
import contextlib
import os
import re
import secrets
import subprocess
import time
from time import sleep

from servertools import cleanroomsteps, serverlog
from servertools.cleanroomchecks import at
from servertools.drivemarks import LOG_SINCE, LOG_WORD
from servertools.serverplace import last_line
from servertools.serverreadonly import Failed

PROOF = "server-tools-proof-"
LOOKS = 30                       # one every tenth of a second: a line is there at once where the log goes on
WITHIN = 30                      # seconds that auditctl and journalctl are given
TAIL = 256 * 1024
NO_ROOM = "no space left on logging partition"          # auditd's own words, said once each time
STARTED = "init complete"          # auditd's own words at each start, and it is started anew as the log is moved: without them the journal was cleared, or gave them up for want of room
NO_LOGIN = str(2**32 - 1)        # the kernel's number for "unset": our rule passes over such a caller's programs


def is_whole(say):
    """Whether the command log holds all up to now; what is wrong with it is said, and kept for a closing that has to be made again, which finds the log off the drive. It only tells, so no fault of it keeps a drive open."""
    try:
        path = _log_file()
        if os.path.dirname(path) == cleanroomsteps.MEMORY_LOG:
            return was_whole(say)
        wrong = _why_not_going_on(path) or _gap()
        word = f"NOT OK: the command log {wrong}" if wrong else ""
    except Exception as error:  # noqa: BLE001
        word = f"note: whether the command log is whole is not known ({cleanroomsteps.in_plain_words(error)})"
    with contextlib.suppress(Failed):
        cleanroomsteps.write(LOG_WORD, word)
    if word:
        say(word)
    return not word


def was_whole(say):
    """What is_whole found when the log was on the drive, said again, or that nobody looked, as stands there from the opening on. "" there is well, and so is no word at all: then no log was ever moved onto a drive."""
    try:
        word = at(LOG_WORD).read_text(encoding="utf-8")
    except OSError:
        word = ""
    if word:
        say(word)
    return not word


def say_if_not_looked(say):
    """For an end that does not look, or cannot any more: say so, unless somebody has looked before."""
    with contextlib.suppress(OSError):
        if at(LOG_WORD).read_text(encoding="utf-8") == cleanroomsteps.NOT_LOOKED_AT:
            say(cleanroomsteps.NOT_LOOKED_AT)


def _ask(*argv):
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        out, err = child.communicate(timeout=WITHIN)
    except OSError as error:
        raise Failed(f"{argv[0]}: {error.strerror}") from None
    except subprocess.TimeoutExpired:
        child.kill()          # its end is not waited for: it may wait for a disk that hangs, and the private drive is still unlocked
        raise Failed(f"{argv[0]}: no answer in {WITHIN} seconds") from None
    if child.returncode != 0:
        raise Failed(f"{argv[0]}: {last_line(err)}")
    return out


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


def _why_not_going_on(path):
    """What is wrong with the log at this moment, in words; "" where a program that is run now is in it. `auditctl -m WORD` leaves two lines: its own, which only shows that auditd writes, and before it the one of the program, which our rule has the kernel make."""
    word = f"{PROOF}{secrets.token_hex(8)}"
    _ask("auditctl", "-m", word)
    for look in range(LOOKS):
        if look:
            sleep(0.1)
        text = _tail(path)
        if word in text and re.search(rf"^type=USER\b.*\b{word}\b", text, re.MULTILINE):
            return _why_blind(text, word)
    times = re.findall(r"\bmsg=audit\((\d+)\.", text)
    last = f"its last line is of {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(int(times[-1])))}, so what was run after that is not in it" if times else "it holds no line, so nothing that was run is in it"
    return f"stopped before the end: {last}{': its disk is full' if _is_full(path) else ''}"


def _why_blind(text, word):
    """Why auditd writes and programs are not written down all the same, in words, or ""."""
    if re.search(rf'^type=EXECVE\b.*"{word}"', text, re.MULTILINE):
        return ""
    why = serverlog.why_no_rule()
    if not why:
        caller = re.search(rf"^type=USER\b.*\bauid=(\d+)\b.*\b{word}\b", text, re.MULTILINE)
        if caller and caller[1] == NO_LOGIN:
            return ""
        why = "the program that we ran to see it is not in it, though our rule is loaded"
    return f"takes no program down, though auditd runs: {why}"


def _is_full(path):
    try:
        held = os.statvfs(at(os.path.dirname(path)))
    except OSError:
        return False
    return held.f_bavail * held.f_frsize < 2**20          # not f_bfree: ext4 keeps blocks back that nobody gets


def _gap():
    """What was not taken down since the log was moved onto the drive, in words, or ""."""
    try:
        since, started, before = at(LOG_SINCE).read_text(encoding="utf-8").split()
        since, before = int(since), int(before)
    except (OSError, ValueError):
        raise Failed(f"when the log was moved onto the drive is not noted in {LOG_SINCE}, or not how many lines the kernel had dropped by then") from None
    if cleanroomsteps.audit_started() != started:
        return "has a gap: auditd was started anew while the drive was open, and what was run while it was away is not in it"
    said = _ask("journalctl", "-b", "-t", "auditd", "--since", f"@{since}", "-o", "cat", "--no-pager")
    if NO_ROOM in said.lower():
        return "has a gap: its disk was full for a time (journalctl -t auditd says when), and what was run then is not in it"
    if STARTED not in said.lower():
        raise Failed("the journal does not hold what auditd said since the log was moved onto the drive")
    lost = serverlog.lines_lost()
    if lost is None:
        raise Failed("auditctl -s does not say how many lines the kernel dropped")
    return f"has a gap: the kernel dropped {lost - before} of its lines, as more came at once than auditd took down" if lost > before else ""
