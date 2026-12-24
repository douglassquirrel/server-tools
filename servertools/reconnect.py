"""Trying again after a lost connection to a server: when, for how long, and what is said. Its clock is given; it opens no connection itself.
PLAN.md, "Request 17: surviving a dropped connection"."""

from servertools.cardbase import format_duration

PAUSES = (5, 10, 20, 30)    # seconds before each new try; the last goes on
GIVE_UP = 1800              # seconds without a connection before giving up
GAP_CAP = 120               # a longer time between two tries is a Mac that slept: it counts as this much
SAY_EACH = 10               # after the second, each tenth try is said


class Link:
    """The connection to one server: told of every try, it says when to try again and when to give up."""

    def __init__(self, prog, name, clock, say):
        """prog begins each line; clock has now() and sleep(seconds); say takes one line of text."""
        self.prog, self.name, self.clock, self.say = prog, name, clock, say
        self.down_for = None    # seconds without a connection, or None while there is one
        self.tries = 0          # tries since the connection was lost
        self.last = None        # when it was last told of a try

    def _count(self):
        """Update down_for with the time since last call to lost, capped at GAP_CAP."""
        now = self.clock.now()
        if self.down_for is None:
            self.down_for = 0.0
        else:
            delta = min(now - self.last, GAP_CAP)
            self.down_for += delta
        self.last = now

    def _words(self, pause):
        """Return the line to say for this try, or None if nothing should be said."""
        if self.tries == 1:
            return (f"{self.prog}: the connection to {self.name} was lost: "
                    f"trying again in {format_duration(pause)}.")
        elif self.tries == 2:
            base = (f"{self.prog}: {self.name} does not answer yet, after "
                    f"{format_duration(self.down_for)}: trying again in "
                    f"{format_duration(pause)}.")
            return base + self.FIREWALL
        elif self.tries % SAY_EACH == 0:
            return (f"{self.prog}: {self.name} does not answer yet, after "
                    f"{format_duration(self.down_for)}: trying again in "
                    f"{format_duration(pause)}.")
        return None

    FIREWALL = (" If this Mac has changed networks, the server's firewall may be keeping it out "
                "(vmiao-server let-me-in, for a server on AWS; for any other, a rule for the Mac's new address).")

    def lost(self):
        """The connection was lost, or a try failed: wait and return True to try again, or False to give up."""
        self._count()
        self.tries += 1

        if self.down_for >= GIVE_UP:
            text = (f"{self.prog}: no connection to {self.name} for "
                    f"{format_duration(self.down_for)}: giving up.")
            self.say(text)
            return False

        idx = self.tries - 1
        pause = PAUSES[idx] if idx < len(PAUSES) else PAUSES[-1]

        text = self._words(pause)
        if text is not None:
            self.say(text)

        self.clock.sleep(pause)
        return True

    def back(self):
        """A try was answered: say so if the connection had been lost, and begin afresh."""
        if self.down_for is None:
            return
        now = self.clock.now()
        total = self.down_for + min(now - self.last, GAP_CAP)
        text = f"{self.prog}: connected to {self.name} again, after {format_duration(total)}."
        self.say(text)
        self.down_for = None
        self.last = None
        self.tries = 0
