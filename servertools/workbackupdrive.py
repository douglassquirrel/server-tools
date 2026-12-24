"""work-backup: the backup drive: what is on it, what would change, the copying with its reading back, the removals, and the comparing at the end. PLAN.md, "work-backup"; Settled 240."""
from collections import namedtuple

OURS = "work-backup"                 # all we write on a drive is in this folder
FILES, CONTENTS, PARTIAL, RUNS = f"{OURS}/files", f"{OURS}/CONTENTS", f"{OURS}/partial", f"{OURS}/runs"

Entry = namedtuple("Entry", "path size time mode sha256")
Plan = namedtuple("Plan", "new changed same gone kept")


class DriveFailed(Exception):
    """The drive cannot be used any more, or is full: why, in words."""


def bad_names(paths):
    """The paths that an exFAT drive cannot hold, or not beside another, each with why; as (path, why)."""
    raise NotImplementedError


def compare(items, contents, looked):
    """What would change: files new, changed and the same (Items); gone from the machine (Entries, of the projects looked at); kept (Entries of the others)."""
    raise NotImplementedError


class Drive:
    """The backup drive, at the folder it is mounted on."""

    def __init__(self, folder):
        raise NotImplementedError
