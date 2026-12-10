"""server-card: take and release the card on a server from the Mac, without writing ssh.

A thin front end: it runs card's own verbs on the server, over the ssh and settings after-job
uses, and passes card's output and exit code back. It never starts or stops a server.
PLAN.md, "server-card", says what it does.
"""
import argparse
import subprocess
import sys

from servertools import servers

VERBS = ("status", "reserve", "release", "run", "wait", "usage", "stop", "services", "cancel-stop")
OWN_CODES = {120: 140, 121: 141, 122: 142}
EXIT_CODES = """exit codes: card's own (see card --help on the server), and these of server-card's:
  2    bad arguments, or a verb card does not have
  140  the settings file is missing or wrong, names no card for the server, or names several
       servers and --server names none
  141  the server is refused: not in the settings file, or not in known_hosts
  142  the server's key cannot be read
  143  the server cannot be reached (it may be stopped); server-card never starts a server"""


class Refused(Exception):
    """A failure of server-card's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-card",
        description="Take and release the card on a server from the Mac: runs card's own verbs "
                    "(status, reserve, release, run, wait, usage, stop, services, cancel-stop) on the server named in the "
                    "settings file, over ssh, and passes back what card says.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    parser.add_argument("verb", metavar="VERB", help="one of card's verbs: " + ", ".join(VERBS))
    parser.add_argument("arguments", nargs=argparse.REMAINDER,
                        help="card's own arguments for the verb, as card takes them")
    return parser


def choose_server(settings, name, path):
    """The server's name: the one given, or the only one in the settings file."""
    if name:
        return name
    names = sorted(settings["servers"])
    if len(names) == 1:
        return names[0]
    raise Refused("server-card: the settings file has more than one server: name one with "
                  f"--server ({', '.join(names)})" if names else
                  f"server-card: {path} names no server", 140)


def server_for(args):
    """The settings and the server, checked as after-job checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-card")
        name = choose_server(settings, args.server, path)
        server = servers.check_server(settings, name, "server-card")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    if server["card"] is None:
        raise Refused(f"server-card: server {name} has no card in {path}: add a line card = "
                      "THE CARD COMMAND ON THE SERVER", 140)
    return settings, name, server


def main(argv):
    """Run server-card with these arguments; returns the exit code (card's own, or 140 to 143)."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        if args.verb not in VERBS:
            raise Refused(f"server-card: '{args.verb}' is not a verb of card: the verbs are "
                          f"{', '.join(VERBS[:-1])} and {VERBS[-1]}", 2)
        settings, name, server = server_for(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    command = servers.remote(server["card"] + [args.verb] + args.arguments)
    done = subprocess.run(servers.ssh_argv(settings, server, command), stdin=subprocess.DEVNULL,
                          check=False)
    if done.returncode == 255:
        print(f"server-card: cannot reach server {name} (ssh exit 255): it may be stopped, or "
              "this network not let in. server-card never starts a server.", file=sys.stderr)
        return 143
    return done.returncode
