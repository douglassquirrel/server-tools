"""cleanroom: opens and closes every private drive at the machine itself, so that nothing private is left on the machine. PLAN.md, Settled 183."""
import argparse
import os
import sys

from servertools import (
    cleanroombackuprun,
    cleanroomchecks,
    cleanroomclose,
    cleanroomlock,
    cleanroomopen,
    cleanroomquiet,
    cleanroomsteps,
    cleanroomtop,
    cleanroomtyped,
    serverreport,
    typed,
)
from servertools.drivemarks import CLOSING
from servertools.serverreadonly import Failed, Machine

NEEDS_ROOT = "it needs root: run it with sudo in front"
IS_OPEN = (0, 1, 5)          # the exit codes of open that leave the drive open

DESCRIPTION = """\
cleanroom open CODE [--pages-stopped] [--network-open] [--the-main-drive-is-lost] [--dry-run]
cleanroom close [--when-done | --stop-now]
cleanroom backup MAIN BACKUP [--adopt] [--allow-deletions] [--the-main-drive-is-right] [--network-open] [--dry-run]
cleanroom status

open     Opens the private drive with this code, such as c07, once the machine, the drive and the programs are found to be ready: its passphrase is asked for, the command log goes on it, and an
         overlay on /data/work puts everything that programs write there on it; the machine's own /data/work is read-only until the next start. If a step fails, all is put back and the drive is locked;
         once programs were started beside the drive it ends as `close` does, and the machine is to be restarted.
         The programs that start with the machine (server-boot's, such as the pages) are stopped, and started again with the drive open; with --pages-stopped they stay stopped, for a private training.
close    Closes the drive that is open: nothing runs on it then, and it is locked; it is never unmounted by force. Plain, it is refused while a job of card runs or waits, or a program
         uses the drive, and names them. --when-done lets what runs end, and starts nothing new. --stop-now stops card's jobs; other programs it only names.
backup   Brings a backup drive up to date from its main drive, once it has said what it would do and was given the word: both passphrases are asked for, the main drive is only read, the two are
         compared after the copy, and both are locked. The machine is to be restarted then.
status   Says which private drive is open.

At the machine itself, as root. /etc/cleanroom.conf names the card's folder (CARD=) and the folders that must hold nothing on the machine's own disk (EMPTY=, a line each), and the
pages that must not run while a drive is open, a line each: PAGE=WHO/NAME for a program of server-boot's, and PAGE=FILE WORDS for one started by hand, with the file that holds its process number."""
EXIT_CODES = """\
exit codes:
  0  all is well
  1  open: the drive is open, but look at what it says: a program did not start again, or other accounts can reach something on the drive; close: closed, but look at what it says;
     backup: look at what it says: the two are not the same after the copy, its record could not be kept, the command log is not whole, or something was written to the machine's own disks
  2  bad arguments
  3  refused, not opened, not closed, or not backed up: all is as it was; status: a drive is only half open, was pulled out, or somebody opened it by hand under another name
  4  stopped half way: open: restart the machine; close: the drive is NOT locked yet: run it again;
     backup: the copy stopped half way, or something could not be put back or locked: restart the machine
  5  open: the drive is open, but it hides something of the machine's, such as a newer release: look at what it says
  6  a fault in cleanroom itself: do not unplug anything, and ask cleanroom status what is open"""


def say(line):
    """Say a line."""
    cleanroomquiet.put(f"cleanroom: {line}", sys.stdout)


def fail(words, code):
    """Say a failure; gives its exit code back."""
    cleanroomquiet.put(f"cleanroom: {words}", sys.stderr)
    return code


def at_a_terminal():
    """Whether all that is typed and said goes through a terminal. With only the output piped, sudo runs us in the background, and what is typed at cryptsetup's prompt is shown."""
    return all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))


def _code(text):
    if not cleanroomchecks.CODE.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r}: a code is a letter and two or three digits, such as c07")
    return text


def _none_open(machine):
    """A Failed that names each private drive that is open, or only unlocked."""
    drives, by_hand = cleanroomchecks.all_open(machine), cleanroomchecks.opened_by_hand(machine)
    if drives or by_hand:
        raise Failed(_open_ones(drives, by_hand))


def _open_ones(drives, by_hand):
    """The drives that are open, in words with what to do, in its order: ours are closed before the restart that one opened by hand wants."""
    ours = f"{cleanroomchecks.open_in_words(drives)}: close {'it' if len(drives) == 1 else 'them'} first: {typed.line('cleanroom', 'close')}" if drives else ""
    return "; ".join(filter(None, (ours, by_hand)))


def _look(args, settings):
    """Look whether the drive may be opened, and say all that was looked at; whether it may."""
    machine = Machine()
    _none_open(machine)
    checks = [*cleanroomchecks.look(args.code, settings, machine, args.network_open, args.pages_stopped), cleanroomtop.machines_own()]
    words, well = serverreport.total(f"open {args.code}", checks)
    for line in (*map(serverreport.line, checks), words):
        say(line)
    return well


def do_open(args):
    """Open the drive, or with --dry-run only look whether it may be opened; the exit code."""
    if not args.dry_run and not at_a_terminal():
        raise Failed("the passphrase must be typed at a terminal, with nothing piped into cleanroom or out of it, or it could be seen")
    settings = cleanroomchecks.read_settings()
    cleanroomchecks.check_card_services(settings)
    well = _look(args, settings)
    if args.dry_run or not well:
        say("--dry-run: nothing was changed" if args.dry_run else "nothing was changed")
        return 0 if well else 3
    try:
        wrong, hides = cleanroomopen.open_drive(args.code, settings, say, args.the_main_drive_is_lost, args.pages_stopped)
    except cleanroomopen.NotOpened as not_opened:
        return fail(str(not_opened), not_opened.code)
    for words in wrong:
        fail(words, 1)
    say(f"{args.code} is open at {cleanroomchecks.place_of(args.code)}. When you are done: {typed.line('cleanroom', 'close')}")
    if hides:
        return fail(f"{args.code} hides something of the machine's, named above: this session uses what is on the drive", 5)
    return 1 if wrong else 0


def do_close(args):
    """Close the drive that is open; the exit code."""
    try:
        return cleanroomclose.close_drive("when done" if args.when_done else "stop now" if args.stop_now else "plain", say)
    except cleanroomclose.StaysOpen as open_still:
        return fail(str(open_still), 3)
    except cleanroomclose.NotLocked as not_locked:
        return fail(str(not_locked), 4)


def do_backup(args):
    """Bring a backup drive up to date from its main drive, or with --dry-run only look whether it may be; the exit code."""
    if not args.dry_run and not at_a_terminal():
        raise Failed("the passphrase must be typed at a terminal, with nothing piped into cleanroom or out of it, or it could be seen")
    if args.main == args.backup:
        raise Failed(f"the main drive and its backup must be two drives: {args.main} was given twice")
    settings = cleanroomchecks.read_settings()
    machine = Machine()
    _none_open(machine)
    checks = [*cleanroomchecks.look_for_backup(args.main, args.backup, machine, args.network_open, settings), cleanroomtop.machines_own()]
    words, well = serverreport.total(f"backup {args.main} {args.backup}", checks)
    for line in (*map(serverreport.line, checks), words):
        say(line)
    if args.dry_run or not well:
        say("--dry-run: nothing was changed" if args.dry_run else "nothing was changed")
        return 0 if well else 3
    try:
        return cleanroombackuprun.backup_drives(args.main, args.backup, args.adopt, args.allow_deletions, args.the_main_drive_is_right, say, settings)
    except cleanroombackuprun.Stopped as stopped:
        return fail(str(stopped), stopped.code)


def do_status(_args):
    """Say which private drive is open, and whether another cleanroom is at work; the exit code."""
    busy = cleanroomlock.at_work()       # asked first: one that ends while we look is not called cut off
    machine = Machine()
    drives = cleanroomchecks.all_open(machine)
    trouble, half = _in_trouble(drives, machine), _half_open(drives, machine)
    if busy and half and not trouble:
        half = f"{cleanroomchecks.open_in_words(drives)}: a cleanroom or work-backup is at work on {'it' if len(drives) == 1 else 'them'} just now, in another window: wait for its end"
    if not (busy or half) and cleanroomchecks.at(CLOSING).exists():
        how = (f"{cleanroomchecks.open_in_words(drives)}, but a closing of it was cut off" if drives else
               f"no private drive is open, but the closing of {cleanroomchecks.opened_before() or 'one'} was cut off before its leak check")
        half = f"{how}: while its mark ({CLOSING}) is there, no planned stop of the machine comes, and programs that look for it start nothing: {'close it again' if drives else 'run'}: {typed.line('cleanroom', 'close')}"
    if trouble or half:
        return fail(trouble or half, 3)
    say(_which_is_open(drives))
    if busy:
        say("a cleanroom or work-backup is at work just now, in another window")
    return 0


def _in_trouble(drives, machine):
    """A drive that somebody opened under another name, or that was pulled out while it was open, or that the kernel stopped writing on, in words with what to do; "" if there is none."""
    by_hand = cleanroomchecks.opened_by_hand(machine)
    if by_hand:
        return _open_ones(drives, by_hand)
    gone = [code for code, place in drives if place and not cleanroomchecks.is_there(code)]
    if gone:
        was = "was pulled out while it was" if len(gone) == 1 else "were pulled out while they were"
        return f"{' and '.join(gone)} {was} open: what is written there now is lost: do no more work; run {typed.line('cleanroom', 'close')}, and restart"
    failed = [code for code, place in drives if place and cleanroomsteps.gave_up(place)]
    if failed:
        return (f"the machine stopped writing on {' and '.join(failed)} after a fault: what was written last is not on it, and nothing more will be: do no more work; "
                f"run {typed.line('cleanroom', 'close')}, and restart")
    return ""


def _half_open(drives, machine):
    """What an opening, a closing or a backup leaves behind that was cut off, or that is at work, in words with what to do; "" for a session as it should be, or for none."""
    if not drives:
        return ""
    if len(drives) > 1:
        return f"{cleanroomchecks.open_in_words(drives)}: that is no session, but what a backup leaves that was cut off: do not unplug them: run {typed.line('cleanroom', 'close')}"
    code, place = drives[0]
    if place is None:
        return f"{cleanroomchecks.open_in_words(drives)}: do not unplug it: run {typed.line('cleanroom', 'close')}"
    if cleanroomchecks.WORK in machine.writable:
        return f"{code} is at {place}, but its opening was not finished, and {cleanroomchecks.WORK} can still be written: do no private work; run {typed.line('cleanroom', 'close')}, and restart"
    if not (cleanroomchecks.has_overlay(machine, place) and cleanroomchecks.at(cleanroomsteps.OPEN).exists()):
        return f"{code} is at {place}, but it is only half open: an opening or a closing of it was cut off: do no private work; run {typed.line('cleanroom', 'close')}, and restart"
    return ""


def _which_is_open(drives):
    if drives:
        return cleanroomchecks.open_in_words(drives)
    before = cleanroomchecks.opened_before()
    if before:
        return f"no private drive is open; {before} {'were' if ' and ' in before else 'was'}, since the start: restart the machine before another is opened"
    return "no private drive is open, and none has been since the start"


def build_parser():
    parser = argparse.ArgumentParser(prog="cleanroom", usage="cleanroom open CODE | backup MAIN BACKUP | status | close [--when-done | --stop-now]", description=DESCRIPTION, epilog=EXIT_CODES,
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    opening = verbs.add_parser("open", help="open a private drive", allow_abbrev=False)
    opening.add_argument("code", metavar="CODE", type=_code, help="the drive's label, such as c07")
    opening.add_argument("--dry-run", action="store_true", help="look at everything, and change nothing")
    opening.add_argument("--pages-stopped", action="store_true", help="leave the programs that start with the machine stopped, for a private training")
    opening.add_argument("--network-open", action="store_true", help="go on although the network is open: for a test machine")
    opening.add_argument("--the-main-drive-is-lost", action="store_true", help="open a backup drive because its main drive is lost or broken: it becomes the main drive")
    opening.set_defaults(work=do_open)
    backing = verbs.add_parser("backup", help="bring a backup drive up to date from its main drive", allow_abbrev=False)
    backing.add_argument("main", metavar="MAIN", type=_code, help="the main drive's label, such as i01 or c07: it is only read")
    backing.add_argument("backup", metavar="BACKUP", type=_code, help="its backup's label, such as i02 or c08")
    backing.add_argument("--adopt", action="store_true", help="take a backup that has no mark yet as the backup of MAIN, once the copy is made and compared")
    backing.add_argument("--allow-deletions", action="store_true", help="go on although many files would be deleted from the backup, or it holds a file newer than any on MAIN")
    backing.add_argument("--the-main-drive-is-right", action="store_true", help="copy also the files that have the same size and time on both drives but other content, once you know that MAIN's are the good ones")
    backing.add_argument("--network-open", action="store_true", help="go on although the network is open: for a test machine")
    backing.add_argument("--dry-run", action="store_true", help="look at the machine and the drives' labels, and change nothing")
    backing.set_defaults(work=do_backup)
    verbs.add_parser("status", help="which private drive is open", allow_abbrev=False).set_defaults(work=do_status)
    closing = verbs.add_parser("close", help="close the private drive that is open", usage="cleanroom open CODE | backup MAIN BACKUP | status | close [--when-done | --stop-now]", allow_abbrev=False)
    ways = closing.add_mutually_exclusive_group()
    ways.add_argument("--when-done", action="store_true", help="let what runs end, start nothing new, then close")
    ways.add_argument("--stop-now", action="store_true", help="stop the jobs of card, then close")
    closing.set_defaults(work=do_close)
    return parser


def main(argv):
    """Run cleanroom with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    if os.geteuid() != 0:
        return fail(f"{NEEDS_ROOT}; nothing was changed", 3)
    if args.verb not in ("open", "backup") or args.dry_run or not at_a_terminal():          # with a pipe we run in the background, where setting the terminal would stop us before the refusal is said
        return _run(args)
    with cleanroomtyped.ahead() as keys:
        code = _run(args)
        keys.is_for_the_shell = args.verb == "open" and code in IS_OPEN
        return code


def _run(args):
    """Do what the verb says; the exit code, with every failure said."""
    try:
        if args.verb == "status" or getattr(args, "dry_run", False):     # these only look
            return args.work(args)
        with cleanroomlock.only_one():
            return args.work(args)
    except Failed as failed:
        return fail(f"{str(failed).partition('; nothing was changed')[0]}; nothing was changed", 3)
    except Exception as error:  # noqa: BLE001 (a traceback ends with 1, which says that the drive is closed, or open)
        return fail(f"{cleanroomsteps.in_plain_words(error)}: do not unplug anything: {typed.line('cleanroom', 'status')} says what is open; if that fails too, shut the machine down: once it is off, every drive is locked", 6)
