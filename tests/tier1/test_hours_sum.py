"""Tier 1: server-hours' sums (hourssum.py), against a record added up by hand (tests/hours_example.py)."""
import pytest
from hours_example import BOOTS, NOW, USES, at, example, job

from servertools import hourssum

HOUR = 3600


def figures(up, busy, loading, rate=2.0):
    """The figures of these hours: seconds, and what each cost at the rate."""
    idle = up - busy - loading
    cost = None if rate is None else {"up": round(up * rate, 2), "busy": round(busy * rate, 2), "loading": round(loading * rate, 2),
                                      "idle": round(idle * rate, 2)}
    return {"up": round(up * HOUR), "busy": round(busy * HOUR), "loading": round(loading * HOUR), "idle": round(idle * HOUR), "cost": cost}


def kind(jobs, busy, loading, up, rate=2.0):
    """The figures of one project's or service's jobs."""
    return {"jobs": jobs, "busy": round(busy * HOUR), "loading": round(loading * HOUR),
            "cost": None if rate is None else round((busy + loading) * rate, 2), "share": round((busy + loading) / up, 4)}


# the small parts

def test_the_days_of_a_time():
    assert list(hourssum.day_spans(at("13 22:00"), at("15 08:00"))) == [
        ("2027-01-13", at("13 22:00"), at("14 00:00")), ("2027-01-14", at("14 00:00"), at("15 00:00")),
        ("2027-01-15", at("15 00:00"), at("15 08:00"))]


def test_a_time_that_ends_at_midnight_has_no_empty_day_after_it():
    assert list(hourssum.day_spans(at("13 00:00"), at("14 00:00"))) == [("2027-01-13", at("13 00:00"), at("14 00:00"))]
    assert list(hourssum.day_spans(at("13 00:00"), at("13 00:00"))) == []


def test_the_seconds_inside_the_spans():
    spans = [(100, 200), (300, 400)]
    assert hourssum.seconds_in(150, 350, spans) == 100
    assert hourssum.seconds_in(0, 1000, spans) == 200
    assert hourssum.seconds_in(200, 300, spans) == 0
    assert hourssum.seconds_in(350, 150, spans) == 0


# the whole report

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_whole_record():
    assert hourssum.count(example(), None, None, 2.0) == {
        "from": at("13 22:00"), "to": NOW, "record_begins": at("13 22:00"), "rate": 2.0,
        "days": [{"day": "2027-01-13", **figures(2, 0.5, 0)}, {"day": "2027-01-14", **figures(23, 3, 0.75)},
                 {"day": "2027-01-15", **figures(8, 1, 0)}],
        "total": figures(33, 4.5, 0.75),
        "projects": [{"who": "voices", **kind(2, 2.5, 0.5, 33)}, {"who": "film", **kind(2, 2, 0.25, 33)}],
        "services": [{"service": "alpha, beta", **kind(1, 1.5, 0.5, 33)}, {"service": "alpha", **kind(1, 1, 0.25, 33)},
                     {"service": "no service", **kind(1, 1, 0, 33)}, {"service": "not kept", **kind(1, 1, 0, 33)}],
        "stopped": [[at("14 03:00"), at("14 04:00")]],
        "running": {"id": 5, "who": "voices"}, "unended": [], "loading_not_kept": 1, "reserved": 1800, "unread": 0}


def test_a_job_put_back_is_one_job():
    [film] = [who for who in hourssum.count(example(), at("14 04:00"), None, None)["projects"] if who["who"] == "film"]
    assert (film["jobs"], film["busy"], film["loading"]) == (1, HOUR, 900)


def test_with_no_rate_there_is_no_cost():
    report = hourssum.count(example(), None, None, None)
    assert report["rate"] is None
    assert [day["cost"] for day in report["days"]] == [None, None, None]
    assert report["total"] == figures(33, 4.5, 0.75, rate=None)
    assert [who["cost"] for who in report["projects"] + report["services"]] == [None] * 6


def test_a_period_cuts_the_hours_and_the_jobs():
    report = hourssum.count(example(), at("14 00:00"), at("15 00:00"), 2.0)
    assert (report["from"], report["to"]) == (at("14 00:00"), at("15 00:00"))
    assert report["days"] == [{"day": "2027-01-14", **figures(23, 3, 0.75)}]
    assert report["total"] == figures(23, 3, 0.75)
    assert report["projects"] == [{"who": "voices", **kind(1, 1.5, 0.5, 23)}, {"who": "film", **kind(2, 1.5, 0.25, 23)}]
    assert (report["running"], report["reserved"], report["loading_not_kept"]) == (None, 0, 1)
    assert report["stopped"] == [[at("14 03:00"), at("14 04:00")]]


def test_a_stop_outside_the_period_is_not_listed_and_one_across_its_edge_is_cut():
    assert hourssum.count(example(), at("15 00:00"), None, None)["stopped"] == []
    assert hourssum.count(example(), at("14 03:30"), None, None)["stopped"] == [[at("14 03:30"), at("14 04:00")]]


def test_a_period_begins_where_the_record_does_and_ends_now():
    report = hourssum.count(example(), at("01 00:00"), at("31 00:00"), 2.0)
    assert (report["from"], report["to"], report["record_begins"]) == (at("13 22:00"), NOW, at("13 22:00"))
    assert report["total"] == figures(33, 4.5, 0.75)


def test_a_loading_that_began_before_the_period_is_cut():
    report = hourssum.count(example(), at("14 10:15"), at("14 11:00"), None)
    assert (report["total"]["busy"], report["total"]["loading"], report["total"]["idle"]) == (1800, 900, 0)


def test_a_day_with_no_job_is_all_idle():
    report = hourssum.count(dict(example(), uses=[], running=None), None, None, 2.0)
    assert report["days"][1] == {"day": "2027-01-14", **figures(23, 0, 0)}
    assert report["days"][1]["cost"]["idle"] == report["days"][1]["cost"]["up"] == 46.0
    assert (report["projects"], report["services"]) == ([], [])


def test_a_day_the_machine_was_stopped_is_listed_with_nothing():
    boots = [(at("11 10:00"), at("11 12:00")), (at("13 10:00"), at("13 12:00"))]
    report = hourssum.count(dict(example(), boots=boots, uses=[], running=None, now=at("13 12:00")), None, None, 2.0)
    assert [(day["day"], day["up"]) for day in report["days"]] == [("2027-01-11", 7200), ("2027-01-12", 0), ("2027-01-13", 7200)]
    assert report["days"][1] == {"day": "2027-01-12", **figures(0, 0, 0)}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_over_a_stop_of_the_machine_has_no_known_end_and_is_not_counted():
    lost = job(7, "film", "14 02:30", "14 04:30", name="lost", uses=[], taken=at("14 02:30"))
    total = hourssum.count(dict(example(), uses=[lost], running=None), None, None, None)["total"]
    assert (total["busy"], total["idle"]) == (0, 33 * HOUR)


def test_a_job_of_no_length_is_a_job_all_the_same():
    quick = job(7, "film", "14 05:00", "14 05:00", name="quick", uses=[], taken=at("14 05:00"))
    [film] = hourssum.count(dict(example(), uses=[quick], running=None), None, None, None)["projects"]
    assert (film["jobs"], film["busy"], film["share"]) == (1, 0, 0)


def test_projects_with_the_same_hours_are_in_the_order_of_their_names():
    uses = [job(number, who, f"14 0{number}:00", f"14 0{number}:30", uses=[], taken=at(f"14 0{number}:00"))
            for number, who in ((5, "voices"), (6, "film"), (7, "ana"))]
    report = hourssum.count(dict(example(), uses=uses, running=None), None, None, None)
    assert [who["who"] for who in report["projects"]] == ["ana", "film", "voices"]


@pytest.mark.parametrize(("since", "until"), [("20 00:00", None), (None, "10 00:00"), ("13 00:00", "13 21:00")])
def test_a_period_with_nothing_on_record(since, until):
    report = hourssum.count(example(), since and at(since), until and at(until), 2.0)
    assert (report["days"], report["projects"], report["services"], report["stopped"]) == ([], [], [], [])
    assert report["total"] == figures(0, 0, 0)
    assert (report["running"], report["record_begins"], report["to"]) == (None, at("13 22:00"), min(NOW, until and at(until) or NOW))


def test_the_lines_that_could_not_be_read_are_passed_on():
    assert hourssum.count(dict(example(), unread=3), None, None, None)["unread"] == 3


def test_the_answer_given_is_left_as_it_was():
    answer = example()
    hourssum.count(answer, at("14 00:00"), at("15 00:00"), 2.0)
    assert answer == example()
    assert (answer["boots"], answer["uses"]) == (BOOTS, USES)


def test_a_job_from_before_the_record_is_not_in_a_period_that_ends_before_it():
    early = job(1, "film", "12 23:00", "13 23:00", name="early", uses=[], taken=at("12 22:00"))
    report = hourssum.count(dict(example(), uses=[early], running=None), None, at("13 12:00"), 2.0)
    assert (report["days"], report["projects"], report["services"], report["loading_not_kept"]) == ([], [], [], 0)


def test_the_figures_are_in_the_order_they_are_read():
    report = hourssum.count(example(), None, None, 2.0)
    assert list(report["days"][0]) == ["day", "up", "busy", "loading", "idle", "cost"]
    assert list(report["projects"][0]) == ["who", "jobs", "busy", "loading", "cost", "share"]
    assert list(report["services"][0]) == ["service", "jobs", "busy", "loading", "cost", "share"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_whose_end_is_not_known_is_named_and_none_of_its_time_is_counted():
    left = {"id": 5, "who": "voices", "from": at("15 07:00")}
    report = hourssum.count(dict(example(), running=None, unended=left), None, None, 2.0)
    assert (report["running"], report["unended"]) == (None, [{"id": 5, "who": "voices"}])
    assert report["days"][-1] == {"day": "2027-01-15", **figures(8, 0, 0)}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_whose_end_is_not_known_is_named_only_if_it_began_before_the_period_s_end():
    left = {"id": 5, "who": "voices", "from": at("15 07:00")}
    assert hourssum.count(dict(example(), running=None, unended=left), None, at("15 00:00"), 2.0)["unended"] == []
