"""server-up: say whether a server answers over ssh, with no AWS key and no OK.

It asks the server its uptime over the checked ssh every tool uses, and says up, not answering, or not set up, with
an exit code for each. It starts, stops and wakes nothing, and writes nothing. PLAN.md, "server-up", says what it does.
"""
import argparse
import json
import subprocess
import sys

from servertools import servers

TIME_LIMIT = 10
OWN_CODES = {120: 140, 121: 141, 122: 142}
EXIT_CODES = """exit codes: server-up's own:
  0    up: the server answers over ssh
  2    bad arguments
  140  the settings file is missing or wrong, or names several servers and --server names none
  141  the server is not in the settings file or not in known_hosts
  142  the server's key cannot be read
  143  not answering"""


class Refused(Exception):
    """A failure of server-up's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-up",
        description="Say whether a server answers over ssh: up, not answering, or not set up.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    return parser


def choose_server(settings, name, path):
    """The server's name: the one given, or the only one in the settings file."""
    chosen = servers.chosen_server(settings, name)
    if chosen is not None:
        return chosen
    names = sorted(settings["servers"])
    raise Refused("server-up: the settings file has more than one server: name one with "
                  f"--server ({', '.join(names)})" if names else
                  f"server-up: {path} names no server", 140)


def get_server(args):
    """The settings and the server, checked as after-job checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-up")
        name = choose_server(settings, args.server, path)
        server = servers.check_server(settings, name, "server-up")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    return settings, name, server


def format_duration(seconds):
    """Format seconds into duration string like card writes them."""
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)

    if days > 0:
        return f"{days}d{hours:02d}h"
    if hours > 0:
        if minutes == 0:
            return f"{hours}h"
        return f"{hours}h{minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m"
    return f"{secs}s"


def ask_uptime(settings, server):
    """Ask the server its uptime over ssh. Returns (up_seconds, state)."""
    argv = servers.ssh_argv(settings, server, "cat /proc/uptime")
    new_argv = [arg.replace("ConnectTimeout=30", "ConnectTimeout=5") for arg in argv]

    try:
        done = subprocess.run(new_argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=None, timeout=TIME_LIMIT, text=True, check=False)
    except subprocess.TimeoutExpired:
        return None, "not answering"

    if done.returncode == 255:
        return None, "not answering"

    output = done.stdout.strip()
    if not output:
        return None, "up"

    first_word = output.split()[0]
    try:
        up_seconds = int(float(first_word))
    except ValueError:
        return None, "up"

    return up_seconds, "up"


def report_text(name, state, up_seconds):
    """Print the text line for the given state."""
    if state == "up":
        if up_seconds is not None:
            dur = format_duration(up_seconds)
            print(f"server-up: {name} is up (it answers over ssh), up {dur}.")
        else:
            print(f"server-up: {name} is up (it answers over ssh).")
    else:
        print(f"server-up: {name} is not answering over ssh: it may be stopped, starting, or unreachable from here. "
              "vmiao-server state, with the AWS key, gives the fuller answer.")


def run_command(args):
    """Check the server and ask its uptime; prints the result and returns the exit code."""
    name = args.server
    try:
        settings, name, server = get_server(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        if args.json:
            print(json.dumps({"server": name, "state": "not set up", "why": refused.message}))
        return refused.code

    up_seconds, state = ask_uptime(settings, server)

    if args.json:
        obj = {"server": name, "state": state, "up_seconds": up_seconds}
        print(json.dumps(obj))
    else:
        report_text(name, state, up_seconds)

    return 0 if state == "up" else 143


def main(argv):
    """Run server-up with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    return run_command(args)
