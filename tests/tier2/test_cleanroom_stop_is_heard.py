"""Tier 2: cleanroom open and backup answer a stop at once (gardener's second reading of d29290c, 29 December 2026, improve 1): until the last line it may take half a minute, and a leak check of minutes, and somebody who sees
nothing happen closes the window or pulls a drive. Real signals; the drives are the invented ones."""
import errno
import os
import signal

import pytest
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_close import private, queue  # noqa: F401
from test_cleanroom_open import ready  # noqa: F401
from test_cleanroom_rsync_ends import clinging  # noqa: F401
from test_cleanroom_stops import stop_after, unlocked

from servertools import cleanroombackuprun

HEARD = "\ncleanroom: stopping: unplug nothing until the last line has come: that may take some minutes\n"
waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


@waits
def test_a_stopped_copy_says_so_before_it_waits_for_rsync(clinging, capfd, monkeypatch):  # noqa: F811
    clinging.clings("copy", "deaf")
    shown, end = [], cleanroombackuprun._end_group

    def ending(child):
        shown.append(capfd.readouterr().out)
        return end(child)
    monkeypatch.setattr(cleanroombackuprun, "_end_group", ending)
    clinging.stopped(signal.SIGINT, capfd, 4)
    assert shown[1].endswith("copying c07 onto c08 ...\n" + HEARD)


@waits
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGQUIT])
def test_a_stopped_opening_says_so_once(ready, capfd, monkeypatch, number):  # noqa: F811
    stop_after(monkeypatch, "", number, step="unlock")
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().out.count(HEARD) == 1 and unlocked(ready) == []


def test_a_window_that_is_gone_cuts_nothing_off(ready, capfd, monkeypatch):  # noqa: F811
    real = os.write

    def write(file, data):
        if b"stopping" in data:
            raise OSError(errno.EIO, "Input/output error")
        return real(file, data)
    monkeypatch.setattr(os, "write", write)
    stop_after(monkeypatch, "", signal.SIGHUP, step="unlock")
    assert cleanroom("open", "c07") == 3
    assert unlocked(ready) == []


def test_a_good_opening_says_nothing_of_it(ready, capfd):  # noqa: F811
    assert cleanroom("open", "c07") == 0
    assert "stopping" not in capfd.readouterr().out
