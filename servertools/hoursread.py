"""server-hours' question to the server and what its answer says: the machine's starts and ends, from its journal, and card's log of use with the
job running now. Reads only, on the server and here. PLAN.md, "server-hours"."""

JOINED = 300    # a gap of up to this many seconds between two starts is a restart, counted as up; a longer one is a stop


class Unreadable(Exception):
    """The answer cannot be counted from; the text says why, in plain words."""


def question(folder):
    """The shell command that asks the server everything at once, card's folder being `folder` there."""
    raise NotImplementedError


def read_answer(text, folder):
    """What the answer says: {"now", "boots", "uses", "unread", "running"}; Unreadable when it cannot be counted from."""
    raise NotImplementedError


def up_spans(boots, now):
    """The spans the machine was up and the gaps it was stopped, two lists of (from, to); the newest start lasts until now."""
    raise NotImplementedError
