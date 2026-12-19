"""server-setup network status and network open: one report that shows a machine's network is closed, and the record of its set-up window.
PLAN.md, "server-setup network"."""
import calendar
import re
import time

from servertools import servernetwork, serverreport
from servertools.serverplace import last_line
from servertools.serverreport import Check

MORE = ""
READ = servernetwork.READ + MORE
OPEN = ""


def read_status(text):
    """READ's answer as facts, servernetwork's and these; None if it is cut short."""
    raise NotImplementedError(calendar, re, time)


def status_checks(facts, now):
    """One check a line: the closed network's, then what this machine did since its start."""
    raise NotImplementedError(Check)


def network_status(place, now):
    """Say whether this machine's network is closed; the exit code."""
    raise NotImplementedError(serverreport)


def network_open(place, days, now):
    """Write the set-up window's start and limit on the machine; the exit code."""
    raise NotImplementedError(last_line)
