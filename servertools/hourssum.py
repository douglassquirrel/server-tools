"""server-hours' sums: the hours up, busy, loading and idle, by day, by project and by service, and what each cost. Pure: no clock, no server.
card runs one job at a time, so spans of jobs are added and never overlap. PLAN.md, "server-hours"."""
from servertools import hoursread


def day_spans(begin, end):
    """The days from begin to end, UTC, as (day, from, to), each cut to the two."""
    raise NotImplementedError


def seconds_in(begin, end, spans):
    """How many of the seconds from begin to end fall in the spans."""
    raise NotImplementedError


def count(answer, since, until, rate):
    """The report of what `read_answer` gave, for the time from since to until (each None or seconds), at rate an hour (or None)."""
    raise NotImplementedError(hoursread.up_spans)
