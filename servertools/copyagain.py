"""server-copy over a connection that may be lost: a copy cut off is made again once the server answers. PLAN.md, "Request 17: surviving a dropped
connection", part 3."""
import sys
import time

from servertools import reconnect, servercardlink
from servertools.cardbase import format_duration
from servertools.copybase import Refused

PROG = "server-copy"
START_LIMIT = 120       # seconds of trying when the server does not answer at the start
TRIES = 5       # copies begun in all
LOST = 153      # server-copy's exit code for a server that cannot be reached, or a connection lost


class Clock:
    """The real clock."""

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)


def say(text):
    """One line on standard error, at once."""
    print(text, file=sys.stderr, flush=True)


def sooner(argv):
    """ssh's arguments with a dead link noticed after a minute in place of three."""
    out = []
    for word in argv:
        if word == "ServerAliveInterval=30":
            out.append("ServerAliveInterval=15")
        elif word == "ServerAliveCountMax=6":
            out.append("ServerAliveCountMax=4")
        else:
            out.append(word)
    return out


def answering(settings, server, link):
    """Wait until the server answers again, as link says when to try; False when link gives up."""
    while link.lost():
        if servercardlink.answers(settings, server, quiet=True):
            link.back()
            return True
    return False


def again(copy, settings, server):
    """Call copy() until it is done, at most TRIES times, each after a lost connection (Refused, code LOST) is back; its answer, or the last Refused. Where the server has `once`, the first try is the only one."""
    name = server["name"]
    clock = Clock
    link = reconnect.Link(PROG, name, clock, say)
    for i in range(1, TRIES + 1):
        try:
            return copy()
        except Refused as e:
            if e.code != LOST or i == TRIES or server.get("once"):
                raise
            if not answering(settings, server, link):
                raise
            say(f"{PROG}: copying again (copy {i + 1} of {TRIES}).")


def answers_by(end, settings, server):
    """Try quietly whether the server answers, after 5, 10, 20 and then every 30 seconds, until the clock says end; whether it did."""
    clock = Clock
    pauses = reconnect.PAUSES
    i = 0
    while True:
        pause = pauses[i] if i < len(pauses) else pauses[-1]
        now = clock.now()
        if now >= end:
            return False
        wait = min(pause, end - now)
        clock.sleep(wait)
        if servercardlink.answers(settings, server, quiet=True):
            return True
        if i < len(pauses):
            i += 1


def at_start(ask, settings, server):
    """Call ask(); while it is Refused with code LOST, try again for START_LIMIT seconds in all; its answer, or the last Refused. Where the server has `once`, the first is the only one."""
    clock = Clock
    begun = clock.now()
    while True:
        try:
            return ask()
        except Refused as e:
            if e.code != LOST or server.get("once"):
                raise
            name = server["name"]
            say(f"{PROG}: {name} does not answer: trying again for up to {format_duration(START_LIMIT)}.")
            end = begun + START_LIMIT
            if not answers_by(end, settings, server):
                raise
            elapsed = clock.now() - begun
            say(f"{PROG}: {name} answers, after {format_duration(elapsed)}.")
