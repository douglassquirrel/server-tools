"""server-card: take and release the card on a server from the Mac, without writing ssh.

A thin front end: it runs card's own verbs on the server, over the ssh and settings after-job
uses, and passes card's output and exit code back. It never starts or stops a server.
PLAN.md, "server-card", says what it does.
"""
import argparse
import shlex
import subprocess
import sys
import time
from pathlib import Path

from servertools import (
    cardalthough,
    drivemarks,
    rootsown,
    servercardbundle,
    servercarddelta,
    servercardheld,
    servercardlink,
    serverinstall,
    servers,
)
from servertools.cardbase import format_name_list
from servertools.serverplace import last_line

CHECKOUT = Path(__file__).resolve().parent.parent

VERBS = ("status", "reserve", "release", "run", "wait", "log", "usage", "stop", "services", "cancel-stop", "window", "free", "hold", "install", "bundle")
OWN_CODES = {120: 140, 121: 141, 122: 142}
EXIT_CODES = """exit codes: card's own (see card --help on the server), and these of server-card's:
  2    bad arguments, or a verb card does not have
  140  the settings file is missing or wrong, names no card for the server, or names several
       servers and --server names none
  141  the server is refused: not in the settings file, or not in known_hosts
  142  the server's key cannot be read
  143  the server cannot be reached (it may be stopped), or not for half an hour after run or wait lost it; server-card
       never starts a server
  144  install, bundle: it could not be done (the message says why)
  223  a private drive is open on the server, or was since its last start: nothing is shown or done beside one"""

INSTALL_USAGE = ("server-card: install takes only --dry-run, --sudo, --although-held NAME, --commit REF and --who PROJECT "
                 "--checkout FOLDER: server-card install [--who PROJECT --checkout FOLDER] [--commit REF] "
                 "[--sudo] [--although-held NAME] [--dry-run]")
PROJECT_NAME = servers.NAME


class Refused(Exception):
    """A failure of server-card's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    """Build the argument parser for server-card."""
    parser = argparse.ArgumentParser(
        prog="server-card",
        description="Take and release the card on a server from the Mac: runs card's own verbs "
                    "(status, reserve, release, run, wait, log, usage, stop, services, cancel-stop, window, free, hold, install, bundle) on the server "
                    "named in the settings file, over ssh, and passes back what card says.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    parser.add_argument("--run-as", metavar="USER", default=None,
                        help="run card's own verb on the server as this user, through sudo -n (not install or bundle)")
    parser.add_argument("verb", metavar="VERB", help="one of card's verbs: " + ", ".join(VERBS))
    parser.add_argument("arguments", nargs=argparse.REMAINDER,
                        help="card's own arguments for the verb, as card takes them")
    parser.epilog = (EXIT_CODES + "\n\nverbs:\n  install [--commit REF] [--sudo] [--although-held NAME] [--dry-run]\n"
                     "  install --who PROJECT --checkout FOLDER [--commit REF] [--sudo] [--although-held NAME] [--dry-run]\n"
                     "  bundle --out FOLDER [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]")
    return parser


def server_for(args):
    """The settings and the server, checked as after-job checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-card")
        name = servers.pick_server(settings, args.server, "server-card", Refused, 140)
        server = servers.check_server(settings, name, "server-card")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    if server["card"] is None:
        raise Refused(f"server-card: server {name} has no card in {path}: add a line card = "
                      "THE CARD COMMAND ON THE SERVER", 140)
    return settings, name, drivemarks.asking(server)


def parse_install_args(arguments):
    """Parse install arguments; return (dry_run, ref, who, checkout, sudo, said_yes). Raise Refused on error."""
    dry_run = False
    sudo = False
    values = {"--commit": None, "--who": None, "--checkout": None, "--although-held": None}
    i = 0
    while i < len(arguments):
        arg = arguments[i]
        if arg == "--dry-run":
            if dry_run:
                raise Refused(INSTALL_USAGE, 2)
            dry_run = True
            i += 1
        elif arg == "--sudo":
            if sudo:
                raise Refused(INSTALL_USAGE, 2)
            sudo = True
            i += 1
        elif arg in values:
            if values[arg] is not None:
                raise Refused(INSTALL_USAGE, 2)
            if i + 1 >= len(arguments):
                raise Refused(INSTALL_USAGE, 2)
            val = arguments[i + 1]
            if not val or val.startswith("-"):
                raise Refused(INSTALL_USAGE, 2)
            values[arg] = val
            i += 2
        elif "=" in arg and arg.split("=", 1)[0] in values:
            raise Refused(INSTALL_USAGE, 2)
        else:
            raise Refused(INSTALL_USAGE, 2)
    who, checkout = values["--who"], values["--checkout"]
    if (who is None) != (checkout is None):
        raise Refused(INSTALL_USAGE, 2)
    said_yes = values["--although-held"]
    if said_yes is not None and PROJECT_NAME.fullmatch(said_yes) is None:
        raise Refused(INSTALL_USAGE, 2)
    return dry_run, values["--commit"], who, checkout, sudo, said_yes


def get_commit(checkout, ref=None, own=False):
    """The checkout's commit hash for ref (default HEAD), or raise Refused."""
    target = "HEAD^{commit}" if ref is None else ref + "^{commit}"
    proc = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--verify", target],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        msg = proc.stderr.strip()
        if ref is None:
            if own:
                raise Refused(f"server-card: the checkout's commit could not be read (git exit "
                              f"{proc.returncode}): {msg}; nothing was installed", 144)
            raise Refused(f"server-card: the commit of {checkout} could not be read (git exit "
                          f"{proc.returncode}): {msg}; nothing was installed", 144)
        if own:
            raise Refused(f"server-card: no commit {ref} in the checkout (git exit {proc.returncode}): "
                          f"{msg}; nothing was installed", 144)
        raise Refused(f"server-card: no commit {ref} in {checkout} (git exit {proc.returncode}): "
                      f"{msg}; nothing was installed", 144)
    return proc.stdout.strip()


def check_clean(checkout, paths=None):
    """Check that the checkout is clean, or raise Refused."""
    cmd = ["git", "-C", str(checkout), "status", "--porcelain"]
    if paths:
        cmd += ["--"] + list(paths)
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.stdout:
        if paths:
            raise Refused(f"server-card: {', '.join(servercardbundle.OWN_PATHS[:-1])} or servertools/ has changes not committed in {checkout}: "
                          "commit them first; nothing was installed", 144)
        raise Refused(f"server-card: {checkout} has changes not committed: commit them first; "
                      "nothing was installed", 144)


def paths_at(checkout, commit, paths):
    """Those of our own paths that an older commit has, the others named: git archive ends at a path that the commit has not. Refused without card or servertools, which every release has."""
    proc = subprocess.run(["git", "-C", str(checkout), "ls-tree", "--name-only", commit, "--", *paths],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise Refused(f"server-card: git could not list the files of commit {commit[:12]} (exit {proc.returncode}): {proc.stderr.strip()}; nothing was installed", 144)
    there = proc.stdout.splitlines()
    for name in ("card", "servertools"):
        if name not in there:
            raise Refused(f"server-card: commit {commit[:12]} has no {name}: it is no release of server-tools; nothing was installed", 144)
    left_out = [name for name in paths if name not in there]
    if left_out:
        print(f"server-card: commit {commit[:12]} is from before {format_name_list(left_out)}: it goes out without {'it' if len(left_out) == 1 else 'them'}.")
    return tuple(name for name in paths if name in there)


def make_archive(checkout, commit, paths):
    """Make the tar archive bytes, or raise Refused."""
    cmd = ["git", "-C", str(checkout), "archive", "--format=tar", commit]
    if paths:
        cmd += list(paths)
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"server-card: git could not make the archive (exit {proc.returncode}): "
                      f"{msg}; nothing was installed", 144)
    return proc.stdout


def cannot_reach(name):
    """The Refused for an ssh exit 255."""
    return Refused(f"server-card: cannot reach server {name} (ssh exit 255): it may be stopped, or "
                   "this network not let in. server-card never starts a server.", 143)


def card_verb(settings, name, server, args):
    """Run the verb on the server and return the exit code."""
    words = server["card"] + [args.verb] + args.arguments
    if args.run_as is not None:
        words = ["sudo", "-n", "-u", args.run_as, "--"] + words
    if args.verb == "run":
        return servercardlink.run(settings, name, server, words, cannot_reach(name).message)
    if args.verb == "wait":
        return servercardlink.wait(settings, name, server, words, cannot_reach(name).message)
    command = servers.remote(words)
    done = subprocess.run(servers.ssh_argv(settings, server, command), stdin=subprocess.DEVNULL, check=False)
    if done.returncode == 255:
        refused = cannot_reach(name)
        print(refused.message, file=sys.stderr)
        return refused.code
    return done.returncode


def remote_command(script, sudo):
    """Return the script to send to the server, wrapped in sudo if requested."""
    if not sudo:
        return script
    return "sudo -n env TAR_OPTIONS=--no-same-owner sh -c " + shlex.quote(script)


def stop_if_not_roots(proc):
    """Raise Refused if a script ended because root would install in a folder that another account could change."""
    if proc.returncode == rootsown.NOT_ROOTS:
        raise Refused(f"server-card: {last_line(proc.stderr)}. Nothing was installed", 144)


def lost_during_the_install(name):
    """The Refused for an ssh exit 255 of the install script itself: it may have ended before the connection did."""
    return Refused(f"server-card: the connection to {name} was lost during the install (ssh exit 255): it is not known whether current was switched. "
                   "server-card install --dry-run says where it points; the same install can be made again", 143)


def do_dry_run(settings, server, name, base, id_, project, sudo=False):
    """Do a dry run: print what would happen, or raise Refused."""
    script = rootsown.guard(*rootsown.of_release(base)) + rootsown.release_guard(base, id_) + "readlink " + shlex.quote(base + "/current") + " || true"
    cmd = servers.ssh_argv(settings, server, remote_command(script, sudo))
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode == 255:
        raise cannot_reach(name)
    stop_if_not_roots(proc)
    if proc.returncode != 0:
        raise Refused(f"server-card: where current points could not be asked on {name} (exit {proc.returncode}): {last_line(proc.stderr)}. Nothing was installed", 144)
    where = proc.stdout.strip()
    if where:
        msg = f"(current points to {where})"
    else:
        msg = "(current points nowhere)"
    print(f"server-card: would install {project} {id_} on {name} in {base}/releases/{id_} {msg}; "
          "nothing was copied.")
    return 0


def stop_if_not_installed(proc, name, id_):
    """Raise Refused if the install script ended badly, with what is so of current then."""
    if proc.returncode == 255:
        raise lost_during_the_install(name)
    if proc.returncode == serverinstall.CURRENT_CHANGED:
        raise Refused(f"server-card: current on {name} changed while the install was prepared: "
                      "run it again; nothing was changed", 144)
    if proc.returncode == serverinstall.NOT_ON_THE_DISK:
        raise Refused(f"server-card: current on {name} points to releases/{id_} now, but that could not be written out to the disk (the server's words above), so a power cut may undo it: "
                      "look at the disk, then make the same install again", 144)
    if proc.returncode != 0:
        raise Refused(f"server-card: the install on {name} failed (exit {proc.returncode}, "
                      "the server's words above); current was not changed", 144)


def _print_installed_line(project, id_, name, base, before):
    """Print the usual 'installed' line."""
    if before:
        pointed = f"(it pointed to {before})."
    else:
        pointed = "(it pointed nowhere)."
    print(f"server-card: installed {project} {id_} on {name}: {base}/current now points to "
          f"releases/{id_} {pointed}")


def run_install_script(settings, server, name, base, id_, when, archive_bytes, project, sudo=False):
    """Run the install script on the server, or raise Refused."""
    script = serverinstall.install_script(base, id_, when, project, len(archive_bytes))
    cmd = servers.ssh_argv(settings, server, remote_command(script, sudo))
    proc = subprocess.run(cmd, input=archive_bytes, stdout=subprocess.PIPE, stderr=None, check=False)
    stop_if_not_installed(proc, name, id_)
    before = proc.stdout.decode("utf-8", errors="replace").strip()
    _print_installed_line(project, id_, name, base, before)
    return 0


def get_manifest(settings, server, name, base, sudo=False):
    """Ask the server what it holds; return manifest dict or None."""
    script = servercarddelta.manifest_script(base)
    cmd = servers.ssh_argv(settings, server, remote_command(script, sudo))
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode == 255:
        raise cannot_reach(name)
    stop_if_not_roots(proc)
    if proc.returncode != 0:
        return None
    return servercarddelta.parse_manifest(proc.stdout)


def run_delta_install(settings, server, name, base, id_, when, delta, current, project, sudo=False):
    """Run the delta install script on the server, or raise Refused."""
    script = serverinstall.install_script(base, id_, when, project, len(delta["tar"]), current)
    cmd = servers.ssh_argv(settings, server, remote_command(script, sudo))
    proc = subprocess.run(cmd, input=delta["tar"], stdout=subprocess.PIPE, stderr=None, check=False)
    stop_if_not_installed(proc, name, id_)
    before = proc.stdout.decode("utf-8", errors="replace").strip()
    sf, tf = delta["sent_files"], delta["total_files"]
    sb, tb = delta["sent_bytes"], delta["total_bytes"]
    print(f"server-card: sent {sf} of {tf} files ({sb} of {tb} bytes); the rest are linked from {current}.")
    _print_installed_line(project, id_, name, base, before)
    return 0


def check_checkout(checkout):
    """Check that checkout is the top folder of a git checkout, or raise Refused."""
    proc = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--show-prefix"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        msg = proc.stderr.strip()
        raise Refused(f"server-card: {checkout} is not a git checkout (git exit {proc.returncode}): "
                      f"{msg}; nothing was installed", 144)
    prefix = proc.stdout.strip()
    if prefix:
        raise Refused(f"server-card: {checkout} is not the top folder of its checkout ({prefix} within it): "
                      "give the checkout's own folder; nothing was installed", 144)


def get_projects_folder(name, server):
    """Return the projects folder from settings, or raise Refused."""
    projects = server.get("projects")
    if projects is None:
        raise Refused(f"server-card: the settings name no projects folder for server {name}: add a line "
                      f"projects = FOLDER (such as /data/work) under [server {name}]; nothing was installed", 140)
    return projects


def setup_project(name, server, who, checkout_arg):
    """Check the project's name and folder, and the checkout; return (base, checkout)."""
    if not PROJECT_NAME.fullmatch(who):
        raise Refused(f"server-card: '{who}' is not a project's name: letters, digits, '.', '_' and '-', "
                      "beginning with a letter or digit; nothing was installed", 2)
    projects = get_projects_folder(name, server)
    base = projects + "/" + who
    if base == projects + "/server-tools":
        raise Refused(f"server-card: {base} is server-tools' own install on {name}: install server-tools with "
                      "server-card install alone; nothing was installed", 144)
    checkout = Path(checkout_arg).absolute()
    check_checkout(checkout)
    return base, checkout


def keep_yes(settings, server, name, release, said_yes, sudo, why):
    """Have the server keep who said yes to an install beside a piece of work, and why it was asked (cardalthough); the record's file there. A Refused if it cannot be kept. release: 'PROJECT ID'."""
    projects = get_projects_folder(name, server)
    path = cardalthough.path_in(projects)
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    script = cardalthough.script(projects, cardalthough.line(when, release, said_yes, why))
    cmd = servers.ssh_argv(settings, server, remote_command(script, sudo))
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode == 255:
        raise cannot_reach(name)
    if proc.returncode != 0:
        raise Refused(f"server-card: that {said_yes} said yes could not be written in {path} on {name} ({last_line(proc.stderr)}). Nothing was installed", 144)
    return path


def install(settings, name, server, args):
    """Install this checkout onto the server, or raise Refused."""
    dry_run, ref, who, checkout_arg, sudo, said_yes = parse_install_args(args.arguments)
    if who is None:
        projects = get_projects_folder(name, server)
        base = projects + "/server-tools"
        checkout, project, paths = CHECKOUT, "server-tools", servercardbundle.OWN_PATHS
    else:
        base, checkout = setup_project(name, server, who, checkout_arg)
        project, paths = who, ()
    commit = get_commit(checkout, ref, own=(who is None))
    if ref is None:
        check_clean(checkout, paths if who is None else None)
    elif who is None:
        paths = paths_at(checkout, commit, paths)
    id_ = commit[:12]
    try:
        words = servercardheld.look(settings, server, name, said_yes, dry_run, lambda why: keep_yes(settings, server, name, f"{project} {id_}", said_yes, sudo, why))
    except servercardheld.CannotReach:
        raise cannot_reach(name) from None
    if words:
        raise Refused(words, 144)
    if dry_run:
        return do_dry_run(settings, server, name, base, id_, project, sudo)
    archive = make_archive(checkout, commit, paths)
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return send_install(settings, server, name, base, id_, when, archive, project, sudo)


def _usable(manifest, project):
    """Return True if manifest can be used for a delta install of project."""
    if manifest is None:
        return False
    return manifest["current"] is not None and manifest["project"] == project


def send_install(settings, server, name, base, id_, when, archive, project, sudo=False):
    """Send the install to the server, using a delta if possible; return exit code."""
    manifest = get_manifest(settings, server, name, base, sudo)
    if manifest is None:
        print("server-card: sending the whole commit: the release now live could not be read.")
        return run_install_script(settings, server, name, base, id_, when, archive, project, sudo)
    if not _usable(manifest, project):
        return run_install_script(settings, server, name, base, id_, when, archive, project, sudo)
    delta = servercarddelta.plan_delta(archive, manifest["files"])
    if delta is None:
        return run_install_script(settings, server, name, base, id_, when, archive, project, sudo)
    return run_delta_install(settings, server, name, base, id_, when, delta, manifest["current"], project, sudo)


def main(argv):
    """Run server-card with these arguments; returns the exit code (card's own, or 140 to 144)."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        if args.verb not in VERBS:
            raise Refused(f"server-card: '{args.verb}' is not a verb of card: the verbs are "
                          f"{', '.join(VERBS[:-1])} and {VERBS[-1]}", 2)
        if args.run_as is not None:
            problem = servers.run_as_problem(args.run_as)
            if problem:
                raise Refused(f"server-card: --run-as {args.run_as}: {problem}", 2)
            if args.verb in ("install", "bundle"):
                raise Refused("server-card: --run-as is for card's own verbs, not install or bundle", 2)
        if args.verb == "bundle":
            return servercardbundle.run(args.arguments, sys.modules[__name__])
        settings, name, server = server_for(args)
        if args.verb == "install":
            return install(settings, name, server, args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    return card_verb(settings, name, server, args)
