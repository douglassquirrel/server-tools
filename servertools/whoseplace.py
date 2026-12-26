"""The way to a path of the machine, link by link: whoever owns a folder on it, or a link, decides what lies at its end. Nothing of ours is used here, so that its text can be sent to a server."""
import os
import pwd
import shlex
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
    """A place that many may write in, in words: what is so, and what follows for whoever makes something there."""
    FOLLOWS = ", so it is not known whose what is made there is to be"

    def __init__(self, what, place=""):
        super().__init__(what + self.FOLLOWS)
        self.what, self.place = what, place          # place: the folder that is so


class Nameless(Shared):
    """A place of a user that this machine does not know: nobody can work there as its owner. In words, with the way on."""
    FOLLOWS = ""


def facts_of(path):
    """Whose a path itself is, a link and not what it leads to, and its rights."""
    return os.lstat(path)


def account_of(path, top="/"):
    """The number of the account that could change what root would write at this path: the owner of the first folder or link on the way that is there and is not ours; None if only we could. In a folder like /tmp nobody can move away what is another's, so it is passed over; a Shared for
    any other in which a group or everybody may write, and a Nameless where one on the way belongs to nobody that the machine knows."""
    return _first_not_ours(on_the_way(path, top))


def who_could_move(folder):
    """The same of the way to a folder that is there: who could put another in its place. Whose the folder itself is does not count, but in one like /tmp, where the owner of a folder may move it away."""
    itself = Path(os.path.realpath(folder))
    above = facts_of(itself.parent).st_mode
    if above & stat.S_ISVTX and above & (stat.S_IWGRP | stat.S_IWOTH):
        return _first_not_ours(on_the_way(folder))
    return _first_not_ours([place for place in on_the_way(folder) if place != itself])


def _first_not_ours(places):
    whose = None
    for place in places:
        try:
            held = facts_of(place)
        except FileNotFoundError:
            continue
        if held.st_uid not in (0, os.getuid()):
            whose = held.st_uid
            break
        others = held.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        if others and not stat.S_ISLNK(held.st_mode) and not held.st_mode & stat.S_ISVTX:
            raise Shared(f"{place} may be written in by a group or by everybody", str(place))
    if whose is not None:
        _all_have_names(places)
    return whose


def _all_have_names(places):
    """A Nameless for the first of them whose owner has no name on this machine, with the way on: the folder goes to whoever holds it. Where an account could have put a link on the way it is no line that gives anything away: the account would get what its link leads to."""
    for place in places:
        try:
            number = facts_of(place).st_uid
        except OSError:                      # not there, or behind a file: who makes something there hears of it
            continue
        if number in (0, os.getuid()) or name_of(number) is not None:
            continue
        says, path = f"{place} belongs to user {number}, whom this machine does not know, as an older copy from the Mac left it", shlex.quote(str(place))
        if any(one.is_symlink() and not (_is_ours(one) and _is_ours(one.parent)) for one in places):
            real = f'"$(readlink -f {path})"'
            raise Nameless(f"{says}; a link on the way is not root's, so look first where that lies, and whose it is: ls -ld {real}; then give it to whoever is to have it: sudo chown -R --from={number} NAME: {real}")
        holder = facts_of(os.path.realpath(place.parent)).st_uid
        raise Nameless(f"{says}: sudo chown -R --from={number} {(holder != os.getuid() and name_of(holder)) or 'root'}: {path}")


def _is_ours(path):
    return facts_of(path).st_uid in (0, os.getuid())


def name_of(number):
    """The name of an account of this machine; None if it has none of that number."""
    try:
        return pwd.getpwuid(number).pw_name
    except KeyError:
        return None


def _groups_of(number):
    """An account's entry, and its groups; a Shared if this machine does not know it."""
    try:
        account = pwd.getpwuid(number)
    except KeyError:
        raise Nameless(f"a folder on the way belongs to user {number}, whom this machine does not know") from None
    return account, os.getgrouplist(account.pw_name, account.pw_gid)


def become(number):
    """Root becomes this account, for good: its groups first, as only root can take them. The account's name."""
    account, groups = _groups_of(number)
    os.setgroups(groups)
    os.setgid(account.pw_gid)
    os.setuid(number)
    return account.pw_name


def act_as(number):
    """Root makes files as this account from now on, until it acts as another, or as itself (its own number)."""
    os.seteuid(os.getuid())          # only as root can it take another's groups
    account, groups = _groups_of(number)
    os.setgroups(groups)
    os.setegid(account.pw_gid)
    os.seteuid(number)
