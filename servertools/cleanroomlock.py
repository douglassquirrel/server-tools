"""One cleanroom or work-backup at a time on a machine: two that open a drive at the same moment could show one drive's files in the other's session. The lock is the kernel's, on a folder in memory: it ends with the
process that holds it, however that ends, and no program that it starts keeps it."""
import contextlib
import fcntl
import os
from time import sleep

from servertools.cleanroomchecks import at
from servertools.serverreadonly import Failed

PLACE = "/run/miao"
BUSY = "another cleanroom or work-backup is at work on this machine, in another window (pgrep -af 'cleanroom|work-backup' names it): wait for its end, or stop it there"
A_LOOK = 0.2        # seconds: status holds the lock for less, to see whether it is free


def _locked(held, how):
    """Whether the lock could be had, at once."""
    try:
        fcntl.flock(held, how | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _again(held):
    """Once more after a moment: it may have been only a look."""
    sleep(A_LOOK)
    return _locked(held, fcntl.LOCK_EX)


@contextlib.contextmanager
def only_one():
    """Hold the lock while the block runs; a Failed if another holds it."""
    try:
        at(PLACE).mkdir(parents=True, exist_ok=True)
        held = os.open(at(PLACE), os.O_RDONLY)
    except OSError as error:
        raise Failed(f"{PLACE} cannot be locked: {error.strerror}") from None
    try:
        if not _locked(held, fcntl.LOCK_EX) and not _again(held):
            raise Failed(BUSY)
        yield
    finally:
        os.close(held)


def at_work():
    """Whether another holds the lock just now. Makes no folder: without one, nobody does. Two that only look do not take each other for one at work."""
    try:
        held = os.open(at(PLACE), os.O_RDONLY)
    except OSError:
        return False
    try:
        return not _locked(held, fcntl.LOCK_SH)
    finally:
        os.close(held)
