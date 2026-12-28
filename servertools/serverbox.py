"""The verbs of server-setup that make a new machine ready, accept it and close its network: their flags, refusals and exit codes, handed
to the modules that do each. PLAN.md, Settled 147, says what they do.
"""
import re
import sys

from servertools import (
    serveraccept,
    serveraccount,
    serverburnin,
    serverfirstboot,
    serverfolderlinks,
    serverlogfolders,
    serverlogstatus,
    servernetworkoff,
    servernetworkreopen,
    servernetworkstatus,
    servernotraces,
    serverpackages,
    serverreadonly,
    serverstick,
    serververbs,
)
from servertools.cardbase import CardError, not_a_duration, parse_duration
from servertools.serverplace import Place

VERBS = ("first-boot", "accept", "network", "stick", "packages", "read-only", "folder-links", "log-folders", "no-traces",
         "service-account")
NOT_HERE = "--here is this machine: it takes no --server and no --settings"
DEVICE = re.compile(r"/dev/[A-Za-z0-9]+")

USAGE = ("server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--packages FOLDER] [--dry-run]\n"
         "server-setup [--settings FILE] [--server NAME] accept [--here] [--expect FILE] [--out FOLDER]\n"
         "server-setup accept --here --burn-in memory|disks|card|all [--time TIME] [--scratch FOLDER]...\n"
         "             [--blank-disk DEVICE]... [--read-disk DEVICE]... [--card-load COMMAND --card-load-as ACCOUNT]\n"
         "             [--programs FOLDER] [--out FOLDER] [--dry-run]\n"
         "server-setup [--settings FILE] [--server NAME] network status [--here]\n"
         "server-setup [--settings FILE] [--server NAME] network open --days N [--here]\n"
         "server-setup network off --here [--dry-run]\n"
         "server-setup network reopen --here [--dry-run]\n"
         "server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]\n"
         "server-setup stick check --to FOLDER\n"
         "server-setup packages fetch --out FOLDER --release NAME [--arch ARCH] (--package NAME | --installed FILE)... [--dry-run]\n"
         "server-setup packages check --packages FOLDER\n"
         "server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]\n"
         "server-setup read-only status --here\n"
         "server-setup read-only off --here [--dry-run]\n"
         "server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]\n"
         "server-setup log-folders --here [--log-group GROUP] [--dry-run] [--work-on-the-system-disk]\n"
         "server-setup log-folders status --here\n"
         "server-setup no-traces on|off --here [--dry-run]\n"
         "server-setup no-traces status --here\n"
         "server-setup service-account --here --user NAME --log-group NAME --login NAME --card PATH [--read-journal] [--any-command] [--home FOLDER] [--dry-run]")

EXIT_CODES = (
    "  231  first-boot: the hold is on (server-setup update is for later)\n"
    "  232  first-boot: the read or the change failed on the server, or did not take, or packages are not set up whole\n"
    "  233  first-boot: not approved in the dialog\n"
    "  234  accept: a check was not ok, or the read failed\n"
    "  235  accept: the expected values cannot be read, or the report cannot be written\n"
    "  236  accept --burn-in: something was not ok, or it was stopped by hand\n"
    "  237  accept --burn-in: refused before anything was started, or its report cannot be written\n"
    "  238  network off or reopen: refused or not confirmed: nothing was changed\n"
    "  239  network off: something is still open, or what keeps it closed cannot be written; network reopen: it went part way, run it again\n"
    "  240  network status: something is open, or the read failed\n"
    "  241  network open: its record cannot be written\n"
    "  242  stick fill: refused, or the drive cannot be written: what was there is as it was\n"
    "  243  stick check: the files are not as listed, or the list cannot be read\n"
    "  186  packages fetch: refused: nothing was downloaded, and the folder is as it was\n"
    "  187  packages fetch: the download or the writing failed: no finished folder was left\n"
    "  188  packages check, or --packages FOLDER: the folder of packages is not as listed, or cannot be checked\n"
    "  189  --packages FOLDER: a package wanted is not in the folder, or something it needs is not\n"
    "  244  read-only on or off: refused: nothing was changed; update, driver install, first-boot, log on or log off: refused while the system disk is read-only\n"
    "       and so hold on or off, network open, log-folders, folder-links and service-account\n"
    "  245  read-only on or off: the change failed, and was taken back; or the real system disk is still open: restart\n"
    "  246  read-only status: the system disk is not read-only, now or at the next start, or the layer in memory is nearly full, or the read failed\n"
    "  247  folder-links: refused: nothing was changed\n"
    "  248  folder-links: a folder or a link could not be made, as it says\n"
    "  249  log-folders: refused: nothing was changed\n"
    "  250  log-folders: the change failed, as it says: what was done before it is kept; run it again\n"
    "  251  log-folders status: the log is not kept on /data/work as it should be, or it could not be read\n"
    "  252  no-traces on or off: refused: nothing was changed\n"
    "  253  no-traces on or off: it went part way, as it says: run it again\n"
    "  254  no-traces status: something could still reach the disk, now or after the next start, or the read failed\n"
    "  229  service-account: refused: nothing was changed\n"
    "  230  service-account: it went part way, as it says: what was made before is kept; run it again"
)


def _add_burn_in_flags(parser):
    parser.add_argument("--burn-in", metavar="PART", choices=["memory", "disks", "card", "all"],
                        help="the long tests under load: memory (4h), disks (1h each), card (1h), or all at once (1h)")
    parser.add_argument("--time", metavar="TIME", help="how long instead, such as 10m or 2h")
    parser.add_argument("--scratch", metavar="FOLDER", action="append", default=[],
                        help="test the disk this folder is on, with a scratch file removed afterwards")
    parser.add_argument("--blank-disk", metavar="DEVICE", action="append", default=[],
                        help="test a whole blank disk by writing over it, once its name is typed")
    parser.add_argument("--read-disk", metavar="DEVICE", action="append", default=[], help="test a whole disk by reading it only")
    parser.add_argument("--card-load", metavar="COMMAND", help="a program that keeps the card busy until it is stopped")
    parser.add_argument("--card-load-as", metavar="ACCOUNT", help="whom that program runs as, always to be named, and never root")
    parser.add_argument("--programs", metavar="FOLDER",
                        help="a folder of Ubuntu packages (.deb) to take missing programs from, without installing them")


def _add_stick_flags(parser):
    parser.add_argument("action", choices=["fill", "check"])
    parser.add_argument("--to", metavar="FOLDER", required=True, help="the drive's top folder; only its folder server-tools is written")
    parser.add_argument("--expect", metavar="FILE", help="the values expected of the machine, put beside the tools")
    parser.add_argument("--programs", metavar="FOLDER", help="a folder of Ubuntu packages (.deb) for the burn-in, put beside the tools")
    parser.add_argument("--commit", metavar="REF", help="the commit to take, in place of the newest")
    parser.add_argument("--dry-run", action="store_true", help="say what would be written, and write nothing")


def _add_packages_flags(parser):
    parser.add_argument("action", choices=["fetch", "check"])
    parser.add_argument("--packages", metavar="FOLDER", help="check: the folder of packages, with its SHA256SUMS")
    parser.add_argument("--out", metavar="FOLDER", help="fetch: the folder to make; not there yet, or empty")
    parser.add_argument("--release", metavar="NAME", help="fetch: the Ubuntu release the packages are for, such as resolute")
    parser.add_argument("--arch", metavar="ARCH", help="fetch: the architecture they are for (amd64 unless given)")
    parser.add_argument("--package", metavar="NAME", action="append", default=[], help="fetch: a package to fetch, with all it depends on")
    parser.add_argument("--installed", metavar="FILE", action="append", default=[],
                        help="fetch: a list of packages, a name a line, each fetched with all it depends on")
    parser.add_argument("--dry-run", action="store_true", help="fetch: ask apt what would be downloaded, and download nothing")


def _add_read_only_flags(parser):
    parser.add_argument("action", choices=["on", "status", "off"])
    parser.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    parser.add_argument("--network-open", action="store_true", help="put it on although the network is not closed yet")
    parser.add_argument("--work-on-the-system-disk", action="store_true", help="put it on although /data/work is not a disk of its own")
    parser.add_argument("--dry-run", action="store_true", help="say what would be changed, and change nothing")


def _add_folder_links_flags(parser):
    parser.add_argument("pairs", nargs="+", metavar="FROM=TO")
    parser.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    parser.add_argument("--dry-run", action="store_true", help="say what would be made, and make nothing")
    parser.add_argument("--work-on-the-system-disk", action="store_true", help="go on although /data/work is not a disk of its own")


def _add_log_folders_flags(parser):
    """Add the flags for log-folders."""
    parser.add_argument("action", nargs="?", choices=["status"],
                        help="status: say whether the log is kept as it should be, and change nothing")
    parser.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    parser.add_argument("--log-group", metavar="GROUP", default=None,
                        help="the group that may read the command log (auditd's log_group); it must be on the machine")
    parser.add_argument("--dry-run", action="store_true", help="say what would be done, and change nothing")
    parser.add_argument("--work-on-the-system-disk", action="store_true", help="go on although /data/work is not a disk of its own")


def _add_service_account_flags(parser):
    parser.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    parser.add_argument("--user", metavar="NAME", required=True, help="the service account to make (a system account, no sign-in)")
    parser.add_argument("--log-group", metavar="NAME", required=True, help="the group that may read the service's logs")
    parser.add_argument("--login", metavar="NAME", required=True, help="the login that may run card as the account, and read the logs")
    parser.add_argument("--card", metavar="PATH", required=True, help="the whole path of the card program on this machine")
    parser.add_argument("--read-journal", action="store_true", help="also put the login in the group systemd-journal, which reads the journal")
    parser.add_argument("--any-command", action="store_true", help="the login may run any command as the account, not only card (the rule says ALL; --card is still given and checked)")
    parser.add_argument("--home", metavar="FOLDER", default=None, help="the account's home: a folder made root's and not writable by the account, so that a program run as the account finds its settings there (default: no home, /nonexistent)")
    parser.add_argument("--dry-run", action="store_true", help="say what would be done, and change nothing")


def _add_no_traces_flags(parser):
    parser.add_argument("action", choices=["on", "status", "off"])
    parser.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    parser.add_argument("--dry-run", action="store_true", help="say what would be changed, and change nothing")


def add_verbs(subparsers):
    """Add these verbs' subparsers."""
    p_first = subparsers.add_parser("first-boot", allow_abbrev=False,
                                    help="make a fresh server ready: upgraded, no automatic updates, no snapd")
    p_first.add_argument("--package", metavar="NAME", action="append", default=[], help="a package to install too")
    p_first.add_argument("--packages", metavar="FOLDER", help="a folder of packages on the server (server-setup packages fetch made it): the "
                         "upgrade, the packages and ufw come from it alone, with no network")
    p_first.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_accept = subparsers.add_parser("accept", allow_abbrev=False, help="compare a new machine with what is expected of it, or test it under load")
    p_accept.add_argument("--here", action="store_true", help="this machine, not a server over ssh")
    p_accept.add_argument("--expect", metavar="FILE", help="the values expected of this machine")
    _add_burn_in_flags(p_accept)
    p_accept.add_argument("--out", metavar="FOLDER", help="write the report there too, in a file of its own")
    p_accept.add_argument("--dry-run", action="store_true", help="say what would be run, and run none of it")
    p_network = subparsers.add_parser("network", allow_abbrev=False, help="close a machine's network at the end of its set-up, or open it again")
    p_network.add_argument("action", choices=["open", "status", "off", "reopen"])
    p_network.add_argument("--days", metavar="N", help="in how many days the set-up must be done, 1 to 365; on a window that is open already "
                           "it moves the limit")
    p_network.add_argument("--here", action="store_true", help="this machine, at its own keyboard")
    p_network.add_argument("--dry-run", action="store_true", help="say what would be closed, and close nothing")
    p_stick = subparsers.add_parser("stick", allow_abbrev=False, help="put our tools on a drive for a machine with no network, or check them there")
    _add_stick_flags(p_stick)
    p_packages = subparsers.add_parser("packages", allow_abbrev=False,
                                       help="make a folder of Ubuntu packages for a machine with no network, or check one")
    _add_packages_flags(p_packages)
    p_readonly = subparsers.add_parser("read-only", allow_abbrev=False, help="make a machine's system disk read-only at every start, with a layer in memory over it")
    _add_read_only_flags(p_readonly)
    p_folder_links = subparsers.add_parser("folder-links", allow_abbrev=False, help="make folders on /data/work and links to them, so that what programs write there is kept")
    _add_folder_links_flags(p_folder_links)
    p_log_folders = subparsers.add_parser("log-folders", allow_abbrev=False, help="keep the command log and the journal on /data/work, so that they last through a restart under the read-only root")
    _add_log_folders_flags(p_log_folders)
    p_no_traces = subparsers.add_parser("no-traces", allow_abbrev=False, help="keep what is in memory off the disk: no swap, sleep, core dumps or shell history")
    _add_no_traces_flags(p_no_traces)
    p_account = subparsers.add_parser("service-account", allow_abbrev=False, help="make the service account, the group that reads its logs, and "
                                      "the sudoers rule that lets one login run card as the account")
    _add_service_account_flags(p_account)


def _wrong_disks(args):
    """What is wrong with the disks named, in words; None if nothing."""
    part, disks = args.burn_in, args.scratch + args.blank_disk + args.read_disk
    if part not in ("disks", "all"):
        return "--scratch, --blank-disk and --read-disk are for --burn-in disks and all" if disks else None
    if not disks:
        return (f"--burn-in {part} needs the disks: --scratch FOLDER (a folder on a disk in use), --blank-disk DEVICE (written over) or "
                "--read-disk DEVICE (only read)")
    for flag, devices in (("--blank-disk", args.blank_disk), ("--read-disk", args.read_disk)):
        for device in devices:
            if not DEVICE.fullmatch(device):
                return f"{flag}: '{device}' is not a disk's path such as /dev/nvme1n1"
    twice = next((disk for disk in disks if disks.count(disk) > 1), None)
    return f"{twice} is named twice" if twice else None


def _wrong_burn_in(args):
    """What is wrong with the burn-in's flags, in words; None if nothing. Reads --time into seconds."""
    if not args.here:
        return "--burn-in runs at the machine itself: add --here (from another machine, start it there with server-job)"
    if args.server or args.settings:
        return NOT_HERE
    wrong = _wrong_disks(args)
    if wrong:
        return wrong
    if args.burn_in not in ("card", "all"):
        if args.card_load is not None:
            return "--card-load is for --burn-in card and all"
        if args.card_load_as is not None:
            return "--card-load-as is for --burn-in card and all"
    elif not (args.card_load or "").strip():
        return f"--burn-in {args.burn_in} needs --card-load COMMAND: a program that keeps the card busy"
    elif args.card_load_as is None:
        return "--card-load needs --card-load-as ACCOUNT: whom the program runs as, one that may use the card, such as the one whose program it is"
    if args.time is not None:
        try:
            args.time = parse_duration(args.time)
        except CardError:
            return f"--time: {not_a_duration(args.time)}"
    return None


def _wrong_accept(args):
    """What is wrong with accept's flags, in words; None if nothing."""
    if args.burn_in:
        if args.expect:
            return "--expect is for accept without --burn-in"
        return _wrong_burn_in(args)
    for flag in ("--time", "--scratch", "--blank-disk", "--read-disk", "--card-load", "--card-load-as", "--programs", "--dry-run"):
        attr = flag[2:].replace("-", "_")
        if getattr(args, attr) not in (None, [], False):
            return f"{flag} is for --burn-in"
    if args.here and (args.server or args.settings):
        return NOT_HERE
    return None


def _wrong_network(args):
    """What is wrong with network's flags, in words; None if nothing."""
    if args.days and args.action != "open":
        return "--days is for network open"
    if args.dry_run and args.action not in ("off", "reopen"):
        return "--dry-run is for network off and network reopen"
    if args.action in ("off", "reopen") and not args.here:
        return f"network {args.action} runs at the machine's own keyboard: add --here there"
    if args.here and (args.server or args.settings):
        return NOT_HERE
    if args.action == "open":
        if not args.days:
            return "network open needs --days N: in how many days the set-up must be done"
        if not re.fullmatch(r"[0-9]+", str(args.days)) or not 1 <= int(args.days) <= 365:
            return f"--days: '{args.days}' is not a whole number of days from 1 to 365"
    return None


def _wrong_stick(args):
    """What is wrong with stick's flags, in words; None if nothing."""
    if args.server or args.settings:
        return "stick works on a drive at this machine: it takes no --server and no --settings"
    if args.action == "check":
        for flag in ("--expect", "--programs", "--commit", "--dry-run"):
            attr = flag[2:].replace("-", "_")
            if getattr(args, attr) not in (None, False):
                return f"{flag} is for stick fill"
    return None


def _wrong_packages(args):
    """What is wrong with packages' flags, in words; None if nothing."""
    if args.server or args.settings:
        return f"packages {args.action} works on a folder at this machine: it takes no --server and no --settings"
    if args.action == "check":
        for flag in ("--out", "--release", "--arch", "--package", "--installed", "--dry-run"):
            if getattr(args, flag[2:].replace("-", "_")) not in (None, False, []):
                return f"{flag} is for packages fetch"
        return None if args.packages else "packages check needs --packages FOLDER"
    if args.packages:
        return "--packages is for packages check: fetch fills the folder --out names"
    if not (args.out and args.release and (args.package or args.installed)):
        return "packages fetch needs --out FOLDER, --release NAME and at least one --package NAME or --installed FILE"
    return None


def _wrong_read_only(args):
    """What is wrong with read-only's flags, in words; None if nothing."""
    if not args.here:
        return "read-only runs at the machine itself: add --here there"
    if args.server or args.settings:
        return NOT_HERE
    if args.network_open and args.action != "on":
        return "--network-open is for read-only on"
    if args.dry_run and args.action == "status":
        return "--dry-run is for read-only on and off"
    if args.work_on_the_system_disk and args.action != "on":
        return "--work-on-the-system-disk is for read-only on"
    return None


def _wrong_service_account(args):
    """What is wrong with service-account's flags, in words; None if nothing."""
    if not args.here:
        return "service-account runs at the machine itself: add --here there"
    if args.server or args.settings:
        return NOT_HERE
    return None


def _wrong_folder_links(args):
    """What is wrong with folder-links' flags, in words; None if nothing."""
    if not args.here:
        return "folder-links runs at the machine itself: add --here there"
    if args.server or args.settings:
        return NOT_HERE
    return None


def _wrong_log_folders(args):
    """What is wrong with log-folders' flags, in words; None if nothing."""
    if not args.here:
        return "log-folders runs at the machine itself: add --here there"
    if args.server or args.settings:
        return NOT_HERE
    if args.action == "status":
        if args.dry_run:
            return "--dry-run is not for log-folders status"
        if args.work_on_the_system_disk:
            return "--work-on-the-system-disk is not for log-folders status"
        if args.log_group:
            return "--log-group is for log-folders, not for its status"
    if args.log_group is not None and not re.fullmatch(r"[a-z][a-z0-9_-]*", args.log_group):
        return f"--log-group {args.log_group}: give a group name (a-z, 0-9, _ and -)"
    return None


def _wrong_no_traces(args):
    """What is wrong with no-traces' flags, in words; None if nothing."""
    if not args.here:
        return "no-traces runs at the machine itself: add --here there"
    if args.server or args.settings:
        return NOT_HERE
    if args.dry_run and args.action == "status":
        return "--dry-run is for no-traces on and off"
    return None


def run_here(args, now):
    """Run a verb that needs no settings file, or refuse its flags; the exit code, or None for any other verb."""
    if args.verb == "first-boot" or args.verb not in VERBS:
        return None
    checkers = {"accept": _wrong_accept, "network": _wrong_network, "stick": _wrong_stick, "packages": _wrong_packages,
                "read-only": _wrong_read_only,
                "folder-links": _wrong_folder_links, "log-folders": _wrong_log_folders, "no-traces": _wrong_no_traces,
                "service-account": _wrong_service_account}
    checker = checkers.get(args.verb)
    if checker:
        wrong = checker(args)
        if wrong:
            print(f"server-setup: {wrong}", file=sys.stderr)
            return 2
    refused = serververbs.refused_under_layer(args, Place("here")) if getattr(args, "here", False) else None
    if refused is not None:
        return refused
    if args.verb == "stick":
        return _run_stick(args, now)
    if args.verb == "packages":
        return _run_packages(args, now)
    if args.verb == "read-only":
        return _run_read_only(args)
    if args.verb == "folder-links":
        return _run_folder_links(args)
    if args.verb == "log-folders":
        return _run_log_folders(args)
    if args.verb == "no-traces":
        return _run_no_traces(args)
    if args.verb == "service-account":
        more = {"read_journal": True} if args.read_journal else {}
        if args.any_command:
            more["any_command"] = True
        if args.home is not None:
            more["home"] = args.home
        return serveraccount.service_account(args.user, args.log_group, args.login, args.card, args.dry_run, **more)
    if args.verb == "accept":
        if args.burn_in:
            return serverburnin.burn_in(args)
        if args.here:
            return serveraccept.accept(Place("here"), args.expect, args.out, now())
        args.now = now
        return None
    if args.action == "reopen":
        return servernetworkreopen.network_reopen(args.dry_run, now())
    if args.action == "off":
        return servernetworkoff.network_off(args.dry_run, now())
    if args.here:
        place = Place("here")
        if args.action == "status":
            return servernetworkstatus.network_status(place, now())
        return servernetworkstatus.network_open(place, int(args.days), now())
    args.now = now
    return None


def _run_stick(args, now):
    if args.action == "fill":
        return serverstick.fill(args.to, args.expect, args.programs, args.commit, args.dry_run, now())
    return serverstick.check(args.to)


def _run_packages(args, now):
    if args.action == "fetch":
        return serverpackages.fetch(args.out, args.release, args.arch or "amd64", args.package, args.installed, args.dry_run, now())
    return serverpackages.check(args.packages)


def _run_read_only(args):
    if args.action == "on":
        return serverreadonly.turn_on(args.network_open, args.dry_run, args.work_on_the_system_disk)
    if args.action == "status":
        return serverreadonly.status()
    return serverreadonly.turn_off(args.dry_run)


def _run_folder_links(args):
    return serverfolderlinks.folder_links(args.pairs, args.dry_run, args.work_on_the_system_disk)


def _run_log_folders(args):
    """Run log-folders or its status."""
    if args.action == "status":
        return serverlogstatus.status()
    if args.log_group:
        return serverlogfolders.log_folders(args.dry_run, args.work_on_the_system_disk, log_group=args.log_group)
    return serverlogfolders.log_folders(args.dry_run, args.work_on_the_system_disk)


def _run_no_traces(args):
    if args.action == "status":
        return servernotraces.status()
    return (servernotraces.turn_on if args.action == "on" else servernotraces.turn_off)(args.dry_run)


def run(args, settings, server, name):
    """Hand the verb to its module; the exit code."""
    if args.verb == "accept":
        return serveraccept.accept(Place(name, settings, server), args.expect, args.out, args.now())
    if args.verb == "network":
        place = Place(name, settings, server)
        if args.action == "status":
            return servernetworkstatus.network_status(place, args.now())
        return servernetworkstatus.network_open(place, int(args.days), args.now())
    return serverfirstboot.first_boot(settings, server, name, args.package, args.dry_run, args.packages)
