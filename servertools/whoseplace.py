"""The way to a path of the machine, link by link: whoever owns a folder on it, or a link, decides what lies at its end. Nothing of ours is used here, so that its text can be sent to a server."""
import os
import pwd
import stat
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


class Shared(Exception):
    """A place that many may write in: so it is not known whose what is made there is to be. In words."""


def facts_of(path):
    """Whose a path itself is, a link and not what it leads to, and its rights."""
    return os.lstat(path)


def account_of(path, top="/"):
    """The number of the account that could change what root would write at this path: the owner of the first folder or link on the way that is there and is not ours; None if only we could. In a folder like /tmp nobody can move away what is another's, so it is passed over; a Shared for
    any other in which a group or everybody may write."""
    for place in on_the_way(path, top):
        try:
            held = facts_of(place)
        except FileNotFoundError:
            continue
        if held.st_uid not in (0, os.getuid()):
            return held.st_uid
        others = held.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        if others and not stat.S_ISLNK(held.st_mode) and not held.st_mode & stat.S_ISVTX:
            raise Shared(f"{place} may be written in by a group or by everybody, so it is not known whose what is made there is to be")
    return None


def _groups_of(number):
    """An account's entry, and its groups; a Shared if this machine does not know it."""
    try:
        account = pwd.getpwuid(number)
    except KeyError:
        raise Shared(f"a folder on the way belongs to user {number}, whom this machine does not know") from None
    return account, os.getgrouplist(account.pw_name, account.pw_gid)


def become(number):
    """Root becomes this account, for good: its groups first, as only root can take them."""
    account, groups = _groups_of(number)
    os.setgroups(groups)
    os.setgid(account.pw_gid)
    os.setuid(number)


def act_as(number):
    """Root makes files as this account from now on, until it acts as another, or as itself (its own number)."""
    os.seteuid(os.getuid())          # only as root can it take another's groups
    account, groups = _groups_of(number)
    os.setgroups(groups)
    os.setegid(account.pw_gid)
    os.seteuid(number)
