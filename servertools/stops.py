"""How a command that has a private drive or a backup open hears a stop: Ctrl-C, Ctrl-\\, a closed window or a kill ends it once, so that the drive is locked, and nothing cuts the locking off. For work-backup, cleanroom, and what else must come to its end."""
import contextlib
import os
import signal
import sys

STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def ignore_stops():
    """No signal does anything from here on, not even to the programs that lock the drive."""
    for number in STOPS:
        signal.signal(number, signal.SIG_IGN)


def _pass_over(_number, _frame):
    """A signal after the first one."""


def _stopping(answer=None):
    """What the first signal does: it ends the run, and is the last one heard, so that the locking that follows it is never cut off. answer: a line that is shown at once, before anything is undone."""
    def stop(_number, _frame):
        for number in STOPS:
            signal.signal(number, _pass_over)            # not SIG_IGN: of one that came at the same instant Python would show a traceback
        if answer:
            _show_at_once(answer)
        raise KeyboardInterrupt
    return stop


def _show_at_once(line):
    """Past Python's own stdout, in the midst of whose writing the signal may have come; on a line of its own, as the terminal has just shown ^C. A terminal that is gone cuts nothing off."""
    with contextlib.suppress(OSError, ValueError, AttributeError):
        os.write(sys.stdout.fileno(), f"\n{line}\n".encode("ascii", "backslashreplace"))


@contextlib.contextmanager
def holding_stops():
    """A signal that comes while the block runs is heard after it, and not at all by the programs that it starts: a mount cut off half way could still be made after we looked for it."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


@contextlib.contextmanager
def putting_off_stops(unheard_too=True):
    """A signal that comes while the block starts a program is heard after it: before that nobody knows the program's number, and it would run on. Not by blocking the signal, which the program would inherit and then not hear when we ask it to end.
    With unheard_too=False a signal that is ignored here stays so for the program: a closed window under nohup."""
    came = []
    before = {number: signal.signal(number, lambda number, _frame: came.append(number)) for number in STOPS if unheard_too or signal.getsignal(number) is not signal.SIG_IGN}
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)
        if came:
            signal.raise_signal(came[0])


def hear_stops(answer=None):
    """The next signal ends the run, once; also after ignore_stops, or after a first one. What each signal did before."""
    return {number: signal.signal(number, _stopping(answer)) for number in STOPS}


@contextlib.contextmanager
def stopping_once(answer=None):
    """Ctrl-C, Ctrl-\\, a closed window or a kill ends the run, once, so that the drive is locked. Ctrl-Z does nothing: a paused run would leave the drive open.
    answer: what is shown the moment the stop is heard."""
    before = {signal.SIGTSTP: signal.signal(signal.SIGTSTP, signal.SIG_IGN)}
    before.update(hear_stops(answer))
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)


@contextlib.contextmanager
def ending_in_words():
    """For a run that may leave a server up, and costing: Ctrl-C, Ctrl-\\, a kill and a closed window are each heard as Ctrl-C, the first alone, so that nothing cuts off what is said at the end. Not one that whoever started us had us not hear, as nohup does.
    The run calls hear_no_more once it ends by itself."""
    before = {number: signal.getsignal(number) for number in STOPS}
    for number, old in before.items():
        if old is not signal.SIG_IGN:
            signal.signal(number, _stopping())
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)


def hear_no_more():
    """The run is at its end: a signal that comes now is passed over."""
    for number in STOPS:
        signal.signal(number, _pass_over)


@contextlib.contextmanager
def screen_may_go():
    """What cannot be written on the screen while the block runs is passed over, and does not end it."""
    with contextlib.redirect_stdout(_Screen(sys.stdout)), contextlib.redirect_stderr(_Screen(sys.stderr)):
        yield
    leave_a_gone_screen()


def leave_a_gone_screen():
    """What stdout has not taken by now goes nowhere: Python would try once more as it ends, and end with 120, which is no code of ours."""
    try:
        sys.stdout.flush()
    except OSError:
        with contextlib.suppress(OSError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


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


def unbroken(work, tell):
    """Do the work to its end (to_its_end), and tell at the end that a stop came, with the work's exit code, which is given."""
    with to_its_end() as came:
        code = work()
        if came:
            tell("a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended", code)
    return code
