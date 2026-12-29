"""card: share one graphics card on a server between projects and its owner.

One folder of state on the server; no background process: each `card run` waits its own turn. (While a server stop is
planned, and only then, a small helper looks for it once a minute: cardstopafter.py.)
PLAN.md, "card", says what it does; card's parts are in the card*.py modules beside this one."""
import argparse
import errno
import os
import signal
import sys

from servertools import cardjobs, cardowner
from servertools.cardbase import (
    GONE,
    KEEP_ENDED,
    NAME_LONGEST,
    SIGNALS,
    STOPPED,
    CardError,
    Clock,
    format_duration,
    is_alive,
    on_hangup,
    on_signal,
    parse_conf,
    parse_duration,
    say,
)
from servertools.cardclear import command_free
from servertools.cardgiveway import parse_give_way
from servertools.cardhold import command_hold
from servertools.cardidle import parse_check
from servertools.cardjobs import (
    check_name,
    command_run,
    command_stop,
    new_job,
    signal_group,
)
from servertools.cardrelease import command_install_release
from servertools.cardreserve import command_release, command_reserve
from servertools.cardservices import command_services, parse_service
from servertools.cardstate import Folder, whose_turn
from servertools.cardstatus import (
    command_log,
    command_status,
    command_usage,
    command_wait,
    job_line,
)
from servertools.cardstopafter import (
    LOOK_EVERY,
    command_cancel_stop,
    command_look_for_stop,
    command_stop_after,
)
from servertools.cardwindow import command_window

# Names reached through `card` as before the split; card's parts live in the card*.py modules beside this one.
__all__ = ["GONE", "KEEP_ENDED", "CardError", "Clock", "Folder", "build_parser", "is_alive", "job_line", "main",
           "new_job", "parse", "parse_conf", "parse_duration", "parse_service", "say", "signal_group", "whose_turn"]

EXIT_CODES = """exit codes:
  0    done (for run: the command's own exit code; for wait: the code run gave the job)
  2    bad arguments
  120  the folder or its card.conf is missing or wrong
  121  refused: --no-wait and the job cannot start now, or reserved for another name; stop: the
       job is another name's; stop-after, cancel-stop: no SHUTDOWN, a stop already planned, a job not
       waiting or running, or another name's plan; window: no LONG_WINDOW, or not the owner; free: a job runs or waits, the card is reserved, or card.conf has no SERVICES
  122  the job was stopped at its limit
  123  the command could not be started
  124  card itself was stopped (Ctrl-C, SIGTERM); its job was stopped and taken off. A hang-up
       does not stop it: the job goes on, and its output is kept for card wait --output
  125  no such job (wait, stop)
  126  the FREE command in card.conf failed or could not start (release --free), or
       SHUTDOWN_CANCEL (cancel-stop)
  127  the job's card process had gone (wait)
  128  the job was stopped with card stop
  129  a service file is wrong, unsafe, or names a program that is not there (services)
  130  free: a STOP failed or memory is still in use
  131  the queue's folder, or a file in it, cannot be read or written by card's user
  132  install-release: the release file is refused or cannot be read, or it is older than the current one and --allow-older was not given (nothing was changed)
  133  install-release: the release could not be put in its folder, or current could not be switched
  134  run: refused, because root called it against a queue that belongs to another user (nothing was queued); every verb: root cannot use this queue safely (the message says why)
  135  the job was idle and was stopped for a waiting job (run --idle-check); it is not put back
  136  the service named is not offered on this machine: nothing is at its ONLY_WHERE path (run --uses, run --keeps, services --check)
  138  cancel-stop: the plan is gone, but the server may still stop, as that could not be called off (the message says why)"""


def _add_hold(verbs):
    """The parser of `card hold`."""
    hold = verbs.add_parser("hold", help="say that a piece of work is being done on this server; it reserves nothing", allow_abbrev=False)
    hold.add_argument("--who", required=True, help="whose work it is")
    hold.add_argument("--for", dest="duration", metavar="DURATION", help="until when, from now: 2h, 8h; at most 24h")
    hold.add_argument("--renew", type=int, metavar="N", help="give hold N a new time, from now")
    hold.add_argument("--end", type=int, metavar="N", help="end hold N now")
    hold.add_argument("what", nargs="?", metavar="WHAT", help="what is being done, in a few words; everybody who reads card status sees them, so no client's name and nothing private")


def _add_although_held(install_release):
    """install-release's flag --although-held."""
    install_release.add_argument("--although-held", metavar="NAME", help="install although a piece of work is going on here (card hold), as NAME said yes: whoever the hold belongs to, or the server's owner. For a person who has looked and asked, never on one's own judgement; NAME is kept in PROJECTS/server-tools/although-held.log")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="card",
        description="Share one graphics card on a server: one job at a time (or several that share one service), the owner's first, "
                    "then short jobs, then long ones, with reservations. The folder (--dir or "
                    "CARD_DIR) holds card.conf (OWNER=NAME; SHORT and GRACE optional) and card's "
                    "state.",
        epilog=EXIT_CODES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument("--dir", help="the folder holding card.conf and card's state "
                                      "(default: CARD_DIR)")
    verbs = parser.add_subparsers(dest="verb", required=True, metavar="VERB")
    run = verbs.add_parser("run", help="queue a command, wait its turn, run it", allow_abbrev=False)
    run.add_argument("--who", required=True, help="whose job this is")
    run.add_argument("--limit", required=True, help="the longest it may run: 90s, 45m, 2h")
    run.add_argument("--expect", metavar="DURATION",
                     help="the time the job is expected to take, at most its limit (default: the limit)")
    run.add_argument("--stoppable", action="store_true",
                     help="it may be stopped for a reservation and started again after")
    run.add_argument("--idle-check", metavar="COMMAND",
                     help="with --stoppable: a program and its arguments, as one argument, that exits 0 when the job is idle; while "
                          "another job waits that could start, card runs it (with no shell) and ends an idle job at once, not putting it back")
    run.add_argument("--give-way", metavar="DURATION",
                     help="start only when no job without this mark runs, waits, or has ended within this time: for work that is lower in the order (at most 24h)")
    run.add_argument("--no-wait", action="store_true",
                     help="if it cannot start at once, refuse instead of waiting")
    run.add_argument("--name", help="(needed) a very short name for the job, 1 to 40 characters, shown with its "
                                    'number wherever card speaks of it: "edit-video test"')
    run.add_argument("--uses", action="append", metavar="NAME",
                     help="a service this job uses (again for more)")
    run.add_argument("--keeps", action="append", metavar="NAME",
                     help="a service to leave loaded, though this job does not use it (again for more)")
    run.add_argument("--shares", metavar="NAME",
                     help="the one service this job uses, and it may run beside other jobs that share it: as many at once as SHARE= in the service's file says")
    run.add_argument("--free-after", action="store_true",
                     help="once the job has ended, however it ended, stop every loaded service, and start no other job before that: for a job whose services hold in memory what it heard, such as a call")
    run.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    run.add_argument("--no-output", action="store_true", help="the job's output goes nowhere: nothing of it is kept "
                                                              "or copied (for jobs that serve private words); card's own lines about the job are kept as for any job")
    run.add_argument("command", nargs=argparse.REMAINDER, help="-- COMMAND [ARG ...]")
    status = verbs.add_parser("status", help="what runs, what waits, what is reserved", allow_abbrev=False)
    status.add_argument("--json", action="store_true", help="the same facts as JSON, for programs")
    reserve = verbs.add_parser("reserve", help="hold the card for a name for a while", allow_abbrev=False)
    reserve.add_argument("duration", help="for how long: 90s, 45m, 2h")
    reserve.add_argument("--who", help="for whom (default: OWNER in card.conf)")
    reserve.add_argument("--wait", action="store_true",
                         help="if another holds the card, queue for the next turn instead of refusing")
    reserve.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    reserve.add_argument("--after-current", action="store_true",
                         help="do not stop the job running now: the reservation begins when it ends")
    release = verbs.add_parser("release", help="end the reservation now", allow_abbrev=False)
    release.add_argument("--who", help="end it only if this name holds it")
    release.add_argument("--free", action="store_true",
                         help="then empty the card, with the FREE command in card.conf")
    release.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    wait = verbs.add_parser("wait", help="return when a job has ended, saying how, with the code "
                                         "run gave it", allow_abbrev=False)
    wait.add_argument("job", type=int, help="the job's number")
    wait.add_argument("--output", action="store_true",
                      help="print the job's kept output on stdout, and the line on stderr")
    log = verbs.add_parser("log", help="print a job's kept output, whether it waits, runs or has ended; never waits", allow_abbrev=False)
    log.add_argument("job", type=int, help="the job's number")
    stop_verb = verbs.add_parser("stop", help="take a job off the queue, or stop it if it runs", allow_abbrev=False)
    stop_verb.add_argument("job", type=int, help="the job's number")
    stop_verb.add_argument("--who", help="stop it only if it is this name's")
    stop_after = verbs.add_parser("stop-after", help="plan that the server stops itself after this job, once "
                                                     "the card is empty (SHUTDOWN in card.conf)", allow_abbrev=False)
    stop_after.add_argument("job", type=int, help="the job's number")
    stop_after.add_argument("--who", required=True, help="who asks for the stop")
    stop_after.add_argument("--within", default="12h", help="the plan lapses after this long: 90m, 12h; at most 24h")
    stop_after.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    cancel_stop = verbs.add_parser("cancel-stop", help="end the planned server stop, calling it off if asked", allow_abbrev=False)
    cancel_stop.add_argument("--who", help="cancel it only if it is this name's")
    look_for_stop = verbs.add_parser("look-for-stop", help="card's own: what stop-after starts, to look for the stop while it is planned", allow_abbrev=False)
    look_for_stop.add_argument("--until", type=float, required=True, metavar="SECONDS")
    look_for_stop.add_argument("--every", type=float, default=LOOK_EVERY, metavar="SECONDS")
    usage = verbs.add_parser("usage", help="who has used the card, and for how long", allow_abbrev=False)
    usage.add_argument("--since", metavar="YYYY-MM-DD", help="count only use after this day began")
    usage.add_argument("--json", action="store_true", help="the same as JSON, for programs")

    services = verbs.add_parser("services", help="list services or check one", allow_abbrev=False)
    services.add_argument("--json", action="store_true", help="the same facts as JSON, for programs")
    services.add_argument("--check", metavar="NAME", help="check if a service is correct and its programs exist")

    window = verbs.add_parser("window", help="open or shut the long-jobs window (LONG_WINDOW in card.conf) until its "
                                             "next edge; the owner only", allow_abbrev=False)
    window.add_argument("how", choices=("open", "close"), help="open or close")
    window.add_argument("--who", help="who asks (default: OWNER in card.conf); only the owner may")

    free = verbs.add_parser("free", help="stop every loaded service so that the card is empty (nothing may run, wait or be reserved)", allow_abbrev=False)
    free.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    free.add_argument("--reserve", metavar="DURATION", help="afterwards hold the card for NAME for DURATION: 90s, 45m, 2h")
    free.add_argument("--who", metavar="NAME", help="for whom the card is reserved (default: OWNER in card.conf), with --reserve; or whose word it is, with --not-cleared")
    free.add_argument("--not-cleared", action="store_true",
                      help="where the card could not be cleared after a job of run --free-after: let it be, by the word of --who NAME, which is kept, and let other jobs start again")

    _add_hold(verbs)
    install_release = verbs.add_parser("install-release", help="put a release file from a stick on this machine, or go back to the release before (needs no folder of card's state)", allow_abbrev=False)
    install_release.add_argument("file", nargs="?", metavar="FILE", help="the release file, on the stick")
    install_release.add_argument("--projects", metavar="FOLDER", help="the folder that holds the projects (default: the one card is installed in)")
    install_release.add_argument("--allow-older", action="store_true", help="install a release made before the current one")
    _add_although_held(install_release)
    install_release.add_argument("--dry-run", action="store_true", help="say what would be done; do nothing")
    install_release.add_argument("--onto-the-open-pretend-drive", action="store_true", help="install although a private drive is open: for a test with a pretend drive only, never with a client's")
    install_release.add_argument("--back", metavar="NAME", help="go back to the release installed before the current one of this project, in place of a file")

    return parser


VERBS = {"run": command_run, "status": command_status, "reserve": command_reserve,
         "release": command_release, "wait": command_wait, "log": command_log, "usage": command_usage,
         "stop": command_stop, "stop-after": command_stop_after, "cancel-stop": command_cancel_stop, "look-for-stop": command_look_for_stop,
         "services": command_services, "window": command_window, "free": command_free, "hold": command_hold}


def _check_run_expect(args):
    """Check --expect against --limit for the run verb."""
    if args.expect is None:
        return
    expect_seconds = parse_duration(args.expect)
    if expect_seconds > args.limit:
        raise CardError(
            f"card: --expect {format_duration(expect_seconds)} is longer than --limit "
            f"{format_duration(args.limit)}: give the time the job is expected to take, at most its limit",
            2
        )
    args.expect = expect_seconds


def _check_run_shares(args):
    """--shares NAME counts as --uses NAME, and leaves no room for another service."""
    if args.shares is None:
        return
    others = [name for name in args.uses or [] if name != args.shares]
    if args.free_after:
        raise CardError("card: --free-after is not for a job that shares its service: it would stop the service under the others", 2)
    if others:
        raise CardError(f"card: --shares {args.shares}: a job that shares a service uses that one only: leave out --uses {others[0]}", 2)
    args.uses = [args.shares]


def _check_run(args):
    """Read what `run` was given: the command without its --, the times in seconds, the check's words, the name."""
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if not args.command:
        raise CardError("card: give the command to run after --: "
                        "card run --who NAME --name TEXT --limit DURATION -- COMMAND", 2)
    args.limit = parse_duration(args.limit)
    _check_run_expect(args)
    args.idle_check = parse_check(args.idle_check, args.stoppable)
    args.give_way = parse_give_way(args.give_way)
    _check_run_shares(args)
    if args.name is None:
        raise CardError(f"card: give the job a short name with --name, 1 to {NAME_LONGEST} characters on one "
                        'line, such as "edit-video test": card run --who NAME --name TEXT --limit DURATION -- '
                        "COMMAND", 2)
    check_name(args.name)


def parse(argv):
    """The parsed arguments, with the limit read and the command's -- taken off."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        raise CardError("", 0 if stop.code == 0 else 2) from None
    if args.verb == "run":
        _check_run(args)
    if args.verb == "stop-after":
        args.within = parse_duration(args.within)
        if args.within > 86400:
            raise CardError("card: --within: at most 24h", 2)
    if args.verb == "reserve":
        args.duration = parse_duration(args.duration)
    if args.verb == "free":
        _check_free_reserve(args)
    return args


def _check_free_reserve(args):
    """Check --reserve for the free verb."""
    if args.reserve is None:
        return
    try:
        args.reserve = parse_duration(args.reserve)
    except CardError as error:
        raise CardError(error.message, 2) from None


ROOM = "make room on that disk, then run it again"
DISK_FAULTS = {errno.ENOSPC: ROOM, errno.EDQUOT: ROOM,                      # what is wrong with the disk, and what to do then
               errno.EROFS: "that disk is read-only, as /data/work is after a private drive was open: restart the machine, then run it again",
               errno.EIO: "that disk has a fault, which running it again does not mend: look at what the kernel says of it (sudo dmesg)"}


def _folder_named(args, settles):
    """card's folder, by --dir or CARD_DIR. Where root calls card itself (settles), whom it works as on this queue is settled before anything of it is read."""
    where = args.dir or os.environ.get("CARD_DIR")
    if not where:
        raise CardError("card: no folder: give --dir DIR or set CARD_DIR to the folder that holds card.conf")
    if settles and os.geteuid() == 0:
        return Folder(_real_folder(where, args))
    return Folder(where)


def _real_folder(where, args):
    """As root: the folder that this name leads to, worked out once, asked about and used from then on: whoever can turn a link on the way to it would have root look at one folder and read another."""
    real = os.path.realpath(where)
    if not os.path.isdir(real):          # it ends here: an account could put a folder there before the next look
        raise CardError(f"card: the folder {where} does not exist: make it and put a card.conf in it")
    try:
        if args.verb == "run" and not args.dry_run:
            cardjobs.refuse_root_run(real)
        owner = cardjobs.queue_owner(real)[0]
    except OSError as error:
        raise CardError(f"card: whose the folder {where} is cannot be told ({error.strerror}): root reads nothing of it") from None
    cardowner.settle(real, owner)
    return real


def _went_away(folder, error):
    """The file of the queue's that this error says is not there (any more), None if it tells of something else."""
    name = os.fspath(error.filename) if error.filename and error.errno in (errno.ENOENT, errno.ENOTDIR) else ""
    return name if name.startswith(f"{folder.path}/") else None


def _said_in_words(folder, error, verb):
    """Say what went wrong with the queue's files, a folder that went away or notes that could not be written; the exit code, None where this error tells of something else."""
    gone = _went_away(folder, error)
    if gone:
        words = f"{gone} went away while card was at work ({error.strerror}): look at the queue's folder, then run it again"
    elif error.errno in DISK_FAULTS:
        so = "the plan stands, and its stop may be asked for again" if verb == "cancel-stop" else "what this command did may not be noted"
        words = f"the queue in {folder.path} cannot be written ({error.strerror}): {so}: {DISK_FAULTS[error.errno]}"
    else:
        return None
    if 2 not in GONE:
        print(f"card: {words}", file=sys.stderr)
    return 120


def main(argv, clock=None, own_signals=True):
    """Run card with these arguments; returns the exit code. own_signals: False for a caller that has settled whom it works as, and what a stop does (its state is written whole, or not at all)."""
    clock, folder = clock or Clock(), None
    STOPPED["signal"] = None
    GONE.clear()
    if own_signals:
        cardowner.forget()
    before = {number: signal.signal(number, on_signal) for number in SIGNALS} if own_signals else {}
    if own_signals:
        before.update({number: signal.signal(number, on_hangup) for number in (signal.SIGHUP, signal.SIGTSTP)})
    try:
        args = parse(argv)
        if args.verb == "install-release":
            return command_install_release(args, clock)
        folder = _folder_named(args, own_signals)
        if args.verb in ("reserve", "window") and not args.who:
            args.who = folder.conf["OWNER"]
        return VERBS[args.verb](folder, args, clock)
    except CardError as error:
        if error.message and 2 not in GONE:
            print(error.message, file=sys.stderr)
        return error.code
    except OSError as error:
        code = _said_in_words(folder, error, args.verb) if folder and own_signals else None          # whoever calls card from inside must know that its notes were not written
        if code is None:
            raise
        return code
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
