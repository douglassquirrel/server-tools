"""server-settings: check the settings file every program of server-tools reads, contacting nothing.

`server-settings check` reads the file as every program does and checks each server (or the one named) as they all
check it before contacting it: in the file, with card and projects, the AWS lines all or none, in known_hosts, its key
readable. It contacts no server and writes nothing. PLAN.md, "The whole settings file checked at every start, and
server-settings check", says what it does.
"""
import argparse
import sys

from servertools import servers

EXIT_CODES = """exit codes: server-settings' own:
  0    the settings file is right for every server checked
  2    bad arguments
  190  the settings file is missing or wrong, names no server, or a server lacks a line
  191  the server is not in the settings file or not in known_hosts
  192  the server's key cannot be read"""

OWN_CODES = {120: 190, 121: 191, 122: 192}


class Refused(Exception):
    """A failure of server-settings' own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-settings",
        usage="server-settings check [--settings FILE] [--server NAME]",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command")
    subparsers.required = True
    check = subparsers.add_parser("check")
    check.add_argument("--settings", help="the settings file")
    check.add_argument("--server", metavar="NAME", help="one server to check")
    return parser


def choose_servers(settings, name, path):
    """The servers to check: the one named, else every server in the file."""
    if name:
        return [name]
    names = list(settings["servers"])
    if not names:
        raise Refused(f"server-settings: {path} names no server", 190)
    return names


def get_settings_and_servers(args):
    """The settings and the servers to check, checked as after-job checks them; no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-settings")
        names = choose_servers(settings, args.server, path)
        results = []
        for name in names:
            server = servers.check_server(settings, name, "server-settings")
            results.append((name, server))
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    return path, results


def report_line(path, name, server):
    """The line saying the server is right."""
    if server.get("aws_instance"):
        return (f"server-settings: {path} is right: server {name} has address, user, key, card, projects and the AWS "
                "lines")
    return f"server-settings: {path} is right: server {name} has address, user, key, card and projects"


def run_command(args):
    """Check the servers; prints the result and returns the exit code."""
    try:
        path, results = get_settings_and_servers(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code

    for name, server in results:
        print(report_line(path, name, server))
    return 0


def main(argv):
    """Run server-settings with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    return run_command(args)
