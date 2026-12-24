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

    def lost(self):
        """The connection was lost, or a try failed: wait and return True to try again, or False to give up."""
        raise NotImplementedError(format_duration)

    def back(self):
        """A try was answered: say so if the connection had been lost, and begin afresh."""
        raise NotImplementedError
