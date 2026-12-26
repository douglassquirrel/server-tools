"""card install-release: a release file from a stick put on this machine, or the way back to the release before. Reads the file, never changes it; the work is releaseinstall's. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import os
import sys
import time
from pathlib import Path

from servertools import (
    cardalthough,
    cardapart,
    releaseinstall,
    rootsown,
    serverreadonly,
)
from servertools.cardbase import CardError
from servertools.cardhold import WITH_A_YES, going_on, standing, what_to_do
from servertools.cardstate import Folder

OWN_FILE = Path(__file__).resolve()
DRIVE_OPEN = Path("/run/miao/open")          # there only while cleanroom has a private drive open, with its code in it (cleanroomsteps.OPEN)
RELEASE_USAGE = ("card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run] [--onto-the-open-pretend-drive]  or  "
                 "card install-release --back NAME [--projects FOLDER] [--dry-run] [--onto-the-open-pretend-drive]")


def _get_projects(args):
    """Determine the projects folder from args or OWN_FILE: a whole path, by which root looks at each folder on the way to it."""
    if args.projects is not None:
        return Path(os.path.abspath(args.projects))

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


def _go_on(args, projects, clock, words, why):
    """Say that the install goes on beside the work, as somebody said yes, and keep who: a CardError if that cannot be written."""
    if args.dry_run:
        sys.stderr.write(f"{words} Going on all the same: {args.although_held} said yes.\n")
        return

    path = cardalthough.path_in(str(projects))
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock.now()))

    if args.back is not None:
        what = f"back {args.back}"
    else:
        what = Path(args.file).name

    try:
        cardalthough.write_here(str(projects), cardalthough.line(when, what, args.although_held, why))
    except OSError as error:
        raise CardError(f"card: install-release: that {args.although_held} said yes could not be written in {path} ({error.strerror}). Nothing was changed", releaseinstall.REFUSED) from None

    sys.stderr.write(f"{words} Going on all the same: {args.although_held} said yes (kept in {path}).\n")


def _not_told(args, projects, clock, why):
    """It cannot be told whether work is going on here: a CardError with why, or, with --although-held, a line that it goes on all the same."""
    words = f"card: install-release: whether work is going on here cannot be told ({why})."
    if args.although_held is not None:
        _go_on(args, projects, clock, words, f"it could not be told ({why})")
        return
    raise CardError(
        words + f" Ask whoever works here, or give card's folder with --dir; {WITH_A_YES}. Nothing was changed",
        releaseinstall.REFUSED
    ) from None


def _holds(folder, clock):
    """The holds that stand on this queue. Root installs, and stays root: so it has the queue's account look. Else a card.conf that is a link to a file which only root may read would be read out on the screen, and kept with the yes."""
    if os.geteuid() == 0:
        return cardapart.holds_of(os.path.abspath(folder))
    return standing(Folder(folder).load(), clock.now())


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
        _not_told(args, projects, clock, f"no card.conf in {folder}")
        return

    try:
        holds = _holds(folder, clock)
    except (CardError, serverreadonly.Failed) as e:
        _not_told(args, projects, clock, str(e).removeprefix("card: "))
        return
    if not holds:
        return
    words = f"card: install-release: work is going on here: {going_on(holds)}."
    if args.although_held is not None:
        _go_on(args, projects, clock, words, going_on(holds))
        return

    raise CardError(f"{words} {what_to_do(holds)}. Nothing was changed", releaseinstall.REFUSED)


def release_bytes(file):
    """What is in a release file; a CardError if it cannot be read, or if we are root and another account could change it: its sum lies in the file itself, so it proves a whole copy and not whose it is."""
    real, why = rootsown.roots_tree(file)
    if why:
        raise CardError(f"card: install-release: {why}; nothing was changed", releaseinstall.REFUSED)
    try:
        return Path(real).read_bytes()
    except OSError as error:
        raise CardError(f"card: install-release: {file} cannot be read: {error.strerror or error}; nothing was changed", releaseinstall.REFUSED) from None


def command_install_release(args, clock):
    """Install a release file or go back to a previous release."""
    has_file = args.file is not None
    has_back = args.back is not None
    if has_file == has_back:
        raise CardError(f"card: install-release: give the release file or --back NAME, not both and not neither: {RELEASE_USAGE}", 2)
    if has_back and args.allow_older:
        raise CardError(f"card: install-release: --allow-older goes with a release file, not with --back: {RELEASE_USAGE}", 2)

    if args.although_held is not None and args.although_held.strip() == "":
        raise CardError(f"card: install-release: --although-held: give the name of who said yes: {RELEASE_USAGE}", 2)

    if not args.onto_the_open_pretend_drive:
        _refuse_while_a_drive_is_open()

    projects = _get_projects(args)
    _stop_at_a_hold(args, projects, clock)

    if has_back:
        return releaseinstall.go_back(args.back, str(projects), args.dry_run)

    data = release_bytes(args.file)
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock.now()))
    return releaseinstall.install_release(data, str(projects), when, args.dry_run, args.allow_older)
