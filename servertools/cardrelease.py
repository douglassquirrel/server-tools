"""card install-release: a release file from a stick put on this machine, or the way back to the release before. Reads the file, never changes it; the work is releaseinstall's. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import os
import sys
import time
from pathlib import Path

from servertools import cardalthough, releaseinstall  # noqa: F401
from servertools.cardbase import CardError
from servertools.cardhold import WITH_A_YES, going_on, standing, what_to_do  # noqa: F401
from servertools.cardstate import Folder

OWN_FILE = Path(__file__).resolve()
DRIVE_OPEN = Path("/run/miao/open")          # there only while cleanroom has a private drive open, with its code in it (cleanroomsteps.OPEN)
RELEASE_USAGE = ("card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run] [--onto-the-open-pretend-drive]  or  "
                 "card install-release --back NAME [--projects FOLDER] [--dry-run] [--onto-the-open-pretend-drive]")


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


def _refuse_while_a_drive_is_open():
    """Refuse while a private drive is open: what is written under /data/work then lands on the drive."""
    try:
        code = DRIVE_OPEN.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return
    except (OSError, UnicodeDecodeError) as error:
        raise CardError(f"card: install-release: whether a private drive is open cannot be told ({DRIVE_OPEN}: {getattr(error, 'strerror', None) or 'not text'}); nothing was changed",
                        releaseinstall.REFUSED) from None
    raise CardError(f"card: install-release: the private drive {code} is open: a release installed now lands on the drive, and hides every later one of the machine's whenever that drive is open. "
                    "Close the drive first; nothing was changed", releaseinstall.REFUSED)


def _not_told(args, why):
    """It cannot be told whether work is going on here: a CardError with why, or, with --although-held, a line that it goes on all the same."""
    words = f"card: install-release: whether work is going on here cannot be told ({why})."
    if args.although_held:
        sys.stderr.write(words + " Going on all the same, as told.\n")
        return
    raise CardError(
        words + " Ask whoever works here, or give card's folder with --dir; to install all the same: --although-held. Nothing was changed",
        releaseinstall.REFUSED
    ) from None


def _stop_at_a_hold(args, projects, clock):
    """Stop at a piece of work that is going on here (`card hold`), or say that it cannot be told, or that it goes on as told."""
    named = args.dir or os.environ.get("CARD_DIR")
    folder = Path(named) if named else projects / "card-queue"

    if not (folder / "card.conf").exists():
        if not named:
            sys.stderr.write(
                f"card: install-release: whether work is going on here cannot be told "
                f"(no card.conf in {folder}): ask before you go on, or give card's folder with --dir.\n"
            )
            return
        _not_told(args, f"no card.conf in {folder}")
        return

    try:
        state = Folder(folder).load()
    except CardError as e:
        _not_told(args, str(e).removeprefix("card: "))
        return

    holds = standing(state, clock.now())
    if not holds:
        return

    if args.although_held:
        sys.stderr.write(f"card: install-release: work is going on here: {going_on(holds)}. Going on all the same, as told.\n")
        return

    raise CardError(f"card: install-release: work is going on here: {going_on(holds)}. {what_to_do(holds)}. Nothing was changed", releaseinstall.REFUSED)


def command_install_release(args, clock):
    """Install a release file or go back to a previous release."""
    has_file = args.file is not None
    has_back = args.back is not None

    if has_file == has_back:
        raise CardError(f"card: install-release: give the release file or --back NAME, not both and not neither: {RELEASE_USAGE}", 2)

    if has_back and args.allow_older:
        raise CardError(f"card: install-release: --allow-older goes with a release file, not with --back: {RELEASE_USAGE}", 2)

    if not args.onto_the_open_pretend_drive:
        _refuse_while_a_drive_is_open()

    projects = _get_projects(args)
    _stop_at_a_hold(args, projects, clock)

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
