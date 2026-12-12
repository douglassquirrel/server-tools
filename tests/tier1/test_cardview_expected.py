"""Tier 1: card-view's page gives the running job's expected end and, once past it, how far over it is (Miao task 59;
bernstein's Request 65; Settled 99; PLAN.md "card-view: the running job's expected end"). NOW is 08:00Z."""
import os

import pytest
from test_cardview_page import NOW, answer, empty_status, job, view

from servertools import cardview


def page_with(running=None, waiting=()):
    return view(cardview.read_answer(answer(status=empty_status(running=running, waiting=list(waiting))), ""))


def running(started, expect=None, **more):
    entry = job(7, who="voices", state="running", started=started, **more)
    if expect is not None:
        entry["expect"] = expect
    return entry


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 59)")
def test_a_running_job_with_an_expected_time_shows_when_it_should_end():
    html = page_with(running(NOW - 60, expect=180))
    assert "job 7 (voices) since 07:59Z, expected to end at 08:02Z, " in html


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 59)")
def test_a_running_job_past_its_expected_time_shows_how_far_over_it_is():
    html = page_with(running(NOW - 300, expect=180))
    assert "job 7 (voices) since 07:55Z, 2m over its expected 3m, " in html
    assert "expected to end" not in html


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 59)")
def test_at_its_expected_end_a_job_is_not_yet_over():
    html = page_with(running(NOW - 180, expect=180))
    assert "job 7 (voices) since 07:57Z, expected to end at 08:00Z, " in html
    assert "over its expected" not in html


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 59)")
def test_a_job_a_few_seconds_over_says_so_in_seconds():
    html = page_with(running(NOW - 225, expect=180))
    assert "job 7 (voices) since 07:56Z, 45s over its expected 3m, " in html


def test_a_running_job_without_an_expected_time_shows_neither():
    html = page_with(running(NOW - 300))
    assert "job 7 (voices) since 07:55Z, " in html
    assert "expected to end" not in html and "over its expected" not in html


def test_a_running_job_with_expect_null_from_the_server_shows_neither():
    html = page_with(dict(running(NOW - 300), expect=None))
    assert "expected to end" not in html and "over its expected" not in html


def test_a_waiting_job_shows_its_expected_time_beside_its_limit_and_no_end():
    waiting = dict(job(9, who="film", limit=1200), expect=180)
    html = page_with(waiting=[waiting])
    assert "limit 20m, expected 3m" in html
    assert "expected to end" not in html
