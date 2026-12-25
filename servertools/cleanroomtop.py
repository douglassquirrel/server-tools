"""What other accounts can reach at the top of an open private drive (PLAN.md, Settled 245): only add-ons/ is meant for them."""
import os
import stat

from servertools.cleanroomchecks import at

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
