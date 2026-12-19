"""The verbs of server-setup that make a new machine ready, accept it and close its network: their flags, refusals and exit codes, handed
to the modules that do each. PLAN.md, Settled 147, says what they do.
"""
from servertools import serverfirstboot

VERBS = ("first-boot",)

USAGE = "server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--dry-run]"

EXIT_CODES = (
    "  231  first-boot: the hold is on (server-setup update is for later)\n"
    "  232  first-boot: the read or the change failed on the server, or did not take\n"
    "  233  first-boot: not approved in the dialog"
)


def add_verbs(subparsers):
    """Add these verbs' subparsers."""
    p_first = subparsers.add_parser("first-boot", allow_abbrev=False,
                                    help="make a fresh server ready: upgraded, no automatic updates, no snapd")
    p_first.add_argument("--package", metavar="NAME", action="append", default=[], help="a package to install too")
    p_first.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")


def run(args, settings, server, name):
    """Hand the verb to its module; the exit code."""
    return serverfirstboot.first_boot(settings, server, name, args.package, args.dry_run)
