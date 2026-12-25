"""One cleanroom or work-backup at a time on a machine: two that open a drive at the same moment could show one drive's files in the other's session. The lock is the kernel's, on a folder in memory: it ends with the
process that holds it, however that ends, and no program that it starts keeps it."""
import contextlib
import fcntl
import os

from servertools.cleanroomchecks import at
from servertools.serverreadonly import Failed

PLACE = "/run/miao"
BUSY = "another cleanroom or work-backup is at work on this machine, in another window (pgrep -af 'cleanroom|work-backup' names it): wait for its end, or stop it there"


@contextlib.contextmanager
def only_one():
    """Hold the lock while the block runs; a Failed if another holds it."""
    try:
        at(PLACE).mkdir(parents=True, exist_ok=True)
        held = os.open(at(PLACE), os.O_RDONLY)
    except OSError as error:
        raise Failed(f"{PLACE} cannot be locked: {error.strerror}") from None
    try:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failed(BUSY) from None
        yield
    finally:
        os.close(held)


def at_work():
    """Whether another holds the lock just now. Makes no folder: without one, nobody does."""
    if not at(PLACE).exists():
        return False
    try:
        with only_one():
            return False
    except Failed as failed:
        return str(failed) == BUSY
