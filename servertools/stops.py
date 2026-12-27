"""How a command that has a private drive or a backup open hears a stop: Ctrl-C, Ctrl-\\, a closed window or a kill ends it once, so that the drive is locked, and nothing cuts the locking off. For work-backup, cleanroom, and what else must come to its end."""
import contextlib
import signal
import sys

STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def ignore_stops():
    """No signal does anything from here on, not even to the programs that lock the drive."""
    for number in STOPS:
        signal.signal(number, signal.SIG_IGN)


def _pass_over(_number, _frame):
    """A signal after the first one."""


def _stop(_number, _frame):
    """The first signal ends the run, and is the last one heard: so the locking that follows it is never cut off."""
    for number in STOPS:
        signal.signal(number, _pass_over)            # not SIG_IGN: of one that came at the same instant Python would show a traceback
    raise KeyboardInterrupt


@contextlib.contextmanager
def holding_stops():
    """A signal that comes while the block runs is heard after it, and not at all by the programs that it starts: a mount cut off half way could still be made after we looked for it."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


@contextlib.contextmanager
def putting_off_stops():
    """A signal that comes while the block starts a program is heard after it: before that nobody knows the program's number, and it would run on. Not by blocking the signal, which the program would inherit and then not hear when we ask it to end."""
    came = []
    before = {number: signal.signal(number, lambda number, _frame: came.append(number)) for number in STOPS}
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)
        if came:
            signal.raise_signal(came[0])


def hear_stops():
    """The next signal ends the run, once; also after ignore_stops, or after a first one. What each signal did before."""
    return {number: signal.signal(number, _stop) for number in STOPS}


@contextlib.contextmanager
def stopping_once():
    """Ctrl-C, Ctrl-\\, a closed window or a kill ends the run, once, so that the drive is locked. Ctrl-Z does nothing: a paused run would leave the drive open."""
    before = {signal.SIGTSTP: signal.signal(signal.SIGTSTP, signal.SIG_IGN)}
    before.update(hear_stops())
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)


class _Screen:
    """A terminal, or whatever stands in its place, that may be gone: what cannot be written there is passed over."""

    def __init__(self, stream):
        self.stream = stream

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def write(self, text):
        with contextlib.suppress(OSError):
            self.stream.write(text)
        return len(text)

    def flush(self):
        with contextlib.suppress(OSError):
            self.stream.flush()


@contextlib.contextmanager
def to_its_end():
    """The block runs to its end, whatever signal comes and though its terminal is gone; gives the list of the signals that came. The programs that it starts are to have a session of their own (start_new_session): the terminal sends
    Ctrl-C to them too, and a signal held back or ignored here would be so for all that they start, which may have to end something with it."""
    came = []
    before = {number: signal.signal(number, lambda number, _frame: came.append(number)) for number in STOPS}
    before[signal.SIGTSTP] = signal.signal(signal.SIGTSTP, signal.SIG_IGN)
    try:
        with contextlib.redirect_stdout(_Screen(sys.stdout)), contextlib.redirect_stderr(_Screen(sys.stderr)):
            yield came
    finally:
        for number, old in before.items():
            signal.signal(number, old)
