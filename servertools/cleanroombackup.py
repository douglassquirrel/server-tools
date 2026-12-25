"""cleanroom backup, and the mark that tells a backup drive from a main one. PLAN.md, question 117 (qiang's Request 21)."""
import os
from collections import namedtuple

from servertools.cleanroomchecks import CODE, at, place_of
from servertools.serverreadonly import Failed

MARK = ".cleanroom-pair"
Pair = namedtuple("Pair", "main backup")
CUT_OFF = Pair("", "")          # what an empty mark says: a first backup onto this drive was cut off as its mark was written (by a release before 25 December 2026: since then a mark is whole or not there)


def mark_text(main, backup):
    """The mark of a backup drive: one line naming the main drive and the backup."""
    return f"MAIN={main} BACKUP={backup}\n"


def parse_mark(text):
    """The pair that a mark names; a Failed that shows the mark if it is none."""
    found = {}
    for word in text.split():
        key, _, value = word.partition("=")
        if key not in ("MAIN", "BACKUP") or key in found or not CODE.fullmatch(value):
            found = {}
            break
        found[key] = value
    if len(found) != 2 or found["MAIN"] == found["BACKUP"]:
        raise Failed(f"the mark {text.strip()!r} is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08")
    return Pair(found["MAIN"], found["BACKUP"])


def read_mark(place):
    """The pair that the mark of the drive at this place names; None if it has no mark, CUT_OFF if the mark is empty; a Failed if it cannot be read."""
    try:
        text = at(f"{place}/{MARK}").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise Failed(f"the mark cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None
    return parse_mark(text) if text.strip() else CUT_OFF


# The pair

def check_pair(main, backup, main_mark, backup_mark, adopt):
    """Whether the second drive is known to be the backup of the first: "ok", or "adopt" (no mark yet, and told to take it over); a Failed in words if not."""
    if main == backup:
        raise Failed(f"the main drive and its backup must be two drives: {main} was given twice")
    if main_mark is not None:
        if main_mark == CUT_OFF:
            raise Failed(f"{main} carries an empty backup mark: a first backup onto it was cut off, so it cannot be copied from")
        if main_mark.main == backup:
            raise Failed(f"{main} is the backup of {backup}, so it cannot be copied from: the main drive goes first: cleanroom backup {backup} {main}")
        raise Failed(f"{main} is the backup of {main_mark.main}, so it cannot be copied from")
    if backup_mark in (None, CUT_OFF):
        if adopt:
            return "adopt"
        raise Failed(f"{backup} has no backup mark, so it is not known to be the backup of {main}: if it is, give --adopt")
    if backup_mark.backup != backup:
        raise Failed(f"{backup} carries the backup mark of another pair, {backup_mark.main} and {backup_mark.backup}")
    if backup_mark.main != main:
        raise Failed(f"{backup} is the backup of {backup_mark.main}, not of {main}")
    return "ok"


# What would change

Changes = namedtuple("Changes", "new changed deleted touched doubtful", defaults=((),))
_DELETING = "*deleting   "
_NEW = "+++++++++"
_CONTENT_ALONE = "c.."          # rsync's c, s and t: the content differs, the size and the time do not


def parse_changes(text):
    """The files that rsync's -i list says would be new, changed, deleted, only touched (time, mode, owner), or doubtful: of the same size and time, but other content, so that one of the two is damaged; a Failed if a line is none of these."""
    new, changed, deleted, touched, doubtful = [], [], [], [], []
    for line in text.splitlines():
        if line.startswith(_DELETING):
            deleted.append(line[len(_DELETING):])
        elif len(line) > 12 and line[11] == " " and line[0] in "<>ch.":
            kind, name = line[2:11], line[12:]
            if kind == _NEW:
                new.append(name)
            elif line[0] in "<>" and line[1] == "f":
                (doubtful if kind.startswith(_CONTENT_ALONE) else changed).append(name)
            else:
                touched.append(name)
        elif line.strip():
            raise Failed(f"rsync said something that is not a list of changes: {line.strip()!r}")
    return Changes(new, changed, deleted, touched, doubtful)


def lines_to_bring_back(main, backup):
    """What to type so that a good file of the backup takes the place of a damaged one on the main drive. The main drive is opened by cleanroom, so that the command log, which has the files' names, goes onto it."""
    at_backup, at_main = f"/run/{backup}", place_of(main)
    return [f"if {main}'s are the damaged ones, make no backup; bring the good ones back from {backup}, by hand, and then run this again:",
            f"  sudo ./cleanroom open {main}",
            f"  sudo cryptsetup open --readonly /dev/disk/by-label/{backup} {backup}; sudo mkdir -p {at_backup}; sudo mount -o ro,nosuid,nodev /dev/mapper/{backup} {at_backup}",
            f"  sudo cp -p '{at_backup}/NAME' '{at_main}/NAME'; sudo cmp '{at_backup}/NAME' '{at_main}/NAME'          (for each NAME above that is damaged on {main}; cmp says nothing where the two are the same)",
            f"  sudo umount {at_backup}; sudo cryptsetup close {backup}; sudo ./cleanroom close",
            f"  sudo reboot          (only once it said that {main} is closed and locked, with nothing before it of NOT all: else a restart takes that word away, and the next backup may copy half a file over the good one)"]


def why_stop(changes, total, newer, allow, right, main, backup):
    """Why nothing is to be copied yet, in words with the way on; "" if nothing stands in the way. allow: --allow-deletions was given; right: --the-main-drive-is-right."""
    words = []
    reasons = judge(changes, total, newer, allow)
    if reasons:
        words.append(f"{'; '.join(reasons)} (--allow-deletions goes on all the same)")
    if changes.doubtful and not right:
        one = len(changes.doubtful) == 1
        words.append(f"{len(changes.doubtful)} {'file has' if one else 'files have'} the same size and time on both drives, but other content (named above): one of the two is damaged, and it is not known which: "
                     f"look at {'it' if one else 'them'} on {main} (cleanroom open {main}); if {main}'s {'is' if one else 'are'} right, --the-main-drive-is-right copies {'it' if one else 'them'}; "
                     f"if {'it is the damaged one' if one else 'they are the damaged ones'}, the lines above bring the good {'one' if one else 'ones'} back from {backup}")
    return "; ".join(words)


def judge(changes, total, newer, allow):
    """The reasons not to go on without a word; none if allow. total: the backup's files; newer: the backup's file that is newer than any on the main drive, or None."""
    if allow:
        return []
    reasons = []
    gone = len(changes.deleted)
    if gone >= 20 and gone * 100 > 5 * total:
        reasons.append(f"{gone} of the backup's {total} files would be deleted: more than 5 in 100")
    if newer:
        reasons.append(f"the backup holds a file newer than any on the main drive ({newer}): work done on the backup would be lost")
    return reasons


# What is on a drive

LOG = ".cleanroom-backup-log"
KEPT = (MARK, LOG)          # at the top of a backup, and not copied: the mark and the records of the runs


def scan(place):
    """The files on the drive at this place, but for what a backup keeps of its own: how many, and the newest one as (modified, name); (0, None) if there is none."""
    top, count, newest = at(place), 0, (-1, None)
    for folder, folders, files in os.walk(top):
        here = os.path.relpath(folder, top)
        if here == ".":
            folders[:] = [name for name in folders if name not in KEPT]
            files = [name for name in files if name not in KEPT]
        for name in files:
            count += 1
            modified = os.lstat(os.path.join(folder, name)).st_mtime
            if modified > newest[0]:
                newest = (modified, name if here == "." else os.path.join(here, name))
    return count, newest
