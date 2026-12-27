"""server-card's `run` and `wait` over a connection that may be lost: the job goes on at the server, so its end is waited for over a new connection.
PLAN.md, "Request 17: surviving a dropped connection", part 2."""
import re
import subprocess
import sys
import time

from servertools import reconnect, servers

PROG = "server-card"
QUEUED = re.compile(rb"card: job ([0-9]+) .*is queued\.")
OWN_255 = "server-card: 255 is the exit code card gave, not a lost connection."
MAYBE_ANYHOW = "the job may be queued all the same: look at server-card status before you run it again."
MAYBE_QUEUED = f" If the connection was made and then lost, {MAYBE_ANYHOW}"


class Clock:
    """The real clock."""

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)


def say(text):
    """One line on standard error, at once."""
    print(text, file=sys.stderr, flush=True)


def ssh_line(settings, server, words):
    """ssh's arguments for card's `words` on the server: a dead link is noticed in a minute, and an exit code 255 of card's own is told
    apart from ssh's by the line OWN_255 on standard error."""
    text = (servers.remote(words) + '; c=$?; if [ "$c" = 255 ]; then '
            + servers.remote(["echo", OWN_255]) + ' >&2; fi; exit "$c"')
    argv = servers.ssh_argv(settings, server, text)
    sooner = {"ServerAliveInterval=30": "ServerAliveInterval=15", "ServerAliveCountMax=6": "ServerAliveCountMax=4"}
    return [sooner.get(word, word) for word in argv]


def pass_on(stream, out, heard=None):
    """Copy the bytes of stream to out as they come; (the number of the job card said it queued, or None; whether OWN_255 was there). heard: told that number as soon as it is read."""
    number = None
    marked = False
    buffer = b""
    while True:
        piece = stream.read1(65536)
        if not piece:
            break
        out.write(piece)
        out.flush()
        buffer += piece
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            if number is None:
                m = QUEUED.match(line)
                if m:
                    number = int(m.group(1))
                    if heard:
                        heard(number)
            if line == OWN_255.encode():
                marked = True
    return (number, marked)


def ask(argv, heard=None):
    """Run ssh once, its standard output passed through: (its exit code, or None when the connection was lost; the job's number, or None; whether a signal ended ssh here, which loses the connection too, and is said)."""
    sys.stderr.flush()
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE)
    number, marked = pass_on(proc.stderr, sys.stderr.buffer, heard)
    code = proc.wait()
    if code < 0:
        say(f"{PROG}: ssh was ended here, by signal {-code}: that is no end of the job.")
        return (None, number, True)
    if code == 255 and not marked:
        return (None, number, False)
    return (code, number, False)


def answers(settings, server, quiet=False):
    """Whether the server answers over ssh now; it is asked to do nothing."""
    argv = servers.ssh_argv(settings, dict(server, first=None), "true")          # it only answers: what is asked of it next asks for a private drive
    stderr = subprocess.DEVNULL if quiet else None
    res = subprocess.run(argv, stdin=subprocess.DEVNULL, check=False, stderr=stderr)
    return res.returncode != 255 and res.returncode >= 0          # below 0: a signal ended ssh here


def collect(settings, server, words, link):
    """After a lost connection: run card's `words` (a `wait`) over new ones until it has an answer; its exit code, or None on giving up."""
    while link.lost():
        if not answers(settings, server, quiet=True):
            continue
        link.back()
        code, _, _ = ask(ssh_line(settings, server, words))
        if code is not None:
            return code
    return None


def _wait_line(number):
    return f"server-card wait {number} --output"


def _collected(settings, name, server, words, number, clock, wait_line):
    """The exit code of the job that goes on at the server, once it has ended; None if the connection does not come back."""
    say(f"{PROG}: job {number} goes on at {name}: when it has ended, its whole output follows, from its beginning.")
    idx = words.index("run")
    wait_words = words[:idx] + ["wait", str(number), "--output"]
    code = collect(settings, server, wait_words, reconnect.Link(PROG, name, clock, say))
    if code is None:
        say(f"{PROG}: job {number} goes on at {name} all the same: "
            f"{wait_line(number)} gives its exit code and output.")
    return code


def follow(settings, name, server, words, unreachable, clock=None, heard=None, wait_line=_wait_line):
    """`card run`, given whole in `words`; the job's exit code, whatever became of the connection meanwhile, or None if that is not known, which is said. heard: told the job's number as soon as card says it; wait_line: the line to type
    for a job of this number's end."""
    code, number, ended_here = ask(ssh_line(settings, server, words), heard)
    if code is not None:
        return code
    if number is None:
        say(f"{PROG}: {MAYBE_ANYHOW}" if ended_here else unreachable + MAYBE_QUEUED)
        return None
    return _collected(settings, name, server, words, number, clock or Clock, wait_line)


def run(settings, name, server, words, unreachable, clock=None):
    """`card run`, given whole in `words`; the job's exit code, whatever became of the connection meanwhile, or 143."""
    numbers = []
    try:
        code = follow(settings, name, server, words, unreachable, clock, numbers.append)
    except KeyboardInterrupt:
        if not numbers:
            say(f"{PROG}: stopped before card had said the job's number: {MAYBE_ANYHOW}")
            return 130
        number = numbers[0]
        say(f"{PROG}: stopped waiting. Job {number} goes on at {name}: "
            f"{_wait_line(number)} gives its exit code and output, "
            f"server-card stop {number} stops it.")
        return 130
    return 143 if code is None else code


def wait(settings, name, server, words, unreachable, clock=None):
    """`card wait`, given whole in `words`; its exit code, or 143."""
    clock = clock or Clock
    if not answers(settings, server):
        say(unreachable)
        return 143
    code, _, _ = ask(ssh_line(settings, server, words))
    if code is not None:
        return code
    link = reconnect.Link(PROG, name, clock, say)
    code = collect(settings, server, words, link)
    if code is None:
        return 143
    return code
