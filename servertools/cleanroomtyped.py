"""What is typed at the terminal while a passphrase is asked for, or is about to be, and is asked for no more: it must reach no shell. A shell shows it, which the recording of the terminal keeps, and may hand it to a program, whose words the command log keeps: both on a disk that is
not encrypted. PLAN.md, Settled 370."""
import contextlib
import os
import select
import sys
import termios
from time import monotonic

QUIET = 2.0          # seconds without a key, after which nobody is typing any more
AT_MOST = 60         # seconds: a key that is held down, or stuck


class Typed:
    """What becomes of it at the end."""
    is_for_the_shell = False


@contextlib.contextmanager
def ahead():
    """Nothing that is typed is shown while this lasts; at its end it is thrown away, until nobody types any more, unless it is_for_the_shell. Without a terminal it does nothing."""
    typed, before = Typed(), None
    with contextlib.suppress(OSError, ValueError, AttributeError, termios.error):          # no terminal, or a stand-in for one
        before = termios.tcgetattr(sys.stdin.fileno())
        _set(before, termios.ECHO | termios.ECHONL)
    try:
        yield typed
    finally:
        if before:
            with contextlib.suppress(OSError, termios.error):          # a terminal that is gone shows nothing any more
                try:
                    if not typed.is_for_the_shell:
                        _throw_away(before)
                finally:
                    termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, before)


@contextlib.contextmanager
def a_question():
    """A question asked in the midst of it: what was typed before it is no answer and is thrown away, and the answer is shown."""
    found = None
    with contextlib.suppress(OSError, ValueError, AttributeError, termios.error):
        ours = sys.stdin.fileno()
        found = termios.tcgetattr(ours)
        termios.tcflush(ours, termios.TCIFLUSH)
        termios.tcsetattr(ours, termios.TCSADRAIN, [*found[:3], found[3] | termios.ECHO, *found[4:]])
    try:
        yield
    finally:
        if found:
            with contextlib.suppress(OSError, termios.error):
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, found)


def _set(before, off):
    """The terminal as it was, but for these of its local modes."""
    modes = [*before[:3], before[3] & ~off, *before[4:]]
    termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, modes)


def _throw_away(before):
    """Read what is typed, key by key, and forget it. A Ctrl-C ends that."""
    ours, end = sys.stdin.fileno(), monotonic() + AT_MOST
    _set(before, termios.ECHO | termios.ECHONL | termios.ICANON)
    with contextlib.suppress(KeyboardInterrupt):
        while monotonic() < end and select.select([ours], [], [], QUIET)[0] and os.read(ours, 1024):
            pass
    termios.tcflush(ours, termios.TCIFLUSH)
