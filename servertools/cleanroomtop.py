"""What other accounts can reach at the top of an open private drive (PLAN.md, Settled 245): only add-ons/ is meant for them. And what they could change where root writes, or out of which root's commands come: on a drive, and in the machine's own
folders (Settled 280 and 281)."""
import os
import stat

from servertools import cleanroomchecks
from servertools.cleanroomchecks import at
from servertools.rootsown import IN_USE_WORDS, NOT_KNOWN, WORDS, all_in, in_words
from servertools.serverreport import Check

ADD_ONS = "add-ons"                  # the one folder that is another account's, for a private training
ROOT_ID = 0
BY_HAND = "/run/by-hand"             # root's alone (700): where a person mounts a drive to mend it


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


def _named(found):
    """What first_not_ours found, with the machine's own path."""
    return found.replace(str(at("/")).rstrip("/"), "")


def _in_the_folder(top):
    """The first path in a folder of root's, itself among them, that another account could change; None if there is none, or no such folder."""
    return first_not_ours(at(top), inside=True) if os.path.lexists(at(top)) else None


def _by_hand(code, look_at, mend):
    """The lines that mend a drive by hand. A program of the account that owns its top may be running, no mark tells other programs of the drive, and the machine's own command log keeps what is typed: so the drive lies where only root reaches it, the look
    shows whose things are and their rights, and no name; and the machine is restarted."""
    hand = _at_hand(code)
    return (f"by hand, with no name of a file typed, as the command log keeps it. (1) Unlock it where only root reaches it, and see whose the things on it are: sudo cryptsetup open /dev/disk/by-label/{code} {code} && "
            f"sudo install -d -m 700 {BY_HAND} && sudo mkdir -p {hand} && sudo mount -o nosuid,nodev,noexec /dev/mapper/{code} {hand} && "
            f"sudo find {look_at} -xdev \\( ! -user root -o ! -type l -perm /022 \\) -printf '%u %g %m\\n' | sort | uniq -c (2) If that is as you know it: {mend} "
            f"(3) {cleanroomchecks.by_hand(code, [hand])} (4) sudo reboot")


def _at_hand(code):
    """Where a drive lies that is mended by hand."""
    return f"{BY_HAND}/{code}"


def _out_of_the_way(path, to):
    """The line that moves something out of the way, under a name of its own each time: else the third goes into the folder of the first."""
    return f"sudo mv {path} {to}.not-roots-$(date -u +%Y%m%dT%H%M%SZ)"


def why_not_roots_top(code, place):
    """Why a drive's top folder is not one below which root writes, with the lines to mend it by hand; "" if nothing is wrong. Reads only."""
    top = first_not_ours(at(place))
    if not top:
        return ""
    hand = _at_hand(code)
    return (f"its top folder can be changed by another account than root ({top.partition(': ')[2]}), who could put another folder in the place of cleanroom's, where root writes. "
            f"Give it to root, {_by_hand(code, hand, f'sudo chown root {hand} && sudo chmod go-w {hand}')}")          # its group stays: it may let an account through to add-ons


def why_not_roots_alone(code, place):
    """Why a drive is not one on which root writes, and out of which root's commands come: another account could change its top folder, or the server-tools in its layer, which stands in the place of the machine's own while the drive is
    open (`sudo ./cleanroom close` is typed out of it). With the lines to mend it by hand; "" if nothing is wrong. Reads only."""
    top = why_not_roots_top(code, place)
    if top:
        return top
    tools = "cleanroom/work-upper/server-tools"
    found = _in_the_folder(f"{place}/{tools}")
    if found:
        hand = _at_hand(code)
        return (f"what it holds of server-tools, which would stand in the place of the machine's own while it is open, is not root's alone ({_named(found)}): "
                f"what root runs from there could be another account's. Take it out of the layer, {_by_hand(code, f'{hand}/{tools}', _out_of_the_way(f'{hand}/{tools}', f'{hand}/cleanroom/server-tools'))}")
    return ""


def why_not_roots_record(code, place, name):
    """Why the folder of a backup's record, on the drive mounted at place, is not one in which root writes: it, or something in it, could be changed by another account, so a link of that account's could lead root elsewhere. "" if nothing is wrong,
    or it is not there yet."""
    found = _in_the_folder(f"{place}/{name}")
    if not found:
        return ""
    hand = _at_hand(code)
    return (f"the folder of its record, {name}, in which root writes, is not root's alone ({_named(found)}), and could lead root elsewhere. "
            f"Take it out of the way, {_by_hand(code, f'{hand}/{name}', _out_of_the_way(f'{hand}/{name}', f'{hand}/backup-log'))}")


def _why_not_machines_own():
    """Why the machine's own folders are not ones out of which root's commands may come, in words; "" if nothing is wrong. What is not there is not looked at."""
    base = f"{cleanroomchecks.WORK}/server-tools"
    for folder in (cleanroomchecks.WORK, base, f"{base}/releases"):
        found = first_not_ours(at(folder)) if os.path.lexists(at(folder)) else None
        if found:
            return WORDS.format(folder=folder, says=found.partition(": ")[2])
    if not os.path.islink(at(f"{base}/current")):
        return ""
    release = os.path.join(base, os.readlink(at(f"{base}/current")))
    found = first_not_ours(at(release), inside=True)
    return IN_USE_WORDS.format(release=release, base=base, id=os.path.basename(release), first=_named(found)) if found else ""


def machines_own():
    """The look at the machine's own /data/work and at the server-tools there: `sudo ./cleanroom close` is typed out of it, and the drive's layer takes the owner of /data/work. It finds a mistake; who had the folder before may have left more."""
    wanted = "root's alone"
    try:
        why = _why_not_machines_own()
    except OSError as error:
        why = f"{NOT_KNOWN} ({error.strerror})"
    return Check("the machine's own folders", wanted, why or wanted, "not ok" if why else "ok")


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
