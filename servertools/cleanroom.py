"""cleanroom: opens and closes every private drive at the machine itself, so that nothing private is left on the machine. PLAN.md, Settled 183."""
import argparse
import os
import sys

from servertools import cleanroomchecks, serverreport
from servertools.serverreadonly import Failed, Machine

NEEDS_ROOT = "it needs root: run it with sudo in front"

DESCRIPTION = """\
cleanroom open CODE --dry-run [--network-open]
cleanroom status

open     Looks whether the private drive with this code, such as c07, may be opened: the machine, the drive and the programs. Opens nothing yet.
status   Says which private drive is open.

At the machine itself, as root. The folders that programs must write in are named in /etc/cleanroom.conf."""
EXIT_CODES = """\
exit codes:
  0  all is well
  2  bad arguments
  3  refused: nothing was changed"""


def say(line):
    print(f"cleanroom: {line}", flush=True)


def fail(words, code):
    """Say a failure; gives its exit code back."""
    print(f"cleanroom: {words}", file=sys.stderr, flush=True)
    return code


def _code(text):
    if not cleanroomchecks.CODE.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r}: a code is a letter and two or three digits, such as c07")
    return text


def do_open(args):
    """Look whether the drive may be opened; the exit code."""
    settings, machine = cleanroomchecks.read_settings(), Machine()
    now = cleanroomchecks.open_now(machine)
    if now:
        raise Failed(f"{now[0]} is open at {now[1]}: close it first: sudo cleanroom close")
    checks = cleanroomchecks.look(args.code, settings, machine, args.network_open)
    words, well = serverreport.total(f"open {args.code}", checks)
    for line in (*map(serverreport.line, checks), words, "--dry-run: nothing was changed"):
        say(line)
    return 0 if well else 3


def do_status(_args):
    """Say which private drive is open; the exit code."""
    now, before = cleanroomchecks.open_now(Machine()), cleanroomchecks.opened_before()
    if now:
        say(f"{now[0]} is open at {now[1]}")
    elif before:
        say(f"no private drive is open; {before} was, since the start: restart the machine before another is opened")
    else:
        say("no private drive is open, and none has been since the start")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="cleanroom", usage="cleanroom open CODE | status", description=DESCRIPTION, epilog=EXIT_CODES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    opening = verbs.add_parser("open", help="open a private drive", allow_abbrev=False)
    opening.add_argument("code", metavar="CODE", type=_code, help="the drive's label, such as c07")
    opening.add_argument("--dry-run", action="store_true", required=True, help="look at everything, and change nothing")
    opening.add_argument("--network-open", action="store_true", help="go on although the network is open: for a test machine")
    opening.set_defaults(work=do_open)
    verbs.add_parser("status", help="which private drive is open", allow_abbrev=False).set_defaults(work=do_status)
    return parser


def main(argv):
    """Run cleanroom with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    if os.geteuid() != 0:
        return fail(f"{NEEDS_ROOT}; nothing was changed", 3)
    try:
        return args.work(args)
    except Failed as failed:
        return fail(f"{str(failed).partition('; nothing was changed')[0]}; nothing was changed", 3)
