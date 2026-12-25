"""Tier 1: server-hours counts each moment once when jobs shared the card (PLAN.md, "card run --shares SERVICE"; Settled 267): jobs that ran at once have equal parts of it."""
import pytest
from hours_example import NOW, START, answer_text, at, job, state_json, usage_text

from servertools import hoursread, hourssum, hourswords

WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
HOUR = 3600


def answer(*uses, running=()):
    return hoursread.read_answer(answer_text(state=state_json(*running), usage=usage_text(*uses)), "/data/card-queue")


def shared(number, who, begin, end, taken=None):
    return job(number, who, begin, end, uses=["flash"], taken=at(taken or begin))


def of(report, who):
    [found] = [each for each in report["projects"] if each["who"] == who]
    return found["jobs"], found["busy"], found["loading"]


@WAITS
def test_two_jobs_at_once_are_one_hour_of_the_card():
    report = hourssum.count(answer(shared(1, "film", "14 10:00", "14 12:00"), shared(2, "voices", "14 11:00", "14 13:00")), None, None, 2.0)
    assert (report["total"]["busy"], report["total"]["idle"]) == (3 * HOUR, 30 * HOUR)
    assert of(report, "film") == of(report, "voices") == (1, 1.5 * HOUR, 0)
    [flash] = report["services"]
    assert (flash["jobs"], flash["busy"]) == (2, 3 * HOUR)


@WAITS
def test_three_at_once_and_one_that_gets_ready_meanwhile():
    report = hourssum.count(answer(shared(1, "film", "14 10:00", "14 13:00"), shared(2, "voices", "14 11:00", "14 13:00", taken="14 10:00"),
                                   shared(3, "lab", "14 12:00", "14 13:00")), None, None, None)
    assert report["total"]["busy"] + report["total"]["loading"] == 3 * HOUR
    assert of(report, "film") == (1, (0.5 + 0.5 + 1 / 3) * HOUR, 0)
    assert of(report, "voices") == (1, (0.5 + 1 / 3) * HOUR, 0.5 * HOUR)
    assert of(report, "lab") == (1, HOUR / 3, 0)


def test_jobs_one_after_another_keep_all_their_time():
    report = hourssum.count(answer(shared(1, "film", "14 10:00", "14 11:00"), shared(2, "voices", "14 11:00", "14 12:00")), None, None, None)
    assert of(report, "film") == of(report, "voices") == (1, HOUR, 0)


@WAITS
def test_all_the_jobs_running_now_are_counted_and_named():
    now = [{"id": number, "who": who, "command": ["x"], "state": "running", "started": at("15 07:00"), "taken": at("15 07:00"), "uses": ["flash"], "boot": START}
           for number, who in ((8, "film"), (9, "voices"))]
    report = hourssum.count(answer(running=now), None, None, None)
    assert report["to"] == NOW and report["total"]["busy"] == HOUR
    assert (report["running"], report["running_beside"]) == ({"id": 8, "who": "film"}, [{"id": 9, "who": "voices"}])
    assert "Jobs 8 (film) and 9 (voices) are running: counted to now." in hourswords.words("gex", report, "USD")


def test_one_job_running_is_said_as_before():
    now = {"id": 8, "who": "film", "command": ["x"], "state": "running", "started": at("15 07:00"), "taken": at("15 07:00"), "uses": [], "boot": START}
    report = hourssum.count(answer(running=[now]), None, None, None)
    assert "running_beside" not in report and "Job 8 (film) is running: counted to now." in hourswords.words("gex", report, "USD")


