"""What other accounts can reach at the top of an open private drive (PLAN.md, Settled 245): only add-ons/ is meant for them."""
import os
import stat

from servertools import cleanroomchecks
from servertools.cleanroomchecks import at
from servertools.rootsown import NOT_KNOWN, all_in, in_words

ADD_ONS = "add-ons"                  # the one folder that is another account's, for a private training
ROOT_ID = 0


def reachable(top, entries):
    """The entries of a drive's top folder that another account can reach, each with why. top: (mode, owner, group); entries: (name, mode, owner, group). Another account passes a top that lets
    everybody through (its x for others) or, if it is in the top's group, one that lets that group through."""
    mode, owner, group = top
    if not mode & 0o011:
        return []
    found = []
    for name, held, whose, its_group in sorted(entries):
        if mode & 0o001:
            shown = held & 0o077
        else:
            shown = held & (0o070 if its_group == group else 0o007)
        if stat.S_ISLNK(held):
            found.append(f"{name} (a link)")
        elif shown:
            found.append(f"{name} (mode {stat.S_IMODE(held):o})")
        elif whose not in (ROOT_ID, owner) and name != ADD_ONS:
            found.append(f"{name} (another account's)")
    return found


def why_not_ours(mode, owner, ours):
    """Why the folder in which root writes on a drive is not as cleanroom makes it, in words; "" if it is: a plain folder, ours (the account that we run as: root), shut to others."""
    if stat.S_ISLNK(mode):
        return "it is a link"
    if not stat.S_ISDIR(mode):
        return "it is no folder"
    if owner != ours:
        return f"it is account {owner}'s"
    return f"others can reach it, mode {stat.S_IMODE(mode):o}" if mode & 0o077 else ""


def ours():
    """The number of the account that we run as: root."""
    return os.getuid()


def first_not_ours(top, inside=False):
    """The first path, of a folder and (inside) all that is in it, that another account than root could change, and whose it is: PATH: USER GROUP MODE; None if there is none. A link in the folder is judged by its owner alone; the folder
    itself must be one. Access rules (setfacl) show as rights of the group, so no group may write, root's own neither."""
    try:
        if not stat.S_ISDIR(os.lstat(top).st_mode):
            return f"{top}: no folder"
        for path in all_in(top) if inside else [top]:
            held = os.lstat(path)
            if held.st_uid != ours() or (not stat.S_ISLNK(held.st_mode) and held.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
                return f"{path}: {in_words(held)}"
    except OSError as error:
        return f"{top}: {NOT_KNOWN} ({error.strerror})"
    return None


def why_not_roots_alone(code, place):
    """Why a drive is not one on which root writes, and out of which root's commands come: another account could change its top folder, or the server-tools in its layer, which stands in the place of the machine's own while the drive is
    open (`sudo ./cleanroom close` is typed out of it). With the lines to mend it by hand; "" if nothing is wrong. Reads only."""
    def by_hand(*lines):
        return "; ".join([f"unlock it by hand: sudo cryptsetup open /dev/disk/by-label/{code} {code}", f"sudo mkdir -p {place}", f"sudo mount /dev/mapper/{code} {place}", *lines, cleanroomchecks.by_hand(code, [place])])
    top = first_not_ours(at(place))
    if top:
        return (f"its top folder can be changed by another account than root ({top.partition(': ')[2]}), who could put another folder in the place of cleanroom's, where root writes. "
                f"Look at what lies on it, and give it to root: {by_hand(f'sudo chown root:root {place}', f'sudo chmod go-w {place}')}")
    tools = f"{place}/cleanroom/work-upper/server-tools"
    found = first_not_ours(at(tools), inside=True) if os.path.lexists(at(tools)) else None
    if found:
        return (f"what it holds of server-tools, which would stand in the place of the machine's own while it is open, is not root's alone ({found.replace(str(at('/')).rstrip('/'), '')}): "
                f"what root runs from there could be another account's. Take it out of the layer: {by_hand(f'sudo mv {tools} {place}/cleanroom/server-tools.not-roots')}")
    return ""


def _facts(held):
    return held.st_mode, held.st_uid, held.st_gid


def look(place):
    """What is wrong at the top of the drive mounted at place, in words; None if nothing is. It looks at the top folder only, and at modes and owners, not at access rules (setfacl)."""
    try:
        with os.scandir(at(place)) as entries:
            found = reachable(_facts(os.stat(at(place))), [(entry.name, *_facts(entry.stat(follow_symlinks=False))) for entry in entries])
    except OSError as error:
        return f"what other accounts can reach at the top of the drive could not be looked at: {error.strerror}"
    if not found:
        return None
    return (f"programs of other accounts, such as the pages, can reach this at the top of the drive: {', '.join(found)}; only {ADD_ONS} is meant for them. "
            f"To shut one: sudo chmod go= {place}/NAME")
