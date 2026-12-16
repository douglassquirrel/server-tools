"""The offline kit's verbs of server-setup: block, names and freeze, their flags, refusals and exit codes, handed to
the modules that do each. PLAN.md, "server-setup: the offline kit", says what they do.
"""

import sys

from servertools import serverblock, serverblockreport, serverfreeze, servermemlog, servernames

VERBS = ("block", "names", "memlog", "freeze")

USAGE = (
    "server-setup [--settings FILE] [--server NAME] block on [--minutes N] [--dry-run]\n"
    "server-setup [--settings FILE] [--server NAME] block keep|status|off [--dry-run]\n"
    "server-setup [--settings FILE] [--server NAME] block report [--out FOLDER]\n"
    "server-setup [--settings FILE] [--server NAME] names start [--minutes N]\n"
    "server-setup [--settings FILE] [--server NAME] names stop|report [--out FOLDER]\n"
    "server-setup [--settings FILE] [--server NAME] memlog start [--minutes N]\n"
    "server-setup [--settings FILE] [--server NAME] memlog stop|report [--out FOLDER]\n"
    "server-setup [--settings FILE] [--server NAME] freeze --out FOLDER [--models PATH]... [--checksums]"
)

EXIT_CODES = (
    "  224  block keep: the block is not on\n"
    "  225  block: the read or the change failed on the server\n"
    "  226  block on: a new ssh call did not come through (the block goes by itself at its time)\n"
    "  227  block on: not approved in the dialog\n"
    "  228  names and memlog: the read or the change failed on the server\n"
    "  229  freeze: the read failed on the server, or ended early (nothing written)\n"
    "  230  freeze: a --models path is not on the server (the rest written)"
)


def add_verbs(subparsers):
    """Add the block, names and freeze subparsers."""
    p_block = subparsers.add_parser("block", allow_abbrev=False,
                                    help=("block outgoing connections from the server for an offline test, "
                                          "and report what tried"))
    p_block.add_argument("action", choices=["status", "on", "keep", "off", "report"])
    p_block.add_argument("--minutes", type=int, default=None)
    p_block.add_argument("--dry-run", action="store_true")
    p_block.add_argument("--out", metavar="FOLDER", default=None)

    p_names = subparsers.add_parser("names", allow_abbrev=False,
                                    help="watch the names the server looks up, and report them")
    p_names.add_argument("action", choices=["start", "stop", "report"])
    p_names.add_argument("--minutes", type=int, default=None)
    p_names.add_argument("--out", metavar="FOLDER", default=None)

    p_memlog = subparsers.add_parser("memlog", allow_abbrev=False,
                                     help=("record main memory, swap and the card's memory through a test window, "
                                           "and report the peaks"))
    p_memlog.add_argument("action", choices=["start", "stop", "report"])
    p_memlog.add_argument("--minutes", type=int, default=None)
    p_memlog.add_argument("--dry-run", action="store_true")
    p_memlog.add_argument("--out", metavar="FOLDER", default=None)

    p_freeze = subparsers.add_parser("freeze", allow_abbrev=False,
                                     help="record, read only, what the server has, so another can be set up the same")
    p_freeze.add_argument("--out", metavar="FOLDER", required=True)
    p_freeze.add_argument("--models", metavar="PATH", action="append", default=[])
    p_freeze.add_argument("--checksums", action="store_true")


def _refuse_minutes(verb, action, minutes):
    if minutes is None:
        return None
    valid = {"block": ["on"], "names": ["start"], "memlog": ["start"]}
    if action not in valid.get(verb, []):
        print("server-setup: --minutes is for block on, names start and memlog start", file=sys.stderr)
        return 2
    if not (1 <= minutes <= 1440):
        print("server-setup: --minutes must be from 1 to 1440", file=sys.stderr)
        return 2
    return None


def _refuse_dry_run(verb, action, dry_run):
    if not dry_run:
        return None
    valid = {"block": ["on", "off"], "names": [], "memlog": []}
    if action not in valid.get(verb, []):
        print("server-setup: --dry-run is for block on and block off", file=sys.stderr)
        return 2
    return None


def _refuse_out(verb, action, out):
    if out is None:
        return None
    valid = {"block": ["report"], "names": ["report"], "memlog": ["report"]}
    if action not in valid.get(verb, []):
        print("server-setup: --out is for block report, names report and memlog report", file=sys.stderr)
        return 2
    return None


def refuse_early(args):
    """Check for invalid flag combinations. Returns 2 if refused, None otherwise."""
    verb = getattr(args, "verb", None)
    if verb not in ("block", "names", "memlog"):
        return None

    action = getattr(args, "action", None)
    minutes = getattr(args, "minutes", None)
    dry_run = getattr(args, "dry_run", False)
    out = getattr(args, "out", None)

    if _refuse_minutes(verb, action, minutes) == 2:
        return 2
    if _refuse_dry_run(verb, action, dry_run) == 2:
        return 2
    if _refuse_out(verb, action, out) == 2:
        return 2

    return None


def _run_block(args, settings, server, name):
    action = getattr(args, "action", None)
    minutes = getattr(args, "minutes", None)
    dry_run = getattr(args, "dry_run", False)
    out = getattr(args, "out", None)

    if action == "status":
        return serverblock.status(settings, server, name)
    elif action == "on":
        m = minutes if minutes is not None else 90
        return serverblock.block_on(settings, server, name, minutes=m, dry_run=dry_run)
    elif action == "keep":
        return serverblock.block_keep(settings, server, name)
    elif action == "off":
        return serverblock.block_off(settings, server, name, dry_run=dry_run)
    elif action == "report":
        return serverblockreport.report(settings, server, name, out=out)


def _run_names(args, settings, server, name):
    action = getattr(args, "action", None)
    minutes = getattr(args, "minutes", None)
    out = getattr(args, "out", None)

    if action == "start":
        m = minutes if minutes is not None else 90
        return servernames.names_start(settings, server, name, minutes=m)
    elif action == "stop":
        return servernames.names_stop(settings, server, name)
    elif action == "report":
        return servernames.names_report(settings, server, name, out=out)


def _run_memlog(args, settings, server, name):
    action = getattr(args, "action", None)
    minutes = getattr(args, "minutes", None)
    out = getattr(args, "out", None)

    if action == "start":
        m = minutes if minutes is not None else 90
        return servermemlog.memlog_start(settings, server, name, minutes=m)
    elif action == "stop":
        return servermemlog.memlog_stop(settings, server, name)
    elif action == "report":
        return servermemlog.memlog_report(settings, server, name, out=out)


def run(args, settings, server, name):
    """Dispatch to the appropriate module function."""
    verb = args.verb
    if verb == "block":
        return _run_block(args, settings, server, name)
    elif verb == "names":
        return _run_names(args, settings, server, name)
    elif verb == "memlog":
        return _run_memlog(args, settings, server, name)
    elif verb == "freeze":
        out = getattr(args, "out", None)
        models = getattr(args, "models", [])
        checksums = getattr(args, "checksums", False)
        return serverfreeze.freeze(settings, server, name, out=out, models=models, checksums=checksums)
    return 1
