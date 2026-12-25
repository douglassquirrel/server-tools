"""server-boot's command line: its flags and their refusals, and each verb handed to serverboot. PLAN.md, Settled 155, says what it does."""
import argparse
import re
import sys

from servertools import serverboot, serverbootmount

WHO = r"[a-z0-9][a-z0-9-]{0,39}"
KEY_VALUE = r"[A-Za-z_][A-Za-z0-9_]*=.*"
NOT_IN_A_PATH = "$%\\\"'"
LONGEST_WAIT = 10 * 60


GROUP_NAME = r"[a-z][a-z0-9_-]*"


PATH_PATTERN = r"/[A-Za-z0-9_+-][A-Za-z0-9_.+/-]*"

EXIT_CODES = """exit codes:
  0    done (for status: it runs, and starts with the machine)
  2    bad arguments
  247  add, stop, start, restart, remove: refused: nothing was changed
  248  the change or the read failed, as it says
  249  no program of that name
  250  it is not running, or does not start with the machine"""

USAGE_LINES = [
    "server-boot --here add --who WHO --name NAME --user USER [--folder DIR] [--env KEY=VALUE]... [--stop-wait TIME] [--sandbox SET] [--log-group GROUP] [--only-if-exists PATH] [--not-if-exists PATH] [--dry-run] -- PROGRAM [ARG...]",
    "server-boot --here list [--who WHO]",
    "server-boot --here status --who WHO --name NAME",
    "server-boot --here stop|start|restart --who WHO --name NAME",
    "server-boot --here log --who WHO --name NAME [--lines N]",
    "server-boot --here remove --who WHO --name NAME [--dry-run]",
    "server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER [--group GROUP] [--dry-run]",
    "server-boot --here mount remove --path /run/NAME [--dry-run]",
    "server-boot --here mount status --path /run/NAME",
    "server-boot --here mount list",
]


def _refuse(words):
    """Say why the arguments are refused; gives False."""
    print(f"server-boot: {words}", file=sys.stderr)
    return False


def _has_control(text):
    """Whether a character of the text is a control character."""
    return any(ord(char) < 32 or ord(char) == 127 for char in text)


def _check_name(value, flag):
    """Refuse a --who or --name that is no plain name."""
    if re.fullmatch(WHO, value):
        return True
    return _refuse(f"--{flag} {value}: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit")


def _parse_duration(text):
    """Seconds in a duration such as 90s, 45m or 2h; None if it is not one."""
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([smh])", text)
    return float(match.group(1)) * {"s": 1, "m": 60, "h": 3600}[match.group(2)] if match else None


def _check_stop_wait(args):
    """Refuse a --stop-wait that is no duration, too long or not whole; keep its seconds."""
    given = args.stop_wait
    seconds = _parse_duration(given)
    if seconds is None:
        return _refuse(f"--stop-wait {given} is not a duration: give one such as 90s, 45m or 2h")
    if seconds > LONGEST_WAIT:
        return _refuse(f"--stop-wait {given} is over 10m, the longest a program is given to end")
    if seconds < 1 or not seconds.is_integer():
        return _refuse(f"--stop-wait {given}: give a whole number of seconds, 1 or more")
    args.stop_wait_seconds = int(seconds)
    return True


def _check_folder(args):
    """Refuse a --folder that is no whole path."""
    if args.folder is None or args.folder.startswith("/") and not _has_control(args.folder):
        return True
    return _refuse(f"--folder {args.folder}: give a whole path, with no control character in it")


def _check_env(args):
    """Refuse an --env that is not KEY=VALUE."""
    for item in args.env:
        if not re.fullmatch(KEY_VALUE, item, re.DOTALL):
            return _refuse(f"--env {item}: give KEY=VALUE, the key of letters, digits and _, not beginning with a digit")
    return True


def _check_log_group(args):
    """Refuse a --log-group that is no group name."""
    if args.log_group is None:
        return True
    if re.fullmatch(GROUP_NAME, args.log_group):
        return True
    return _refuse(f"--log-group {args.log_group}: give a group name (a-z, 0-9, _ and -)")


def _check_condition(flag, value):
    """Refuse an --only-if-exists or --not-if-exists that is not a whole plain path."""
    if value is None:
        return True
    if not re.fullmatch(PATH_PATTERN, value) or "//" in value or ".." in value.split("/") or value.endswith("/"):
        return _refuse(f"{flag} {value}: give a whole path of plain characters (letters, digits, _ . + - and /), such as /run/miao/open")
    return True


def _check_program(args):
    """Refuse a program that is missing, or whose path is not whole or could be read as more than a path."""
    if not args.program:
        return _refuse("add needs the program to run, after --")
    path = args.program[0]
    if not path.startswith("/"):
        return _refuse(f"the program {path}: give its whole path, such as /usr/bin/python3")
    if _has_control(path) or any(char in NOT_IN_A_PATH for char in path):
        return _refuse(f"the program {path}: its path may hold no $, % or \\, no quote and no control character")
    return True


def _check_lines(args):
    """Refuse a --lines that is no whole number; keep the number."""
    if not args.lines.isascii() or not args.lines.isdigit() or int(args.lines) < 1:
        return _refuse(f"--lines {args.lines}: give a whole number of lines, 1 or more")
    args.lines_number = int(args.lines)
    return True


def _handle_mount(args):
    """Handle mount verbs: check flags and call serverbootmount."""
    verb = args.mount_verb
    if verb == "add":
        if not (_check_mount_path(args.path) and _check_mount_size(args.size) 
                and _check_mount_mode(args.mode) and _check_mount_owner(args.owner) and _check_mount_group(args.group)):
            return 2
        if args.group is not None:
            return serverbootmount.add(args.path, args.size, args.mode, args.owner, args.dry_run, group=args.group)
        return serverbootmount.add(args.path, args.size, args.mode, args.owner, args.dry_run)
    if verb == "remove":
        if not _check_mount_path(args.path):
            return 2
        return serverbootmount.remove(args.path, args.dry_run)
    if verb == "status":
        if not _check_mount_path(args.path):
            return 2
        return serverbootmount.status(args.path)
    if verb == "list":
        return serverbootmount.list_all()
    return 2


def _check_mount_owner(owner):
    """Check that owner is a valid user name."""
    if re.fullmatch(r"[a-z0-9_-]+", owner):
        return True
    return _refuse(f"--owner {owner}: give a user name (a-z, 0-9, _ and -)")


def _check_mount_group(group):
    """Refuse a --group that is no plain group name."""
    if group is None or re.fullmatch(r"[a-z][a-z0-9_-]*", group):
        return True
    return _refuse(f"--group {group}: give a group name (a-z, 0-9, _ and -)")


def _check_mount_mode(mode):
    """Check that mode is four octal digits."""
    if re.fullmatch(r"[0-7]{4}", mode):
        return True
    return _refuse(f"--mode {mode}: give four octal digits, such as 0700")


def _check_mount_size(size):
    """Check that size is a positive integer followed by M or G."""
    if re.fullmatch(r"[1-9][0-9]*[MG]", size):
        return True
    return _refuse(f"--size {size}: give a size such as 512M or 4G (a whole number, then M or G)")


def _check_mount_path(path):
    """Check that path matches /run/[a-z0-9_]+."""
    if re.fullmatch(r"/run/[a-z0-9_]+", path):
        return True
    return _refuse(f"--path {path}: give /run/NAME, NAME of a-z, 0-9 and _")


def _add_verb(subparsers, verb, words):
    """A subparser with --who and --name."""
    parser = subparsers.add_parser(verb, allow_abbrev=False, help=words)
    parser.add_argument("--who", required=True, help="the project whose program it is")
    parser.add_argument("--name", required=True, help="the program's name")
    return parser


def _add_add(subparsers):
    """The flags of add."""
    parser = _add_verb(subparsers, "add", "keep a program running from the machine's start, and start it")
    parser.add_argument("--user", required=True, help="the user it runs as")
    parser.add_argument("--folder", metavar="DIR", help="the folder it runs in (default /data/work/WHO)")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE", help="a variable for it; may be given again; no secret")
    parser.add_argument("--stop-wait", default=f"{serverboot.STOP_WAIT}s", metavar="TIME", help=f"how long it is given to end, before it is killed (default {serverboot.STOP_WAIT}s)")
    parser.add_argument("--sandbox", metavar="SET", default=None, help="the sandbox the program runs in, a set of /etc/card-sandbox/SET.conf; its output goes to the memory disk")
    parser.add_argument("--log-group", metavar="GROUP", default=None, help="the group that may read its logs: its folder boot gets this group and the mode 2750, and the unit a umask of 0027")
    parser.add_argument("--only-if-exists", metavar="PATH", default=None, help="a whole path: it starts only while that file is there")
    parser.add_argument("--not-if-exists", metavar="PATH", default=None, help="a whole path: it does not start while that file is there")
    parser.add_argument("--dry-run", action="store_true", help="show the unit, and change nothing")
    parser.add_argument("program", nargs=argparse.REMAINDER, help="-- and the program's whole path, with its arguments")


def _add_mount(subparsers):
    """The mount subparser with its own verbs."""
    mount_parser = subparsers.add_parser("mount", allow_abbrev=False, help="manage memory disks")
    mount_subparsers = mount_parser.add_subparsers(dest="mount_verb", required=True)

    p_add = mount_subparsers.add_parser("add", allow_abbrev=False, help="add a memory disk")
    p_add.add_argument("--path", required=True, help="/run/NAME")
    p_add.add_argument("--size", required=True, help="e.g. 512M or 4G")
    p_add.add_argument("--mode", required=True, help="four octal digits, e.g. 0700")
    p_add.add_argument("--owner", required=True, help="user name")
    p_add.add_argument("--group", metavar="GROUP", default=None, help="the group of the memory disk, with a mode such as 2750 for a group that may read it")
    p_add.add_argument("--dry-run", action="store_true", help="show what would be done")

    p_remove = mount_subparsers.add_parser("remove", allow_abbrev=False, help="remove a memory disk")
    p_remove.add_argument("--path", required=True, help="/run/NAME")
    p_remove.add_argument("--dry-run", action="store_true", help="say what would be taken away")

    p_status = mount_subparsers.add_parser("status", allow_abbrev=False, help="show status of a memory disk")
    p_status.add_argument("--path", required=True, help="/run/NAME")

    mount_subparsers.add_parser("list", allow_abbrev=False, help="list all memory disks")


def build_parser():
    """The parser of the whole command line."""
    parser = argparse.ArgumentParser(prog="server-boot", allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     description="Keep a program running from this machine's start, as a systemd unit.",
                                     epilog=EXIT_CODES, usage="\n".join(USAGE_LINES))
    parser.add_argument("--here", action="store_true", help="this machine (always to be given)")
    subparsers = parser.add_subparsers(dest="verb", required=True)
    _add_add(subparsers)
    subparsers.add_parser("list", allow_abbrev=False, help="each program, and how it is").add_argument("--who", help="only this project's")
    _add_verb(subparsers, "status", "how a program is, and whether it starts with the machine")
    _add_verb(subparsers, "stop", "stop it, until the machine's next start, or the verb start")
    _add_verb(subparsers, "start", "start it again")
    _add_verb(subparsers, "restart", "start it anew, after a release, say")
    _add_verb(subparsers, "log", "the end of its output").add_argument("--lines", default="20", metavar="N", help="how many lines (default 20)")
    _add_verb(subparsers, "remove", "stop it for good; its output is kept").add_argument(
        "--dry-run", action="store_true", help="say what would be taken away, and change nothing")
    _add_mount(subparsers)
    return parser


def _are_right(args):
    """Whether the arguments can be used; what is wrong is said."""
    if getattr(args, "verb", None) == "mount":
        return True
    who = getattr(args, "who", None)
    name = getattr(args, "name", None)
    if who is not None and not _check_name(who, "who"):
        return False
    if args.verb != "list" and not _check_name(name, "name"):
        return False
    if args.verb == "add":
        if not _check_folder(args) or not _check_env(args) or not _check_stop_wait(args) or not _check_program(args):
            return False
        if args.sandbox is not None and not _check_name(args.sandbox, "sandbox"):
            return False
        if args.only_if_exists is not None and args.not_if_exists is not None:
            return _refuse("--only-if-exists and --not-if-exists: give one of them, not both")
        if not _check_log_group(args) or not _check_condition("--only-if-exists", args.only_if_exists) \
                or not _check_condition("--not-if-exists", args.not_if_exists):
            return False
    return args.verb != "log" or _check_lines(args)


def _hand_over(args):
    """Call the function of serverboot for the verb; its exit code."""
    if args.verb == "mount":
        return _handle_mount(args)
    if args.verb == "add":
        folder = args.folder or f"/data/work/{args.who}"
        program = serverboot.Program(args.who, args.name, args.user, folder, args.env, args.stop_wait_seconds, args.program, args.sandbox,
                                     log_group=args.log_group, only_if=args.only_if_exists, not_if=args.not_if_exists)
        return serverboot.add(program, args.dry_run)
    if args.verb == "list":
        return serverboot.list_all(args.who)
    if args.verb == "log":
        return serverboot.log(args.who, args.name, args.lines_number)
    if args.verb == "remove":
        return serverboot.remove(args.who, args.name, args.dry_run)
    return getattr(serverboot, args.verb)(args.who, args.name)


def main(argv):
    """Check the arguments, then hand the verb to serverboot; the exit code."""
    try:
        "\0".join(argv).encode("utf-8")
    except UnicodeEncodeError:
        print("server-boot: an argument is not text (UTF-8)", file=sys.stderr)
        return 2
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as end:
        return end.code
    if not args.here:
        print("server-boot: it runs at the machine itself: give --here there, before the verb", file=sys.stderr)
        return 2
    if args.verb == "add" and args.program[:1] == ["--"]:
        args.program = args.program[1:]
    return _hand_over(args) if _are_right(args) else 2
