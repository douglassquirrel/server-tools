"""server-hours: the hours a server was up, what its card did in them, and what each cost. One read-only question over ssh; it starts, stops and
writes nothing. PLAN.md, "server-hours"."""
import argparse
import calendar
import json
import re
import subprocess
import sys
import time

from servertools import awsserver, hoursread, hourssum, hourswords, servers

PROG = "server-hours"
TIME_LIMIT = 60
OWN_CODES = {120: 145, 121: 146, 122: 147}
EXIT_CODES = """exit codes:
  0    the report was given, or nothing is on record in that time
  2    bad arguments
  145  the settings file is missing or wrong, names several servers and --server names none, has no card folder, or a
       wrong hourly_cost
  146  the server is not in the settings file, or not in known_hosts
  147  the server's key cannot be read
  148  not answering: its record is on it, so it must be up
  149  it answered, but its record cannot be read"""


class Refused(Exception):
    """A failure of server-hours' own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    """The parser of server-hours' arguments."""
    raise NotImplementedError(argparse)


def read_day(flag, text):
    """The start of the day a flag names, in seconds, UTC; None when the flag was not given."""
    raise NotImplementedError(calendar, re, time)


def read_period(args):
    """--since and --until as (since, until) in seconds, each None when not given; until is the end of its day."""
    raise NotImplementedError


def get_server(args):
    """The settings, the server's name and the server, checked as every tool checks them (L1); no connection yet."""
    raise NotImplementedError(servers)


def card_folder(settings, name, server):
    """card's folder on the server, from --dir in the server's card line."""
    raise NotImplementedError


def hourly_rate(settings, name, server):
    """What an hour up costs, as (rate, currency); (None, None) when the settings do not say."""
    raise NotImplementedError(awsserver)


def ask(settings, name, server, folder):
    """The server's answer to the one question, as text."""
    raise NotImplementedError(subprocess)


def written(seconds):
    """A time as 2027-01-13T22:00:00Z; None for None."""
    raise NotImplementedError


def as_json(name, report, currency):
    """The report as one JSON object, a text."""
    raise NotImplementedError(json)


def run(args):
    """Ask, add up and print; the exit code. Every refusal is raised as Refused."""
    raise NotImplementedError(hoursread, hourssum, hourswords)


def main(argv):
    """Run server-hours with these arguments; returns the exit code."""
    raise NotImplementedError(sys)
