"""which-drive: what each external drive is, before anything is erased. It only reads. PLAN.md, "which-drive"."""
import argparse
import collections
import dataclasses
import datetime
import re
import sys
from pathlib import Path

from servertools import whichdrivelinux, whichdrivemac
from servertools.whichdrivebase import ENCRYPTED, CannotRead, plain

LIST = "~/.which-drive.list"
SIZE = re.compile(r"\d+\.\d GB")
ONE_PIECE = "one piece"
CASES = ("reader", "card", "dock", "enclosure", "adapter", "adaptor", "bridge")      # words by which a thing that disks are put in names itself; a name takes a yes away, and never gives one
PRIVATE = re.compile(r"[a-z][0-9]{2,3}", re.IGNORECASE)          # the name of a private drive or a backup, as cleanroomchecks.CODE has it
YES = re.compile(r"yes, *([^,]*[^, ]) *, *(\d{4}-\d{2}-\d{2})")
SHORTEST = 6             # letters and digits of a serial number that can be one drive's own
COUNTED = ("0123456789" * 3, "0123456789abcdef")
DESCRIPTION = """Say what each external drive that is plugged in is, by its serial number and a list of your drives, before anything is erased. It only reads: it writes, mounts and unmounts nothing.

The serial number is the USB device's: for a dock, a card reader or a case it is not the disk's, and another disk may be in it each time. No machine can tell that for certain, so somebody who has looked at the drive says it in the list. "may be erased" is said only of a drive whose serial number is in the list with a yes, its size and the words `one piece`; its maker and the names of its volumes never lead to it, but may take it away.

The list is a plain file with a line for each drive, its parts with | between them; a line that begins with # is a remark:
  SERIAL NUMBER | SHORT NAME | WHAT IT HOLDS | no
  SERIAL NUMBER | SHORT NAME | WHAT IT HOLDS | yes, WHO, YYYY-MM-DD | SIZE | one piece
SIZE is as this command shows it, such as 256.0 GB.
one piece: not a dock, a card reader or a case that opens, however seldom it is opened.
A list with one faulty line is not used at all."""
EXIT_CODES = """exit codes:
  0  every drive is known, or none is plugged in
  1  a drive is not known, or the list cannot be used
  2  bad arguments
  3  the drives cannot be read"""


class BadList(Exception):
    """Why the list of drives cannot be used, in words."""


@dataclasses.dataclass
class Listed:
    name: str
    holds: str
    erase: tuple         # (who, date) of the yes, or None: not to be erased
    size: str            # as this command shows it, for a drive that is in one piece; None if the list does not say it


def today():
    return datetime.date.today()


def _erase(word, now):
    """What the last part of a line says: None for no, (who, date) for yes."""
    if word == "no":
        return None
    yes = YES.fullmatch(word)
    if not yes:
        raise BadList("its fourth part is neither `no` nor `yes, WHO, YYYY-MM-DD`")
    who, date = yes.groups()
    try:
        given = datetime.date.fromisoformat(date)
    except ValueError:
        raise BadList(f"{date} is no date") from None
    if given > now:
        raise BadList(f"{date} is still to come")
    return who, date


def _one_line(line, now):
    parts = [part.strip() for part in line.split("|")]
    if len(parts) not in (4, 6):
        raise BadList(f"it has {len(parts)} parts, not 4 or 6")
    if not all(parts):
        raise BadList("a part of it is empty")
    size, piece = parts[4:] or (None, ONE_PIECE)
    if size and not SIZE.fullmatch(size):
        raise BadList("its fifth part is no size as which-drive shows it, such as 256.0 GB")
    if piece != ONE_PIECE:
        raise BadList(f"its last part is not `{ONE_PIECE}`: leave out the size and that part for a drive that is not")
    return parts[0], Listed(plain(parts[1]), plain(parts[2]), _erase(parts[3], now), size)


def read_list(text, now):
    """The drives of a list, by serial number; a BadList for the first line that is not as it should be."""
    listed, lines = {}, {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            serial, drive = _one_line(line, now)
            if serial in listed:
                raise BadList(f"its serial number is on line {lines[serial]} too")
        except BadList as bad:
            raise BadList(f"line {number}: {bad}") from None
        listed[serial], lines[serial] = drive, number
    return listed


def open_list(path):
    """(the drives of the list in this file, None), or (nothing, why it cannot be used)."""
    try:
        return read_list(path.read_text(encoding="utf-8"), today()), None
    except OSError as error:
        return {}, f"the list {path} cannot be read: {error.strerror}"
    except UnicodeDecodeError:
        return {}, f"the list {path} cannot be used: it is not plain text"
    except BadList as bad:
        return {}, f"the list {path} cannot be used: {bad}"


def is_its_own(serial):
    """Whether a serial number can be one drive's own: cheap cases all give the same one, such as 000000000000 or 0123456789."""
    return len(serial) >= SHORTEST and len(set(serial.lower())) > 2 and not any(serial.lower() in counted for counted in COUNTED)


def size_words(drive):
    return f"{drive.size / 1e9:.1f} GB"


def _another_number(drive):
    """Whether the disk gives a serial number that is not the USB device's; one that is only longer, as filled up with zeros, is the same."""
    return bool(drive.own) and drive.own not in drive.serial and drive.serial not in drive.own


def why_no_yes(drive, known):
    """What takes the list's yes away from this drive; None if nothing does."""
    if known.size is None:
        return "the list says yes, but not the drive's size and that it is in one piece"
    if any(word in drive.maker.lower() for word in CASES):
        return "by its name it is a dock, a reader or a case, whatever the list says"
    if _another_number(drive):
        return "the disk itself gives another serial number than the USB device: it is in a dock or a case"
    private = [name for name in (volume.removesuffix(ENCRYPTED) for volume in drive.volumes) if PRIVATE.fullmatch(name)]
    return f"a volume on it is named {private[0]}, as a private drive or a backup is" if private else drive.unread


def why_not_known(drive, times, listed, no_list):
    """Why nothing can be said of what this drive holds, or its yes does not count; None if the list's word stands."""
    if no_list:
        return no_list
    if not drive.serial:
        return "it gives no serial number"
    if not is_its_own(drive.serial):
        return "its serial number is one that many drives give"
    if times[drive.serial] > 1:
        return "another drive that is plugged in gives the same serial number"
    known = listed.get(drive.serial)
    if known is None:
        return "its serial number is not in the list"
    if known.size not in (None, size_words(drive)):
        return f"this one has {size_words(drive)}, the list says {known.size}: another disk is in it, or the list is wrong"
    return why_no_yes(drive, known) if known.erase else None


def verdict(drive, why, listed, alone):
    """The one line that says whether this drive may be erased."""
    if why:
        return f"not known: do not erase ({why})"
    known = listed[drive.serial]
    if known.erase is None:
        return f"{known.name}: holds {known.holds}: do not erase"
    who, date = known.erase
    return f"{known.name}: may be erased (the list says: {ONE_PIECE}, {known.size}; {who}, {date})" + ("" if alone else ", once it is the only one plugged in")


def _heading(count):
    if count == 0:
        return "which-drive: no external drive is plugged in"
    if count == 1:
        return "which-drive: 1 external drive is plugged in"
    return f"which-drive: {count} external drives are plugged in: before anything is erased, take out all but the one that is meant"


def _not_known():
    """Why the disk's own serial number is not known on this machine."""
    return f"not known: {'a Mac does not show it' if sys.platform == 'darwin' else 'Linux did not read it'}"


def report(drives, listed, no_list):
    """Say what each drive is; whether every one of them is known."""
    print(_heading(len(drives)))
    times = collections.Counter(drive.serial for drive in drives)
    all_known = True
    for drive in drives:
        why = why_not_known(drive, times, listed, no_list)
        all_known = all_known and not why
        print(f"\n{drive.disk}: {drive.maker or 'maker not known'}, {size_words(drive)}")
        print(f"  serial number of the USB device: {drive.serial or 'none'}")
        print(f"  serial number of the disk itself: {_not_known() if drive.own is None else drive.own or 'it gives none'}")
        print(f"  partitions: {drive.scheme}; volumes: {', '.join(drive.volumes) or 'none that can be read here'}")
        print(f"  {verdict(drive, why, listed, len(drives) == 1)}")
    if no_list and not drives:
        print(f"which-drive: {no_list}")
    return all_known and not no_list


def main(argv):
    parser = argparse.ArgumentParser(prog="which-drive", allow_abbrev=False, description=DESCRIPTION, epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", metavar="FILE", default=LIST, help=f"the list of your drives (default: {LIST})")
    args = parser.parse_args(argv)
    try:
        drives = (whichdrivemac if sys.platform == "darwin" else whichdrivelinux).drives()
    except CannotRead as failed:
        print(f"which-drive: the drives cannot be read ({failed}): do not erase anything", file=sys.stderr)
        return 3
    listed, no_list = open_list(Path(args.list).expanduser())
    return 0 if report(drives, listed, no_list) else 1
