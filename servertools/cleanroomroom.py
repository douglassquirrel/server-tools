"""Room on a private drive: whether a backup fits, before anything is copied, and the word where little is left. A drive that gets full stops the command log, which is on it, without a word. PLAN.md, 375."""
import os
import stat

from servertools.cleanroombackup import raw_name
from servertools.cleanroomchecks import at
from servertools.workbackup import room_to_copy, size_words

LOG_ROOM = 32 * 2**20             # what a run's command log and record may take
KEEP_FREE = 5 * 2**30
KEEP_FREE_WORDS = f"keep {KEEP_FREE // 2**30} GiB free"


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


def _room_freed(place, names, block):
    """The room that is free once these names are deleted at place: a file that keeps another name stays."""
    return sum(_in_blocks(found.st_size, block) for found, has in _files(place, names).values() if len(has) >= found.st_nlink or stat.S_ISDIR(found.st_mode))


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


def why_no_room(changes, main_at, copy_at, half_done, codes):
    """Why the copy will not fit on the backup, in words, or ""; and a note to say before the question where little will be left, or "". codes: the main drive's and the backup's."""
    main, backup = codes
    held = os.statvfs(at(copy_at))
    block, free = held.f_frsize, held.f_bavail * held.f_frsize
    replaced = [*changes.changed, *changes.doubtful]
    after, before = _rooms(main_at, replaced, block), _rooms(copy_at, replaced, block)
    new, pairs = _rooms(main_at, changes.new, block).values(), [(room, before.get(name, 0)) for name, room in after.items()]
    gone, cleared = _room_freed(copy_at, changes.deleted, block), _left_half_done(half_done, block)
    need = room_to_copy(new, pairs) + LOG_ROOM
    if (changes.new or replaced) and free + gone + cleared < need:
        files = "1 file is" if len(changes.deleted) == 1 else f"{len(changes.deleted)} files are"
        way = way_on(main, backup, " and run this again")
        more = [*([f"{size_words(gone)} more once {files} deleted"] if gone else []),
                *([f"{size_words(cleared)} more once what an earlier copy left half done is cleared away"] if cleared else [])]
        return f"{', '.join([f'{backup} has {size_words(free)} free', *more])}, and the copy with its log needs {size_words(need)}: {way}", ""
    left = free + gone + cleared - sum(new) - sum(max(0, now - old) for now, old in pairs)
    return "", (f"note: about {size_words(left)} will be free on {backup} after the copy: once it is full the command log stops, so {KEEP_FREE_WORDS}" if left < KEEP_FREE else "")
