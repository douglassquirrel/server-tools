"""server-copy over a connection that may be lost: a copy cut off is made again once the server answers. PLAN.md, "Request 17: surviving a dropped
connection", part 3."""
import sys
import time

from servertools import reconnect, servercardlink
from servertools.copybase import Refused

PROG = "server-copy"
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
    raise NotImplementedError


def answering(settings, server, link):
    """Wait until the server answers again, as link says when to try; False when link gives up."""
    raise NotImplementedError(servercardlink)


def again(copy, settings, server):
    """Call copy() until it is done, at most TRIES times, each after a lost connection (Refused, code LOST) is back; its answer, or the last Refused."""
    raise NotImplementedError(reconnect, Refused)
