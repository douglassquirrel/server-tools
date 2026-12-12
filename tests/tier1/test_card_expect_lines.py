"""Tier 1: how card speaks of a job's expected time (Miao tasks 55 and 56; Settled 85, 86; PLAN.md "card run --expect"):
the job line in card status, the record of a job's end, and its ending line when it ran over."""
import os

import pytest

from servertools.cardstate import ending_line, record_end
from servertools.cardstatus import job_line

START = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def job(expect=None, limit=600, **extra):
    return {"id": 4, "who": "film", "command": ["make", "it now"], "limit": limit, "stoppable": False,
            "added": START - 60, "state": "waiting", "pid": 1, "started": None, "requeued": False, "name": None,
            "uses": [], "keeps": [], "size": expect or limit, "expect": expect, **extra}


def ended(how="ended", took=2400, expect=None, code=0):
    return {"id": 4, "who": "film", "command": ["make", "it now"], "exit": code, "how": how,
            "started": START - 60 - took, "ended": START - 60, "name": None, "expect": expect}


# Task 55: the job line in card status

@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 55)")
def test_the_job_line_gives_the_expected_time_after_the_limit():
    assert job_line(job(expect=120)) == "limit 10m, expected 2m, cannot be stopped: make 'it now'"


def test_the_job_line_with_no_expected_time_is_as_before():
    assert job_line(job()) == "limit 10m, cannot be stopped: make 'it now'"


def test_the_job_line_of_a_job_queued_before_expected_times_were_kept_is_as_before():
    old = job()
    del old["expect"]
    assert job_line(old) == "limit 10m, cannot be stopped: make 'it now'"


# Task 56: the record of a job's end, and its ending line

@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 56)")
def test_the_record_of_a_jobs_end_keeps_its_expected_time():
    running = job(expect=180, state="running", started=START - 900)
    state = {"next": 5, "jobs": [running], "reservation": None, "ended": [], "reserve_queue": []}
    record_end(state, running, START, "ended", 0)
    assert state["ended"][0]["expect"] == 180


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 56)")
def test_the_record_of_a_jobs_end_with_no_expected_time_keeps_none():
    running = job(state="running", started=START - 900)
    state = {"next": 5, "jobs": [running], "reservation": None, "ended": [], "reserve_queue": []}
    record_end(state, running, START, "ended", 0)
    assert state["ended"][0]["expect"] is None


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 56)")
def test_a_job_that_ran_past_its_expected_time_says_so():
    assert ending_line(ended(took=840, expect=180)) == (
        "job 4 (film) ended at 07:59Z with exit 0 after 14m, over its expected 3m: make 'it now'")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 56)")
def test_a_job_stopped_at_its_limit_past_its_expected_time_says_so():
    assert ending_line(ended(how="stopped at limit", took=600, expect=120, code=143)) == (
        "job 4 (film) stopped at its limit at 07:59Z after 10m, over its expected 2m: make 'it now'")


def test_a_job_that_ended_within_its_expected_time_says_nothing_more():
    assert ending_line(ended(took=120, expect=180)) == "job 4 (film) ended at 07:59Z with exit 0 after 2m: make 'it now'"


def test_a_job_that_ended_exactly_at_its_expected_time_says_nothing_more():
    assert ending_line(ended(took=180, expect=180)) == "job 4 (film) ended at 07:59Z with exit 0 after 3m: make 'it now'"


def test_an_ending_with_no_expected_time_is_as_before():
    assert ending_line(ended(took=2400)) == "job 4 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'"


def test_an_ending_recorded_before_expected_times_were_kept_is_as_before():
    old = ended(took=2400)
    del old["expect"]
    assert ending_line(old) == "job 4 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'"
