"""card install-release: a release file from a stick put on this machine, or the way back to the release before. Reads the file, never changes it; the work is releaseinstall's. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import time
from pathlib import Path

from servertools import releaseinstall
from servertools.cardbase import CardError

OWN_FILE = Path(__file__).resolve()
RELEASE_USAGE = ("card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run]  or  "
                 "card install-release --back NAME [--projects FOLDER] [--dry-run]")


def _get_projects(args):
    """Determine the projects folder from args or OWN_FILE."""
    if args.projects is not None:
        return Path(args.projects)

    own = OWN_FILE


    try:
        p2 = own.parents[2]
        p3 = own.parents[3]
        if p2.name == "releases" and p3.name == "server-tools":
            return own.parents[4]
    except IndexError:
        pass

    raise CardError(
        "card: install-release: card is not installed under a projects folder (PROJECTS/server-tools/releases/ID), "
        "so it cannot tell where the projects are: give --projects FOLDER",
        2
    )


def command_install_release(args, clock):
    """Install a release file or go back to a previous release."""
    has_file = args.file is not None
    has_back = args.back is not None

    if has_file == has_back:
        raise CardError(f"card: install-release: give the release file or --back NAME, not both and not neither: {RELEASE_USAGE}", 2)

    if has_back and args.allow_older:
        raise CardError(f"card: install-release: --allow-older goes with a release file, not with --back: {RELEASE_USAGE}", 2)

    projects = _get_projects(args)

    if has_back:
        return releaseinstall.go_back(args.back, str(projects), args.dry_run)

    file_path = Path(args.file)
    try:
        data = file_path.read_bytes()
    except OSError as e:
        strerror = e.strerror if hasattr(e, 'strerror') else str(e)
        raise CardError(f"card: install-release: {args.file} cannot be read: {strerror}; nothing was changed", releaseinstall.REFUSED)

    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock.now()))
    return releaseinstall.install_release(data, str(projects), when, args.dry_run, args.allow_older)
