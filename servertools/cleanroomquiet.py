"""What cleanroom says when a step takes long: a program that waits for a drive that has stopped answering stands still, and cannot say so itself. PLAN.md, Settled 262."""
import sys
import threading

from servertools.stops import holding_stops

LIMIT = 60          # seconds without a step done


class Quiet:
    """Used around steps that may stand still: says so once for each step that takes longer than LIMIT. It changes nothing that the steps do."""

    def __init__(self, code, more=""):
        self.words = ("cleanroom: this has taken over a minute: the drive may not be answering. I go on waiting. If nothing comes for some minutes, switch the machine off and on again: "
                      f"nothing of the session stays on it, and {code} opens again as before{more}")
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

    def _watch(self):
        said = False
        while not self.ended:
            if self.done.wait(None if said else LIMIT):
                self.done.clear()
                said = False
            else:
                print(self.words, file=self.screen, flush=True)
                said = True
