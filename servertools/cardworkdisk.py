"""Whether card's work folder (WORK_DISK in card.conf) is a disk of its own, and the words that refuse a job when it is not (qiang's Request 19; PLAN.md,
open question 114). A folder is a disk of its own when /proc/mounts has a device under /dev/ mounted exactly there; a memory layer (overlay, tmpfs) or no
line is not."""

MOUNTS = "/proc/mounts"


def work_disk_mounted(place, path=None):
    """Whether a device under /dev/ is mounted exactly at `place`, by the mounts file `path` (default MOUNTS); False if it cannot be read."""
    raise NotImplementedError


def refusal(place):
    """The words of the refusal for a job when `place` is not a disk of its own, without a newline."""
    raise NotImplementedError
