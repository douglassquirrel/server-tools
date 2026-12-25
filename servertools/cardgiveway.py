"""card: a job queued with `card run --give-way DURATION` starts only when no job without the mark runs, waits, or has ended within that time (PLAN.md, "card run --give-way"; Settled 256). card has no
priorities: whoever is lower in the order marks its own jobs. A waiting job that the long-jobs window holds is not waited for, as it cannot start itself. The end of the last job without the mark is kept
in the state as `unmarked`: {"id", "ended"}."""
from servertools.cardbase import CardError, clock_time, parse_duration  # noqa: F401
from servertools.cardwindow import held  # noqa: F401

LONGEST = 86400


def parse_give_way(text):
    """The seconds that --give-way names, at most a day; None when the flag was not given."""
    raise NotImplementedError


def note_end(state, job, now):
    """Keep that a job without the mark has ended now, when it had begun."""
    raise NotImplementedError


def kept_back(state, conf, job, now):
    """Why a job that gives way may not start now, in words; None when it may, or has no mark."""
    raise NotImplementedError
