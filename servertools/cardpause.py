"""card-pause: take the card on a server for yourself without stopping anyone, lengthen the time, end it, and see the
picture in plain words.

It runs card's own verbs on the server (status --json, reserve --after-current, release), over the checked ssh every
tool here uses, and adds plain words, not powers. It never starts or stops a server. PLAN.md, "card-pause", says what
it does.
"""
import argparse
import json
import math
import subprocess
import sys
import time

from servertools import cardbase, cardstate, servers

OWN_CODES = {120: 140, 121: 141, 122: 142}
EXIT_CODES = """exit codes: card's own (see card --help on the server), and these of card-pause's:
  2    bad arguments
  140  the settings file is missing or wrong, names no card for the server, or names several
       servers and --server names none
  141  the server is refused: not in the settings file, or not in known_hosts
  142  the server's key cannot be read
  143  the server cannot be reached (it may be stopped); card-pause never starts a server"""


class Refused(Exception):
    """A failure of card-pause's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="card-pause",
        description="Take the card on a server from the Mac: runs card's own verbs on the server, "
                    "over ssh, and shows the picture in plain words.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    parser.add_argument("duration", nargs="?", metavar="DURATION",
                        help="how long to hold the card")
    parser.add_argument("--for", dest="holder", metavar="NAME",
                        help="hold it for this name instead of yourself")
    parser.add_argument("--more", metavar="DURATION",
                        help="lengthen the current hold by this much")
    parser.add_argument("--end", action="store_true",
                        help="end the current hold")
    parser.add_argument("--dry-run", action="store_true",
                        help="show what would happen, but do nothing")
    return parser


def choose_server(settings, name, path):
    """The server's name: the one given, or the only one in the settings file."""
    chosen = servers.chosen_server(settings, name)
    if chosen is None:
        names = sorted(settings["servers"])
        message = ("card-pause: the settings file has more than one server: name one with "
                   f"--server ({', '.join(names)})" if names else
                   f"card-pause: {path} names no server")
        raise Refused(message, 140)
    return chosen


def server_for(args):
    """The settings and the server, checked as after-job checks them; no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "card-pause")
        name = choose_server(settings, args.server, path)
        server = servers.check_server(settings, name, "card-pause")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    if server["card"] is None:
        raise Refused(f"card-pause: server {name} has no card in {path}: add a line card = "
                      "THE CARD COMMAND ON THE SERVER", 140)
    return settings, name, server


def run_card(settings, server, name, words, capture=False):
    """Run card on the server with these words; returns the exit code and stdout if captured."""
    command = servers.remote(server["card"] + words)
    argv = servers.ssh_argv(settings, server, command)
    kwargs = {}
    if capture:
        kwargs["capture_output"] = True
        kwargs["text"] = True
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, check=False, **kwargs)
    if done.returncode == 255:
        message = (f"card-pause: cannot reach server {name} (ssh exit 255): it may be stopped, or this "
                   "network not let in. card-pause never starts a server.")
        raise Refused(message, 143)
    return done


def status_json(settings, server, name):
    """Get the status from the server as JSON."""
    done = run_card(settings, server, name, ["status", "--json"], capture=True)
    if done.returncode != 0:
        stderr = done.stderr.strip() if done.stderr else ""
        raise Refused(stderr, done.returncode)
    return json.loads(done.stdout)


def format_job(job):
    """Format a job for display."""
    return cardstate.label(job)


def format_reservation(reservation):
    """Format the reservation line."""
    if not reservation:
        return "Held: nobody."
    who = reservation["who"]
    until = reservation.get("until")
    if until is not None:
        return f"Held: for {who} until {cardbase.clock_time(until)}."
    duration = reservation.get("duration", 0)
    after_job = reservation.get("after_job")
    dur_str = cardbase.format_duration(duration)
    if after_job:
        return f"Held: for {who} for {dur_str}, from when job {after_job} ends."
    return f"Held: for {who} for {dur_str}."


def format_running(running):
    """Format the running job line."""
    if not running:
        return "Running: nothing."
    label = format_job(running)
    started = running.get("started")
    limit = running.get("limit")
    start_str = cardbase.clock_time(started) if started else "?"
    end_str = cardbase.clock_time(started + limit) if started and limit else "?"
    return f'Running: {label} since {start_str}, ends by {end_str} at the latest.'


def format_waiting(waiting):
    """Format the waiting jobs line."""
    if not waiting:
        return "Waiting: nothing."
    labels = [format_job(job) for job in waiting]
    return "Waiting, in turn order: " + ", ".join(labels) + "."


def show_picture(status):
    """Print the three lines of the picture."""
    res = status.get("reservation")
    run = status.get("running")
    wait = status.get("waiting", [])
    print(format_reservation(res))
    print(format_running(run))
    print(format_waiting(wait))


def check_args(args):
    """Check argument combinations before doing anything."""
    count = sum([args.duration is not None, args.more is not None, args.end])
    if count > 1:
        raise Refused("card-pause: give a DURATION, --more or --end, only one of them", 2)
    if args.holder and args.duration is None:
        raise Refused("card-pause: --for goes with a DURATION, as in  card-pause 1h --for NAME", 2)


def handle_duration(args, settings, server, name):
    """Handle a DURATION argument."""
    words = ["reserve", args.duration, "--after-current"]
    if args.holder:
        words.extend(["--who", args.holder])
    if args.dry_run:
        words.append("--dry-run")
    done = run_card(settings, server, name, words)
    if done.returncode != 0:
        return done.returncode
    if args.dry_run:
        return 0
    status = status_json(settings, server, name)
    show_picture(status)
    return 0


def handle_more(args, settings, server, name):
    """Handle --more DURATION."""
    status = status_json(settings, server, name)
    reservation = status.get("reservation")
    if not reservation:
        raise Refused("card-pause: the card is not held: nothing to lengthen; card-pause DURATION holds it.", 121)
    holder = reservation["who"]
    until = reservation.get("until")
    extra = cardbase.parse_duration(args.more)
    if until is None:
        base = reservation.get("duration", 0)
        total = math.ceil(base + extra)
    else:
        remaining = math.ceil(until - time.time())
        total = max(0, remaining) + math.ceil(extra)
    words = ["reserve", f"{int(total)}s", "--after-current", "--who", holder]
    if args.dry_run:
        words.append("--dry-run")
    done = run_card(settings, server, name, words)
    if done.returncode != 0:
        return done.returncode
    if args.dry_run:
        return 0
    status = status_json(settings, server, name)
    show_picture(status)
    return 0


def handle_end(args, settings, server, name):
    """Handle --end."""
    status = status_json(settings, server, name)
    reservation = status.get("reservation")
    if not reservation:
        print("card-pause: the card is not held: nothing to end.")
        return 0
    holder = reservation["who"]
    words = ["release", "--who", holder]
    if args.dry_run:
        words.append("--dry-run")
    done = run_card(settings, server, name, words)
    if done.returncode != 0:
        return done.returncode
    if args.dry_run:
        return 0
    status = status_json(settings, server, name)
    show_picture(status)
    return 0


def main(argv):
    """Run card-pause with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        check_args(args)
        settings, name, server = server_for(args)
        if args.duration:
            return handle_duration(args, settings, server, name)
        if args.more:
            return handle_more(args, settings, server, name)
        if args.end:
            return handle_end(args, settings, server, name)
        status = status_json(settings, server, name)
        show_picture(status)
        return 0
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
