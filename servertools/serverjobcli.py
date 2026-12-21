"""server-job's command line: its flags and their refusals, the settings and the server, and each verb handed to
serverjob or serverjobwait. PLAN.md, "server-job", says what it does.
"""

import argparse
import os
import pwd
import re
import sys
import time

from servertools import serverjob, serverjobwait, servers

EXIT_CODES = """exit codes:
  0    done (for wait, the run's own exit code)
  2    bad arguments
  124  wait: the run ended by stop, its limit or a signal
  200  the settings file missing or wrong, or several servers and --server names none
  201  the server not in the settings file or not in known_hosts
  202  its key cannot be read
  203  the server does not answer over ssh or not within the time limit
  240  start: a run of that name is going
  241  the read or the change failed on the server
  242  no run of that name
  243  wait: the server restarted while the run went, so its end is not its own"""

USAGE_LINES = [
    ("server-job [--settings FILE] [--server NAME] start --who WHO --name NAME --limit DURATION "
     "[--grace DURATION] [--run-as USER] [--dry-run] -- PROGRAM [ARG...]"),
    "server-job [--settings FILE] [--server NAME] status --who WHO --name NAME [--json]",
    "server-job [--settings FILE] [--server NAME] output --who WHO --name NAME [--lines N | --all]",
    "server-job [--settings FILE] [--server NAME] wait --who WHO --name NAME [--every DURATION]",
    "server-job [--settings FILE] [--server NAME] stop --who WHO --name NAME [--dry-run]",
    "server-job [--settings FILE] [--server NAME] list --who WHO",
    "server-job --here VERB ... (each verb as above, run on this server itself: no ssh, no settings)",
]


def _parse_duration(text):
    match = re.match(r"^(\d+(?:\.\d+)?)([smh])$", text)
    if not match:
        return None
    value = float(match.group(1))
    unit = match.group(2)
    multiplier = {"s": 1, "m": 60, "h": 3600}[unit]
    seconds = value * multiplier
    if seconds <= 0:
        return None
    if seconds == int(seconds):
        return int(seconds)
    return seconds


def _check_name(value, flag):
    if not re.match(r"^[a-z0-9][a-z0-9-]{0,39}$", value):
        print(f"server-job: --{flag} {value}: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit",
              file=sys.stderr)
        return False
    return True


def _check_run_as(value):
    """Check if the run-as user name is valid."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", value):
        print(f"server-job: --run-as {value}: give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter",
              file=sys.stderr)
        return False
    return True


def _check_duration(args, attr, flag, max_val):
    val = getattr(args, attr, None)
    if val is None:
        return True
    secs = _parse_duration(val)
    if secs is None:
        print(f"server-job: --{flag} {val} is not a duration: give one such as 90s, 45m or 2h", file=sys.stderr)
        return False
    if max_val and secs > max_val:
        if flag == "limit":
            msg = f"--limit {val} is over 24h, the longest a run may have"
        else:
            msg = f"--grace {val} is over 10m, the longest a run is given to end"
        print(f"server-job: {msg}", file=sys.stderr)
        return False
    setattr(args, attr + "_secs", secs)
    return True


def _check_lines(args):
    if args.verb != "output" or args.lines is None:
        return True
    if not args.lines.isascii() or not args.lines.isdigit() or int(args.lines) < 1:
        print(f"server-job: --lines {args.lines}: give a whole number of lines, 1 or more", file=sys.stderr)
        return False
    args.lines_val = int(args.lines)
    return True


def _validate_args(args):
    """Validate arguments before reading settings."""
    if hasattr(args, "who") and args.who and not _check_name(args.who, "who"):
        return False
    if hasattr(args, "name") and args.name and not _check_name(args.name, "name"):
        return False

    if args.verb == "start":
        if not args.program:
            print("server-job: start needs the program to run, after --", file=sys.stderr)
            return False
        if not args.limit:
            print("server-job: start needs --limit DURATION", file=sys.stderr)
            return False
        if getattr(args, "run_as", None) is not None and not _check_run_as(args.run_as):
            return False

    if not _check_duration(args, "limit", "limit", 24 * 3600):
        return False
    if not _check_duration(args, "grace", "grace", 10 * 60):
        return False
    if not _check_duration(args, "every", "every", None):
        return False

    return _check_lines(args)


def _add_verb(subparsers, name, with_name=True):
    sub = subparsers.add_parser(name, allow_abbrev=False)
    sub.add_argument("--who", required=True)
    if with_name:
        sub.add_argument("--name", required=True)
    return sub


def build_parser():
    """Build the argument parser for server-job."""
    usage = "\n".join(USAGE_LINES)
    parser = argparse.ArgumentParser(prog="server-job", allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     description="Manage long running jobs on the server.",
                                     epilog=EXIT_CODES, usage=usage)
    parser.add_argument("--settings", metavar="FILE")
    parser.add_argument("--server", metavar="NAME")
    parser.add_argument("--here", action="store_true")
    subparsers = parser.add_subparsers(dest="verb", required=True)
    p_start = _add_verb(subparsers, "start")
    p_start.add_argument("--limit")
    p_start.add_argument("--grace", default="30s")
    p_start.add_argument("--run-as", dest="run_as", default=None)
    p_start.add_argument("--dry-run", action="store_true")
    p_start.add_argument("program", nargs=argparse.REMAINDER)
    p_status = _add_verb(subparsers, "status")
    p_status.add_argument("--json", action="store_true")
    p_output = _add_verb(subparsers, "output")
    group = p_output.add_mutually_exclusive_group()
    group.add_argument("--lines", default="20")
    group.add_argument("--all", action="store_true")
    p_wait = _add_verb(subparsers, "wait")
    p_wait.add_argument("--every", default="30s")
    p_stop = _add_verb(subparsers, "stop")
    p_stop.add_argument("--dry-run", action="store_true")
    _add_verb(subparsers, "list", with_name=False)
    return parser


def _pick_server_name(args, settings):
    server_names = sorted(settings.get("servers", {}))
    if not server_names:
        print("server-job: the settings file has no servers", file=sys.stderr)
        return None, 200
    if len(server_names) > 1:
        if not args.server:
            names_str = ", ".join(server_names)
            print(f"server-job: the settings file has more than one server: name one with --server ({names_str})",
                  file=sys.stderr)
            return None, 200
        return args.server, 0
    return args.server or server_names[0], 0


def get_server(args):
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-job")
    except servers.ServerError as e:
        print(e.message, file=sys.stderr)
        return None, None, None, 200

    target_server, code = _pick_server_name(args, settings)
    if code != 0:
        return None, None, None, code

    try:
        server = servers.check_server(settings, target_server, "server-job")
    except servers.ServerError as e:
        print(e.message, file=sys.stderr)
        if e.code == 120:
            return None, None, None, 200
        elif e.code == 121:
            return None, None, None, 201
        elif e.code == 122:
            return None, None, None, 202
        return None, None, None, e.code

    return settings, target_server, server, 0


def dispatch(args, settings, server, name, sleep):
    """Dispatch the verb to the appropriate module function."""
    who = getattr(args, "who", None)
    job = getattr(args, "name", None)

    if args.verb == "start":
        prog = args.program
        if prog and prog[0] == "--":
            prog = prog[1:]
        return serverjob.start(settings, server, name, who, job, args.limit_secs, args.grace_secs, prog,
                               dry_run=args.dry_run, run_as=args.run_as)
    elif args.verb == "status":
        return serverjob.status(settings, server, name, who, job, as_json=args.json)
    elif args.verb == "output":
        lines = "all" if args.all else args.lines_val
        return serverjob.output(settings, server, name, who, job, lines)
    elif args.verb == "wait":
        return serverjobwait.wait(settings, server, name, who, job, every=args.every_secs,
                                  sleep=sleep or time.sleep)
    elif args.verb == "stop":
        return serverjob.stop(settings, server, name, who, job, dry_run=args.dry_run)
    elif args.verb == "list":
        return serverjob.list_runs(settings, server, name, who)
    return 2


def _handle_here(args, sleep):
    if args.settings is not None or args.server is not None:
        print("server-job: --here runs on this server itself and reads no settings: leave out --settings and --server",
              file=sys.stderr)
        return 2
    user = pwd.getpwuid(os.geteuid()).pw_name
    server = {"here": True, "user": user}
    return dispatch(args, None, server, "this server", sleep)


def main(argv, sleep=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code

    if not _validate_args(args):
        return 2

    if args.here:
        return _handle_here(args, sleep)

    settings, name, server, code = get_server(args)
    if code != 0:
        return code

    return dispatch(args, settings, server, name, sleep)
