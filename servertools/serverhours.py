"""server-hours: the hours a server was up, what its card did in them, and what each cost. One read-only question over ssh; it starts, stops and
writes nothing. PLAN.md, "server-hours"."""
import argparse
import calendar
import json
import re
import subprocess
import sys
import time

from servertools import (
    awsserver,
    drivemarks,
    hoursread,
    hourssum,
    hourswords,
    servers,
)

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
  149  it answered, but its record cannot be read
  223  a private drive is open on the server, or was since its last start: nothing is shown or done beside one"""


class Refused(Exception):
    """A failure of server-hours' own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    """The parser of server-hours' arguments."""
    parser = argparse.ArgumentParser(
        prog=PROG, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="The hours a server was up, what its card did in them (jobs running, their services loading, idle), "
                    "and what each cost, by day, by project and by service. Reads only.",
        epilog=EXIT_CODES)
    parser.add_argument("--settings",
                        help="the settings file (default: SERVER_TOOLS_SETTINGS, else servers.conf here)")
    parser.add_argument("--server", metavar="NAME", help="the server (default: the only one in the settings file)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--since", metavar="YYYY-MM-DD",
                        help="count from the start of this day, UTC (default: the server's first start on record)")
    parser.add_argument("--until", metavar="YYYY-MM-DD",
                        help="count to the end of this day, UTC (default: now)")
    return parser


def read_day(flag, text):
    """The start of the day a flag names, in seconds, UTC; None when the flag was not given."""
    if text is None:
        return None
    refused = Refused(f"{PROG}: {flag} '{text}' is not a date: give it as YYYY-MM-DD, such as 2026-12-07", 2)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise refused
    try:
        struct = time.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise refused from None
    return calendar.timegm(struct)


def read_period(args):
    """--since and --until as (since, until) in seconds, each None when not given; until is the end of its day."""
    since = read_day("--since", args.since)
    until = read_day("--until", args.until)
    if until is not None:
        until += 86400
    if since is not None and until is not None and until < since + 86400:
        raise Refused(f"{PROG}: --until {args.until} is before --since {args.since}", 2)
    return since, until


def get_server(args):
    """The settings, the server's name and the server, checked as every tool checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, PROG)
        name = servers.pick_server(settings, args.server, PROG, Refused, 145)
        server = servers.check_server(settings, name, PROG)
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    return settings, name, server


def card_folder(settings, name, server):
    """card's folder on the server, from --dir in the server's card line."""
    folder = servers.card_folder(server["card"])
    if not folder:
        raise Refused(f"{PROG}: {settings['path']}: [server {name}]'s card line names no folder: give card's folder "
                      "there, as "
                      "card = /data/work/server-tools/current/card --dir /data/card-queue", 145)
    return folder


def hourly_rate(settings, name, server):
    """What an hour up costs, as (rate, currency); (None, None) when the settings do not say."""
    cost_str = server.get("hourly_cost")
    if cost_str is None:
        return None, None
    match = awsserver.COST.fullmatch(cost_str)
    if not match:
        raise Refused(f"{PROG}: {settings['path']}: [server {name}] hourly_cost '{cost_str}' is not a cost: write a "
                      "number and a "
                      "currency, such as 1.80 USD", 145)
    rate, currency = match.groups()
    return float(rate), currency


def ask(settings, name, server, folder):
    """The server's answer to the one question, as text."""
    argv = servers.ssh_argv(settings, drivemarks.asking(server), hoursread.question(folder))
    refused = Refused(f"{PROG}: {name} is not answering over ssh: it may be stopped, and its record is on it: ask "
                      "again when it is up", 148)
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=TIME_LIMIT, check=False)
    except subprocess.TimeoutExpired:
        raise refused from None
    if done.returncode == 255:
        raise refused from None
    if done.returncode == servers.NOT_FIRST:
        raise Refused(f"{PROG}: nothing is read from {name} now, as said above", servers.NOT_FIRST)
    return done.stdout.decode("utf-8", errors="replace")


def written(seconds):
    """A time as 2027-01-13T22:00:00Z; None for None."""
    if seconds is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def as_json(name, report, currency):
    """The report as one JSON object, a text."""
    obj = {
        "server": name,
        "from": written(report["from"]),
        "to": written(report["to"]),
        "record_begins": written(report["record_begins"]),
        "asked_from": written(report["asked_from"]),
        "rate": report["rate"],
        "currency": currency,
    }
    for key, value in report.items():
        if key in ("server", "from", "to", "record_begins", "asked_from", "rate", "currency"):
            continue
        if key == "stopped":
            obj[key] = [[written(t1), written(t2)] for t1, t2 in value]
        else:
            obj[key] = value
    return json.dumps(obj)


def run(args):
    """Ask, add up and print; the exit code. Every refusal is raised as Refused."""
    since, until = read_period(args)
    settings, name, server = get_server(args)
    folder = card_folder(settings, name, server)
    rate, currency = hourly_rate(settings, name, server)

    text = ask(settings, name, server, folder)
    try:
        answer = hoursread.read_answer(text, folder)
    except hoursread.Unreadable as e:
        raise Refused(f"{PROG}: {name} answered, but {e}: nothing was counted", 149) from None

    report = hourssum.count(answer, since, until, rate)
    report["asked_from"] = since

    if args.json:
        print(as_json(name, report, currency))
    else:
        sys.stdout.write(hourswords.words(name, report, currency))

    return 0


def main(argv):
    """Run server-hours with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        return run(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
