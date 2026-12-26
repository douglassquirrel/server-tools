"""The way to a path of the machine, link by link: whoever owns a folder on it, or a link, decides what lies at its end. Nothing of ours is used here, so that its text can be sent to a server."""
import os
from pathlib import Path

LINKS_AT_MOST = 40                     # in one path: the kernel follows no more


def on_the_way(named, top="/"):
    """The folders from / down to a path of the machine and the path itself: as it is named, and then with each link followed, one after the other, so that the folder that holds a second link is among them too. top: where the machine's / is."""
    top = Path(os.path.realpath(top))
    path = Path(os.path.normpath(top / named.lstrip("/")))
    found = [folder for folder in [*reversed(path.parents), path] if top in folder.parents]
    here, left, links = top, _parts(named), 0
    while left:
        name = left.pop(0)
        place = here.parent if name == ".." and here != top else here if name == ".." else here / name
        if place != top and place not in found:
            found.append(place)
        if not place.is_symlink():
            here = place
            continue
        links += 1
        if links > LINKS_AT_MOST:            # round and round: the path itself, among the first, cannot be looked at
            break
        target = os.readlink(place)
        if target.startswith("/"):
            here, target = top, target.removeprefix(str(top)) if str(top) != "/" else target
        left = _parts(target) + left
    return found


def _parts(path):
    """The names in a path, one after the other."""
    return [name for name in path.split("/") if name not in ("", ".")]
