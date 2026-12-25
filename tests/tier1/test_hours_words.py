"""Tier 1: server-hours' words (hourswords.py): the report of tests/hours_example.py's record, and each of its notes."""
import pytest
from hours_example import NOW, at

from servertools import hourswords

HOUR = 3600


def figures(up, busy, loading, idle, cost):
    keys = ("up", "busy", "loading", "idle")
    return {**{key: round(hours * HOUR) for key, hours in zip(keys, (up, busy, loading, idle))}, "cost": dict(zip(keys, cost)) if cost else None}


def report(**changes):
    """The report hourssum.count gives of the invented record, written out."""
    return {
        "from": at("13 22:00"), "to": NOW, "record_begins": at("13 22:00"), "rate": 2.0,
        "days": [{"day": "2027-01-13", **figures(2, 0.5, 0, 1.5, (4.0, 1.0, 0.0, 3.0))},
                 {"day": "2027-01-14", **figures(23, 3, 0.75, 19.25, (46.0, 6.0, 1.5, 38.5))},
                 {"day": "2027-01-15", **figures(8, 1, 0, 7, (16.0, 2.0, 0.0, 14.0))}],
        "total": figures(33, 4.5, 0.75, 27.75, (66.0, 9.0, 1.5, 55.5)),
        "projects": [{"who": "voices", "jobs": 2, "busy": 9000, "loading": 1800, "cost": 6.0, "share": 0.0909},
                     {"who": "film", "jobs": 2, "busy": 7200, "loading": 900, "cost": 4.5, "share": 0.0682}],
        "services": [{"service": "alpha, beta", "jobs": 1, "busy": 5400, "loading": 1800, "cost": 4.0, "share": 0.0606},
                     {"service": "not kept", "jobs": 1, "busy": 3600, "loading": 0, "cost": 2.0, "share": 0.0303}],
        "stopped": [[at("14 03:00"), at("14 04:00")]],
        "running": {"id": 5, "who": "voices"}, "unended": [], "loading_not_kept": 1, "reserved": 1800, "unread": 0, **changes}


WHOLE = """\
server-hours: gex, 2027-01-13 22:00Z to 2027-01-15 08:00Z, at 2.00 USD for each hour up (days are UTC)

day             up    USD   busy   USD  loading   USD    idle    USD
2027-01-13   2h00m   4.00  0h30m  1.00    0h00m  0.00   1h30m   3.00
2027-01-14  23h00m  46.00  3h00m  6.00    0h45m  1.50  19h15m  38.50
2027-01-15   8h00m  16.00  1h00m  2.00    0h00m  0.00   7h00m  14.00
total       33h00m  66.00  4h30m  9.00    0h45m  1.50  27h45m  55.50

project  jobs   busy  loading   USD  of the hours up
voices      2  2h30m    0h30m  6.00               9%
film        2  2h00m    0h15m  4.50               7%

services     jobs   busy  loading   USD  of the hours up
alpha, beta     1  1h30m    0h30m  4.00               6%
not kept        1  1h00m    0h00m  2.00               3%

Stopped, not counted: 2027-01-14 03:00Z to 2027-01-14 04:00Z (1h00m).
Job 5 (voices) is running: counted to now.
1 job has no loading time on record, from before card kept it: its loading counts as idle.
"not kept" is the jobs from before card kept a job's services.
The card was reserved for 0h30m: while no job ran, that counts as idle.
Not counted: disks, and whatever else the provider bills for. Only its bill says.
"""


@pytest.mark.parametrize(("seconds", "said"), [(0, "0h00m"), (59, "0h00m"), (60, "0h01m"), (3600, "1h00m"), (91499, "25h24m"),
                                               (360000, "100h00m")])
def test_hours_and_minutes(seconds, said):
    assert hourswords.hm(seconds) == said


def test_a_table_is_lined_up_with_no_spaces_at_the_ends():
    assert hourswords.table([["a", "one", "2"], ["long name", "1", "three"]]) == ["a          one      2", "long name    1  three"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_whole_report():
    assert hourswords.words("gex", report(), "USD") == WHOLE


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_no_rate_there_are_hours_only():
    bare = figures(2, 0.5, 0, 1.5, None)
    said = hourswords.words("gex", report(rate=None, days=[{"day": "2027-01-13", **bare}], total=bare, stopped=[], running=None,
                                          loading_not_kept=0, reserved=0,
                                          projects=[{"who": "film", "jobs": 1, "busy": 1800, "loading": 0, "cost": None, "share": 0.25}],
                                          services=[{"service": "alpha", "jobs": 1, "busy": 1800, "loading": 0, "cost": None,
                                                     "share": 0.25}]), None)
    assert said == """\
server-hours: gex, 2027-01-13 22:00Z to 2027-01-15 08:00Z (days are UTC)

day            up   busy  loading   idle
2027-01-13  2h00m  0h30m    0h00m  1h30m
total       2h00m  0h30m    0h00m  1h30m

project  jobs   busy  loading  of the hours up
film        1  0h30m    0h00m              25%

services  jobs   busy  loading  of the hours up
alpha        1  0h30m    0h00m              25%

The server's settings have no hourly_cost: hours only.
"""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_no_job_there_are_no_tables_of_jobs():
    said = hourswords.words("gex", report(projects=[], services=[], stopped=[], running=None, loading_not_kept=0, reserved=0), "USD")
    assert "project" not in said and "services" not in said and "not kept" not in said
    assert "\n\ncard ran no job in that time.\nNot counted: " in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_plural_and_each_list():
    stopped = [[at("14 03:00"), at("14 04:00")], [at("14 05:00"), at("14 05:10")]]
    said = hourswords.words("gex", report(stopped=stopped, loading_not_kept=3, unread=2), "USD")
    assert ("Stopped, not counted: 2027-01-14 03:00Z to 2027-01-14 04:00Z (1h00m); 2027-01-14 05:00Z to 2027-01-14 05:10Z (0h10m).\n") in said
    assert "3 jobs have no loading time on record, from before card kept it: their loading counts as idle.\n" in said
    assert "2 lines of card's log of use could not be read and are left out.\n" in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_line_that_could_not_be_read():
    assert "1 line of card's log of use could not be read and is left out.\n" in hourswords.words("gex", report(unread=1), "USD")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_period_asked_for_that_begins_before_the_record():
    said = hourswords.words("gex", report(asked_from=at("10 00:00")), "USD")
    assert "The server's record of its starts begins at 2027-01-13 22:00Z: its hours before that are not known.\n" in said
    assert "record of its starts" not in hourswords.words("gex", report(asked_from=at("13 23:00")), "USD")
    assert "record of its starts" not in WHOLE


def test_a_period_with_nothing_on_record():
    empty = report(days=[], projects=[], services=[], stopped=[], running=None, loading_not_kept=0, reserved=0)
    assert hourswords.words("gex", empty, "USD") == (
        "server-hours: gex has nothing on record in that time: the record of its starts begins at 2027-01-13 22:00Z.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_whose_end_is_not_known_is_said_and_not_counted():
    said = hourswords.words("gex", report(running=None, unended=[{"id": 5, "who": "voices"}, {"id": 6, "who": "film"}]), "USD")
    for job in ("Job 5 (voices)", "Job 6 (film)"):
        assert f"{job} has no known end, as the server or card stopped while it ran: none of that time is counted, so it is among the idle hours.\n" in said
    assert "is running: counted to now" not in said
