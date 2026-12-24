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
MAYBE_QUEUED = (" If the connection was made and then lost, the job may be queued all the same: look at server-card status "
                "before you run it again.")


class Clock:
    """The real clock."""

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)


def say(text):
    """One line on standard error, at once."""
    raise NotImplementedError(sys)


def ssh_line(settings, server, words):
    """ssh's arguments for card's `words` on the server: a dead link is noticed in a minute, and an exit code 255 of card's own is told
    apart from ssh's by the line OWN_255 on standard error."""
    raise NotImplementedError(servers)


def pass_on(stream, out):
    """Copy the bytes of stream to out as they come; (the number of the job card said it queued, or None; whether OWN_255 was there)."""
    raise NotImplementedError


def ask(argv):
    """Run ssh once, its standard output passed through: (its exit code, or None when the connection was lost; the job's number, or None)."""
    raise NotImplementedError(subprocess)


def answers(settings, server):
    """Whether the server answers over ssh now; it is asked to do nothing."""
    raise NotImplementedError


def collect(settings, server, words, link):
    """After a lost connection: run card's `words` (a `wait`) over new ones until it has an answer; its exit code, or None on giving up."""
    raise NotImplementedError(reconnect)


def run(settings, name, server, words, unreachable, clock=Clock):
    """`card run`, given whole in `words`; the job's exit code, whatever became of the connection meanwhile, or 143."""
    raise NotImplementedError


def wait(settings, name, server, words, unreachable, clock=Clock):
    """`card wait`, given whole in `words`; its exit code, or 143."""
    raise NotImplementedError
