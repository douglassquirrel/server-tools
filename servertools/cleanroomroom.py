"""Room on a private drive: whether a backup fits, before anything is copied, and the word where little is left. A drive that gets full stops the command log, which is on it, without a word. PLAN.md, 375."""
import os

from servertools.cleanroombackup import raw_name
from servertools.cleanroomchecks import at
from servertools.workbackup import size_words

LOG_ROOM = 32 * 2**20             # what a run's command log and record may take
KEEP_FREE = 5 * 2**30
KEEP_FREE_WORDS = f"keep {KEEP_FREE // 2**30} GiB free"


def _rooms(place, names, block):
    """{name: the room that its file takes at place, in whole blocks}. A file with two names counts at the first; one that cannot be looked at (a link's name has more in rsync's list) counts nothing."""
    rooms, seen = {}, set()
    for name in names:
        try:
            found = os.lstat(os.path.join(os.fsencode(at(place)), raw_name(name)))
        except OSError:
            continue
        if (found.st_dev, found.st_ino) not in seen:
            seen.add((found.st_dev, found.st_ino))
            rooms[name] = (found.st_size + block - 1) // block * block
    return rooms


def why_no_room(changes, main_at, copy_at, backup):
    """Why the copy will not fit on the backup, in words, or ""; and a note to say before the question where little will be left, or ""."""
    held = os.statvfs(at(copy_at))
    block, free = held.f_frsize, held.f_bavail * held.f_frsize
    replaced = [*changes.changed, *changes.doubtful]
    after, before = _rooms(main_at, replaced, block), _rooms(copy_at, replaced, block)
    more = sum(_rooms(main_at, changes.new, block).values()) + sum(max(0, room - before.get(name, 0)) for name, room in after.items())
    gone = sum(_rooms(copy_at, changes.deleted, block).values())
    need = more + max(before.values(), default=0) + LOG_ROOM          # the old one stays until the new one is whole
    if free + gone < need:
        files = "1 file is" if len(changes.deleted) == 1 else f"{len(changes.deleted)} files are"
        freed = f", {size_words(gone)} more once {files} deleted," if gone else ","
        return f"{backup} has {size_words(free)} free{freed} and the copy with its log needs {size_words(need)}: make room on it, or take a larger drive as the backup", ""
    left = free + gone - more
    return "", (f"note: about {size_words(left)} will be free on {backup} after the copy: once it is full the command log stops, so {KEEP_FREE_WORDS}" if left < KEEP_FREE else "")
