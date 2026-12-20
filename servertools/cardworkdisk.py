"""Whether card's work folder (WORK_DISK in card.conf) is a disk of its own, and the words that refuse a job when it is not (qiang's Request 19; PLAN.md,
open question 114). A folder is a disk of its own when /proc/mounts has a device under /dev/ mounted exactly there; a memory layer (overlay, tmpfs) or no
line is not."""

MOUNTS = "/proc/mounts"


def work_disk_mounted(place, path=None):
    """Whether a device under /dev/ is mounted exactly at `place`, by the mounts file `path` (default MOUNTS); False if it cannot be read."""
    if path is None:
        path = MOUNTS
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return False
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        device, mountpoint = parts[0], parts[1]
        mountpoint = mountpoint.replace("\\040", " ")
        if device.startswith("/dev/") and mountpoint == place:
            return True
    return False


def refusal(place):
    """The words of the refusal for a job when `place` is not a disk of its own, without a newline."""
    return f"card: the job is not run: {place} is not a disk of its own, so anything written there would be lost at the next restart: restart the machine so that its disk is mounted, or tell qiang. Nothing was started."
