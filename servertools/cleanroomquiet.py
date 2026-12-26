"""How a line of cleanroom's goes to the screen, and what it says when a step takes long: a program that waits for a drive that has stopped answering stands still, and cannot say so itself. PLAN.md, Settled 262."""
import contextlib
import sys
import threading

from servertools import serverreadonly, serversensors
from servertools.stops import holding_stops
from servertools.workbackup import size_words
from servertools.workbackupdrive import shown

LIMIT = 60          # seconds without a step done
AGAIN, AGAIN_WORDS = 300, "5 minutes"          # and from one line to the next while a drive is written out


def put(words, screen):
    """Write a line, whole at once, so that the lines of two threads do not run into each other. What the screen cannot show is written out, and a terminal that is gone cuts nothing off: the drive is locked all the same."""
    encoding = getattr(screen, "encoding", None) or "utf-8"
    with contextlib.suppress(OSError):
        screen.write(shown(words).encode(encoding, "backslashreplace").decode(encoding) + "\n")
        screen.flush()


class Quiet:
    """Used around steps that may stand still: says so once for each step that takes longer than LIMIT; while a drive is written out, again every AGAIN, with how much is left. It changes nothing that the steps do."""

    def __init__(self, code, more="", after=None):
        """after: what may be done once the machine was switched off and on again."""
        self.code = code
        self.usual = ("cleanroom: this has taken over a minute: the drive may not be answering. I go on waiting. If nothing comes for some minutes, switch the machine off and on again: "
                      f"nothing of the session stays on it, and {after or f'{code} opens again as before'}{more}")
        self.saying = (self.usual, None)    # the words of a step's first line, and what makes them where how much waits to be written is known
        self.screen = sys.stdout            # kept from the beginning: close hides card's own words by putting another in its place
        self.done, self.ended = threading.Event(), False
        self.watcher = threading.Thread(target=self._watch, daemon=True)

    def __enter__(self):
        with holding_stops():               # a thread holds what its maker held: a stop that is held during a step would else be given to this one, and heard in the middle of the step
            self.watcher.start()
        return self

    def __exit__(self, *_):
        self.ended = True
        self.done.set()
        self.watcher.join()

    def heard(self):
        """A step was done: the next has its own minute."""
        self.done.set()

    def _say_from_now(self, words, counted=None):
        self.saying = (words, counted)
        self.heard()

    def until_written_out(self):
        """From now on, until a `writing` has ended: what was written may still wait in memory. Writing it out may take minutes and be well, and whoever switched off before would lose it. How much waits is said where the machine tells it: a number that goes down says "wait" better than any words."""
        not_yet = (f"cleanroom: this has taken over a minute: not all that was written may be on {self.code} yet, and a slow drive takes long: "
                   "do not switch the machine off, and do not unplug it. ")
        then = "switch the machine off then, and look at its files when it is open again"
        self._say_from_now(f"{not_yet}If nothing comes for an hour, it does not answer: {then}",
                           lambda left: (f"{not_yet}{size_words(left)} wait in the machine's memory to be written, to this drive or another: every {AGAIN_WORDS} I say how much is left. "
                                         f"If it has not gone down for an hour, the drive does not answer: {then}"))

    @contextlib.contextmanager
    def writing(self):
        """Around the step that writes out what waits in memory."""
        self.until_written_out()
        try:
            yield
        finally:
            self._say_from_now(self.usual)

    def is_gone(self):
        """From now on: the drive was pulled out, so nothing is to be waited for on it."""
        self._say_from_now(f"cleanroom: this has taken over a minute: {self.code} is there no more, and what is left to do goes on: wait for the last line")

    def _line(self, before):
        """What is to be said now, and how much waits to be written (None: no matter of this step, or not known). before: how much waited at this step's last line; None at its first."""
        words, counted = self.saying
        left = serversensors.unwritten(serverreadonly.ROOT) if counted else None
        if before is None:
            return (words if left is None else counted(left)), left
        if left is None:
            return None, None
        return f"cleanroom: {size_words(left)} still wait in memory to be written ({size_words(before)} the last time): as long as it goes down, the drive takes it: go on waiting", left

    def _watch(self):
        wait, before = LIMIT, None
        while not self.ended:
            if self.done.wait(wait):
                self.done.clear()
                wait, before = LIMIT, None
                continue
            line, before = self._line(before)
            if line:
                put(line, self.screen)
            wait = None if before is None else AGAIN
