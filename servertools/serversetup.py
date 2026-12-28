"""server-setup: take a server from bare to a checked, held, offline-ready model box, in phases, from the Mac.

Phase 1 only reads: `inspect` (the machine's facts), `check` (the card answers, its name, the open kernel module, every
NVIDIA package held) and `baseline` (the fuller record, written on the Mac). Each is one ssh call whose command changes
nothing on the server. PLAN.md, "server-setup", says what it does.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from servertools import (
    serverbox,
    serverdriver,
    serverfacts,
    serverfromfolder,
    serverhold,
    serverlog,
    serverlogchange,
    serveroffline,
    serverplace,
    servers,
    serverupdate,
    serverupdatehere,
    serververbs,
    stops,
)

TIME_LIMIT = 120
OWN_CODES = {120: 200, 121: 201, 122: 202}
EXIT_CODES = """exit codes: server-setup's own:
  0    done (for check, every check passed)
  2    bad arguments
  130  stopped by Ctrl-C or the window closing: what was begun on the server may go on there
  200  the settings file missing or wrong, or several servers and --server names none
  201  the server not in the settings file or not in known_hosts
  202  its key cannot be read
  203  the server does not answer over ssh or not within the time limit
  204  check: a check failed
  205  baseline: the record cannot be written
  206  hold status: the hold is not complete
  207  hold on or off: the change failed, or left the hold not as asked
  208  hold: nothing to hold, or the kernel booted next cannot be read
  209  driver install: the hold is on (hold off first)
  210  driver: ubuntu-drivers could not list the drivers; driver install: no driver to choose, or the one named is not offered or not open
  211  driver: ubuntu-drivers is not on the server
  212  driver install or update: the card is in use
       or update: its restart would cut off a job, a card hold, a reservation or a run of server-job (the message says whether the upgrade was made)
  213  driver install or update: not approved in the dialog
  214  driver install: the install failed, or did not take
       or packages are not set up whole: an earlier upgrade or install failed or was cut off
  215  update: the upgrade failed (the message says whether the hold was put back)
       or nothing to update, but packages are not set up whole: an earlier upgrade failed or was cut off
  216  update: the next kernel's NVIDIA module is not the driver's (not rebooted; the message says whether the hold was put back)
  217  update: the server did not come back within 10 minutes of the reboot
  218  update: back, but not as expected
  184  update --here: refused before anything was changed: the upgrade would leave the kernel booted next without the driver's NVIDIA module
  185  update --here: refused before anything was changed (it needs root, or the read failed)
  219  log status: the command log is not complete
  220  inspect, check, baseline, log or update: the read failed on the server (sudo refused, say)
  221  log on or off: the change failed, or left the log not as asked
  222  log on: a new ssh call did not come through our wrapper (our ssh setting goes again by itself)
  223  log on: not approved in the dialog
""" + serveroffline.EXIT_CODES + "\n" + serverbox.EXIT_CODES


class Refused(Exception):
    """A failure of server-setup's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def add_verbs(subparsers):
    """Add the verbs' subparsers."""
    subparsers.add_parser("inspect", help="print the machine's facts", allow_abbrev=False)
    p_check = subparsers.add_parser("check", help="check the graphics card and driver", allow_abbrev=False)
    p_check.add_argument("--card", metavar="TEXT", help="the expected card name")
    p_base = subparsers.add_parser("baseline", help="record a baseline", allow_abbrev=False)
    p_base.add_argument("--out", metavar="FOLDER", required=True, help="where to write the record")
    p_hold = subparsers.add_parser("hold", help="hold the NVIDIA driver and its kernel, or let them go",
                                   allow_abbrev=False)
    p_hold.add_argument("action", choices=["status", "on", "off"])
    p_hold.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_driver = subparsers.add_parser("driver", help="list the NVIDIA drivers offered, or install one",
                                     allow_abbrev=False)
    p_driver.add_argument("action", choices=["list", "install"])
    p_driver.add_argument("--driver", metavar="NAME", help="the driver to install (default: see --help)")
    p_driver.add_argument("--dry-run", action="store_true", help="say what would be installed, and install nothing")
    p_driver.add_argument("--packages", metavar="FOLDER", help="driver install: a folder of packages on the server (server-setup packages fetch "
                          "made it): the driver comes from it alone, with no network")
    p_update = subparsers.add_parser("update", help="update the server deliberately, and reboot it",
                                     allow_abbrev=False)
    p_update.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_update.add_argument("--here", action="store_true", help="this machine, at its own keyboard, with no network: with --packages FOLDER")
    p_update.add_argument("--packages", metavar="FOLDER", help="update --here: a folder of packages on this machine (server-setup packages fetch "
                          "made it): the upgrade comes from it alone")
    p_log = subparsers.add_parser("log", help="keep a log on the server of what is run, or stop keeping it",
                                  allow_abbrev=False)
    p_log.add_argument("action", choices=["status", "on", "off"])
    p_log.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_log.add_argument("--packages", metavar="FOLDER", help="log on: a folder of packages on the server (server-setup packages fetch made it): "
                       "tlog and auditd come from it alone, with no network")

    serveroffline.add_verbs(subparsers)
    serverbox.add_verbs(subparsers)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-setup",
        usage="server-setup [--settings FILE] [--server NAME] inspect\n"
              "server-setup [--settings FILE] [--server NAME] check [--card TEXT]\n"
              "server-setup [--settings FILE] [--server NAME] baseline --out FOLDER\n"
              "server-setup [--settings FILE] [--server NAME] hold status\n"
              "server-setup [--settings FILE] [--server NAME] hold on|off [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] driver list\n"
              "server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] driver install --packages FOLDER [--driver NAME] [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] update [--dry-run]\n"
              "server-setup update --here --packages FOLDER [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] log on --packages FOLDER [--dry-run]\n"
              + serveroffline.USAGE + "\n" + serverbox.USAGE,
        description=("Set up a server from the Mac: inspect its facts, check its graphics card, record a baseline, "
                     "hold its driver and kernel, install the driver, update it all deliberately, keep a log there of "
                     "what is run, and, for offline tests, block its outgoing connections, watch the names it looks "
                     "up and record what it has."),
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    subparsers = parser.add_subparsers(dest="verb", required=True)
    add_verbs(subparsers)
    return parser


def get_server(args):
    """The settings and the server, checked as after-job checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-setup")
        name = servers.pick_server(settings, args.server, "server-setup", Refused, 200)
        server = servers.check_server(settings, name, "server-setup")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    return settings, name, server


def _last_line(text):
    """The last non-blank line of text, stripped; 'it said nothing' when there is none."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "it said nothing"


def _judge_answer(verb, name, stdout):
    """Judge the ended call's answer; returns the whole answer without its end mark, or raises Refused."""
    answer, why = serverfacts.whole_answer(verb, stdout)
    if why is not None:
        raise Refused(f"server-setup: {name}: {verb}: the read failed on the server: {why}; what it had read is not used.", 220)
    return answer


def run_ssh(settings, server, verb, name):
    """Ask the server over ssh. Returns stdout text, or raises Refused."""
    argv = servers.ssh_argv(settings, server, serverfacts.COMMANDS[verb])
    done = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    if done is None:
        raise Refused(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.", 203)
    if done.returncode == 255:
        raise Refused(f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable "
                      "from here; nothing was read.", 203)
    if done.returncode != 0:
        last = _last_line(done.stderr)
        raise Refused(f"server-setup: {name}: {verb}: the read failed on the server (exit {done.returncode}): "
                      f"{last}; what it had read is not used.", 220)
    return _judge_answer(verb, name, done.stdout)


def do_inspect(settings, server, name):
    """Print the server's answer."""
    output = run_ssh(settings, server, "inspect", name)
    sys.stdout.write(output)
    return 0


def do_check(settings, server, name, card):
    """Check the server's state."""
    output = run_ssh(settings, server, "check", name)
    facts = serverfacts.read_check(output)
    judged = serverfacts.judge(facts, card)

    passed = 0
    total = 0
    for kind, words in judged:
        print(f"server-setup: {name}: {kind}: {words}")
        if kind != "note":
            total += 1
            if kind == "ok":
                passed += 1

    if passed == total:
        print(f"server-setup: {name}: check passed ({passed} of {total})")
        return 0
    else:
        print(f"server-setup: {name}: check failed ({passed} of {total} passed)")
        return 204


def do_baseline(settings, server, name, out_folder, now):
    """Write the baseline record."""
    folder = Path(out_folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise Refused(f"server-setup: {folder} cannot be made: {e.strerror}", 205)
        
    stamp = time.strftime("%Y-%m-%dT%H%MZ", time.gmtime(now()))
    filename = f"baseline-{name}-{stamp}.txt"
    path = folder / filename
    
    if path.exists():
        raise Refused(f"server-setup: {path} is there already: nothing was written over.", 205)
        
    output = run_ssh(settings, server, "baseline", name)
    
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(output)
    except FileExistsError:
        raise Refused(f"server-setup: {path} is there already: nothing was written over.", 205)
    except OSError as e:
        raise Refused(f"server-setup: {path} cannot be written: {e.strerror}", 205)
        
    lines_count = len(output.splitlines())
    print(f"server-setup: {name}: baseline written to {path} ({lines_count} lines)")
    return 0


def do_hold(settings, server, name, action, dry_run):
    """Run hold on the server."""
    return serverhold.hold(settings, server, name, action, dry_run)


def do_driver(settings, server, name, action, driver_name, dry_run, packages=None):
    """Run driver on the server."""
    return serverdriver.driver(settings, server, name, action, driver_name, dry_run, packages)


def do_update(settings, server, name, dry_run):
    """Run update on the server."""
    return serverupdate.update(settings, server, name, dry_run)


def do_log(settings, server, name, action, dry_run, packages=None):
    """Run log on the server."""
    if action == "status":
        return serverlog.status(settings, server, name)
    if action == "on":
        return serverlogchange.log_on(settings, server, name, dry_run, packages)
    return serverlogchange.log_off(settings, server, name, dry_run)


def _wrong_update(args):
    """What is wrong with update's flags, in words; None when they go together."""
    if args.here and args.packages is None:
        return "update --here takes its packages from a folder on this machine: add --packages FOLDER"
    if args.packages is not None and not args.here:
        return "update --packages runs at the machine's own keyboard: add --here there"
    if args.here and (args.server or args.settings):
        return serverbox.NOT_HERE
    return serverfromfolder.wrong_folder(args.packages) if args.here else None


def refuse_early(args):
    """Refuse bad arguments before checking the server. Returns 2 or None."""
    if args.verb == "update" and _wrong_update(args):
        print(f"server-setup: {_wrong_update(args)}", file=sys.stderr)
        return 2
    if args.verb == "hold" and args.action == "status" and args.dry_run:
        print("server-setup: --dry-run is for hold on and hold off", file=sys.stderr)
        return 2
    if args.verb == "driver" and args.action == "list" and (args.driver or args.dry_run):
        print("server-setup: --driver and --dry-run are for driver install", file=sys.stderr)
        return 2
    if args.verb == "driver" and args.packages is not None:
        wrong = "--packages is for driver install" if args.action != "install" else serverfromfolder.wrong_folder(args.packages)
        if wrong:
            print(f"server-setup: {wrong}", file=sys.stderr)
            return 2
    if args.verb == "log" and args.action == "status" and args.dry_run:
        print("server-setup: --dry-run is for log on and log off", file=sys.stderr)
        return 2
    if args.verb == "log" and args.packages is not None:
        wrong = ("--packages is for log on" if args.action != "on" else
                 None if args.packages.startswith("/") else "--packages FOLDER is the folder's path on the server: it begins with /")
        if wrong:
            print(f"server-setup: {wrong}", file=sys.stderr)
            return 2
    return serveroffline.refuse_early(args)


def _run_other_verbs(args, settings, server, name, now):
    """Run the verbs other than the offline kit's."""
    if args.verb == "inspect":
        return do_inspect(settings, server, name)
    if args.verb == "check":
        return do_check(settings, server, name, args.card)
    if args.verb == "baseline":
        return do_baseline(settings, server, name, args.out, now)
    if args.verb == "hold":
        return do_hold(settings, server, name, args.action, args.dry_run)
    if args.verb == "driver":
        return do_driver(settings, server, name, args.action, args.driver, args.dry_run, args.packages)
    if args.verb == "update":
        return do_update(settings, server, name, args.dry_run)
    if args.verb == "log":
        return do_log(settings, server, name, args.action, args.dry_run, args.packages)


def run_command(args, now):
    """Run the chosen verb; returns the exit code."""
    early = refuse_early(args)
    if early is None:
        early = serverbox.run_here(args, now)
    if early is None and args.verb == "update" and args.here:
        early = serverupdatehere.update_here(args.packages, args.dry_run)
    if early is not None:
        return early
    try:
        settings, name, server = get_server(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    with stops.screen_may_go():
        try:
            with stops.ending_in_words():
                return _run_over_ssh(args, settings, server, name, now)
        except KeyboardInterrupt:
            more = "" if serververbs.only_reads(args) else (f": what was begun on the server may go on there: do not restart it before you have run {serververbs.called(args)} "
                                                            "again and it has ended well")
            print(f"server-setup: stopped by hand{more}", file=sys.stderr)
            return 130


def _run_over_ssh(args, settings, server, name, now):
    """Hand the verb to its module; the exit code."""
    try:
        refused = serververbs.refused_under_layer(args, serverplace.Place(name, settings, server))
        if refused is not None:
            return refused
        if args.verb in serveroffline.VERBS:
            return serveroffline.run(args, settings, server, name)
        if args.verb in serverbox.VERBS:
            return serverbox.run(args, settings, server, name)
        return _run_other_verbs(args, settings, server, name, now)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    except servers.SshNotStarted as failed:          # a call that comes after a change tells of it where it is made: here nothing was changed yet
        print(f"server-setup: {name}: {serververbs.called(args)}: {failed}: nothing was changed on the server", file=sys.stderr)
        return 203


def main(argv, now=None):
    """Run server-setup with these arguments; returns the exit code."""
    if now is None:
        now = time.time
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    return run_command(args, now)
