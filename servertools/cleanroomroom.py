"""Room on a private drive: whether a backup fits, before anything is copied, and the word where little is left. A drive that gets full stops the command log, which is on it, without a word. PLAN.md, 375."""
import os
import stat
from typing import NamedTuple

from servertools.cleanroombackup import raw_name
from servertools.cleanroomchecks import at
from servertools.workbackup import room_to_copy, size_words

LOG_ROOM = 32 * 2**20             # what a run's command log and record may take
KEEP_FREE = 5 * 2**30
KEEP_FREE_WORDS = f"keep {KEEP_FREE // 2**30} GiB free"


class Room(NamedTuple):
    """why: why the copy will not fit, in words, or "". delete_first: it fits only once what the main drive no longer has is deleted. notes: what to say before the question."""
    why: str
    delete_first: bool = False
    notes: tuple = ()


def _files(place, names):
    """{the file's number: (what the disk says of it, those of these names that it has at place)}. A name that cannot be looked at (a link's name has more in rsync's list) is passed over."""
    files = {}
    for name in names:
        try:
            found = os.lstat(os.path.join(os.fsencode(at(place)), raw_name(name)))
        except OSError:
            continue
        files.setdefault((found.st_dev, found.st_ino), (found, []))[1].append(name)
    return files


def _in_blocks(size, block):
    return (size + block - 1) // block * block


def _rooms(place, names, block):
    """{name: the room that its file takes at place, in whole blocks}. A file with two names counts at the first."""
    return {has[0]: _in_blocks(found.st_size, block) for found, has in _files(place, names).values()}


def _freed(place, replaced, deleted, block):
    """What goes at place once these names are replaced and those deleted: {a replaced name: the room of its old file}, and the room of the files that only lose their names. A file that keeps another name frees nothing."""
    old, gone, new_ones = {}, 0, set(replaced)
    for found, has in _files(place, [*replaced, *deleted]).values():
        if len(has) < found.st_nlink and not stat.S_ISDIR(found.st_mode):
            continue
        by = next((name for name in has if name in new_ones), None)
        if by is None:
            gone += _in_blocks(found.st_size, block)
        else:
            old[by] = _in_blocks(found.st_size, block)
    return old, gone


def _left_half_done(folder, block):
    """The room of what a copy that was cut off left in this folder: it is cleared away before the next copy begins."""
    try:
        names = os.listdir(os.fsencode(at(folder)))
        return sum(_in_blocks(os.lstat(os.path.join(os.fsencode(at(folder)), name)).st_size, block) for name in names)
    except FileNotFoundError:
        return 0


def way_on(main, backup, then=""):
    """What a person can do about a backup that has no room. What is deleted on the backup by hand is a good second copy gone, and the next run needs the same room for it again."""
    return f"take away on {main} what is no longer needed{then}, or take a larger drive as the backup: delete nothing on {backup}"


def for_the_copy(changes, main_at, copy_at, half_done, codes):
    """Whether the copy fits on the backup, as a Room. codes: the main drive's and the backup's. What the main drive no longer has goes last where there is room for both: until then a film that was renamed would be on the main drive alone."""
    main, backup = codes
    held = os.statvfs(at(copy_at))
    block, free = held.f_frsize, held.f_bavail * held.f_frsize          # private drives are made with mkfs.ext4 -m 0, so ext4 keeps nothing back for root, who copies
    replaced = [*changes.changed, *changes.doubtful]
    new, now = _rooms(main_at, changes.new, block).values(), _rooms(main_at, replaced, block)
    cleared = _left_half_done(half_done, block)

    def reckoned(deleted):
        """The room that the copy needs with its log once these are deleted, what that frees, and what more it takes in the end."""
        old, gone = _freed(copy_at, replaced, deleted, block)
        pairs = [(room, old.get(name, 0)) for name, room in now.items()]
        return room_to_copy(new, pairs) + LOG_ROOM, gone, sum(new) + sum(max(0, room - before) for room, before in pairs)
    need, gone, more = reckoned(changes.deleted)
    if (changes.new or replaced) and free + gone + cleared < need:
        files = "1 file is" if len(changes.deleted) == 1 else f"{len(changes.deleted)} files are"
        there = [f"{backup} has {size_words(free)} free", *([f"{size_words(gone)} more once {files} deleted"] if gone else []),
                 *([f"{size_words(cleared)} more once what an earlier copy left half done is cleared away"] if cleared else [])]
        return Room(f"{', '.join(there)}, and the copy with its log needs {size_words(need)}: {way_on(main, backup, ' and run this again')}")
    first = bool(changes.deleted) and free + cleared < reckoned([])[0]
    notes = [f"note: there is room on {backup} only once what {main} no longer has is deleted there, so that goes first: until the copy is whole, what was renamed or moved on {main} is on {main} alone"] if first else []
    left = free + gone + cleared - more
    if left < KEEP_FREE:
        notes.append(f"note: about {size_words(left)} will be free on {backup} after the copy: once it is full the command log stops, so {KEEP_FREE_WORDS}")
    return Room("", first, tuple(notes))
