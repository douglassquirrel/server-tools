"""cleanroom: opens and closes every private drive at the machine itself, so that nothing private is left on the machine. PLAN.md, Settled 183."""
import argparse
import os
import sys

from servertools import cleanroomchecks, cleanroomopen, serverreport
from servertools.serverreadonly import Failed, Machine

NEEDS_ROOT = "it needs root: run it with sudo in front"

DESCRIPTION = """\
cleanroom open CODE [--network-open] [--dry-run]
cleanroom status

open     Opens the private drive with this code, such as c07, once the machine, the drive and the programs are found to be ready: its passphrase is asked for, the command log and the
         folders that programs write in are put on it, and /data/work is made read-only until the next start. If a step fails, all is put back and the drive is locked.
status   Says which private drive is open.

At the machine itself, as root. The folders that programs must write in are named in /etc/cleanroom.conf."""
EXIT_CODES = """\
exit codes:
  0  all is well
  1  open: the drive is open, but a program did not start again
  2  bad arguments
  3  refused, or not opened: all is as it was
  4  open: not opened, and not all could be put back: restart the machine"""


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


def _look(args, settings):
    """Look whether the drive may be opened, and say all that was looked at; whether it may."""
    machine = Machine()
    now = cleanroomchecks.open_now(machine)
    if now:
        raise Failed(f"{now[0]} is open at {now[1]}: close it first: sudo cleanroom close")
    checks = cleanroomchecks.look(args.code, settings, machine, args.network_open)
    words, well = serverreport.total(f"open {args.code}", checks)
    for line in (*map(serverreport.line, checks), words):
        say(line)
    return well


def do_open(args):
    """Open the drive, or with --dry-run only look whether it may be opened; the exit code."""
    if not args.dry_run and not sys.stdin.isatty():
        raise Failed("the passphrase must be typed at a terminal, never piped in")
    settings = cleanroomchecks.read_settings()
    well = _look(args, settings)
    if args.dry_run or not well:
        say("--dry-run: nothing was changed" if args.dry_run else "nothing was changed")
        return 0 if well else 3
    try:
        wrong = cleanroomopen.open_drive(args.code, settings, say)
    except cleanroomopen.NotOpened as not_opened:
        return fail(str(not_opened), not_opened.code)
    for words in wrong:
        fail(words, 1)
    say(f"{args.code} is open at {cleanroomchecks.place_of(args.code)}. When you are done: sudo ./cleanroom close")
    return 1 if wrong else 0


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
    opening.add_argument("--dry-run", action="store_true", help="look at everything, and change nothing")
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
