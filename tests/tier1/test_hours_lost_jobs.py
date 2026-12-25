"""Tier 1: server-hours and a job whose end is not known (gardener's Request 30): one that card's log marks as lost, and one in whose time the machine started again. It is named, and none of its time is counted."""
import pytest
from hours_example import USES, answer_text, at, example, job, usage_text

from servertools import hoursread, hourssum, hourswords

HOUR = 3600


def report(*uses, since=None, until=None, unended=None):
    return hourssum.count(dict(example(), uses=list(uses), running=None, unended=unended), since, until, 2.0)


def lost(number=7, begin="14 05:00", end="14 11:00", **facts):
    return job(number, "film", begin, end, name="lost", uses=[], taken=at(begin), **facts)


def busy(one):
    return (one["total"]["busy"], one["total"]["loading"], [who["who"] for who in one["projects"]], one["unended"])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_line_marked_as_lost_is_named_and_not_counted():
    assert busy(report(lost(lost=True))) == (0, 0, [], [{"id": 7, "who": "film"}])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("begin, end", [("14 02:30", "14 04:30"), ("14 00:30", "14 01:30"), ("14 03:59", "14 04:01")])
def test_an_old_line_with_a_start_of_the_machine_inside_it_has_no_known_end(begin, end):
    assert busy(report(lost(begin=begin, end=end))) == (0, 0, [], [{"id": 7, "who": "film"}])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("begin, end", [("14 04:00", "14 05:00"), ("14 02:00", "14 03:00"), ("14 05:00", "14 06:00")])
def test_an_old_line_with_no_start_inside_it_is_counted_as_before(begin, end):
    assert busy(report(lost(begin=begin, end=end))) == (HOUR, 0, ["film"], [])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_job_left_in_the_state_and_those_of_the_log_are_all_named_once_in_order():
    left = {"id": 9, "who": "voices", "from": at("15 07:00")}
    assert report(lost(8, lost=True), lost(7, lost=True), lost(7, "14 02:30", "14 04:30"), unended=left)["unended"] == [
        {"id": 7, "who": "film"}, {"id": 8, "who": "film"}, {"id": 9, "who": "voices"}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_lost_job_is_named_only_where_its_time_has_a_part_in_the_period():
    assert report(lost(lost=True), since=at("14 12:00"))["unended"] == []
    assert report(lost(lost=True), until=at("14 05:00"))["unended"] == []
    assert report(lost(lost=True), since=at("14 10:00"))["unended"] == [{"id": 7, "who": "film"}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_reservation_over_a_start_of_the_machine_is_counted_as_before():
    held = {"kind": "reservation", "who": "film", "from": at("14 02:30"), "to": at("14 04:30")}
    assert (report(held)["reserved"], report(held)["unended"]) == (HOUR, [])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_loading_that_is_not_kept_is_not_said_of_a_lost_job():
    old = {key: value for key, value in lost(lost=True).items() if key not in ("name", "uses", "taken")}
    assert report(old)["loading_not_kept"] == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_from_the_server_s_answer_to_the_words():
    answer = hoursread.read_answer(answer_text(usage=usage_text(*USES, lost(lost=True))), "/data/card-queue")
    said = hourswords.words("gex", hourssum.count(answer, None, None, 2.0), "USD")
    assert "Job 7 (film) has no known end, as the server or card stopped while it ran: none of that time is counted, so it is among the idle hours.\n" in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_called_running_that_began_before_the_machine_s_last_start_is_lost_and_not_running():
    left = job(5, "voices", "14 02:30", "15 08:00", name="try it", uses=[], taken=at("14 02:30"))
    said = hourssum.count(dict(example(), uses=[], running=left), None, None, 2.0)
    assert (said["running"], said["unended"], said["total"]["busy"]) == (None, [{"id": 5, "who": "voices"}], 0)
