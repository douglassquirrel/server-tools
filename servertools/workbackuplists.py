"""work-backup: what is to be copied: the settings, the projects' lists, and what of it is on the machine's work disk. PLAN.md, "work-backup"; Settled 240."""
from collections import namedtuple

from servertools import cleanroomchecks

WORK = cleanroomchecks.WORK
SETTINGS = "/etc/work-backup.conf"
LIST = "backup.list"
NOT_WORK = ("releases", "current", "cache", "envs", "models")      # at the top of a project's folder: on the T7, or made again

Settings = namedtuple("Settings", "never also")
Item = namedtuple("Item", "path size time mode")                   # path from /data/work; time in nanoseconds


class Found:
    """What a look at the work disk gave: the files to copy, and what was not taken, by why."""

    def __init__(self):
        self.items, self.missing, self.links, self.special = [], [], [], []
        self.barred, self.elsewhere, self.unread = [], [], []


def read_settings():
    """What is never copied (NEVER) and what is besides the projects' lists (ALSO); a Failed that names a wrong line."""
    raise NotImplementedError


def read_list(text, project, never):
    """The paths, from /data/work, that a project's backup.list names; a Failed that names a wrong line."""
    raise NotImplementedError


class Work:
    """The work disk, opened once: all is reached from that opening, part by part, never through a link or onto another disk."""

    def __init__(self):
        raise NotImplementedError
