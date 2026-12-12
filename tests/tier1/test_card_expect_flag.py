"""Tier 1: card run's --expect, read with the other arguments (Miao task 53; Settled 85, 86; PLAN.md "card run --expect").

A job's --limit is its ceiling; --expect is the time it is expected to take, which card uses for its size."""
import os

import pytest

from servertools import card


def parse_run(*extra, limit="10m"):
    return card.parse(["--dir", "x", "run", "--who", "film", "--name", "clip", "--limit", limit, *extra, "--", "true"])


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_reads_the_expected_time_in_seconds():
    assert parse_run("--expect", "2m").expect == 120


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_with_no_expect_the_expected_time_is_none():
    assert parse_run().expect is None


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_an_expected_time_equal_to_the_limit_is_taken():
    assert parse_run("--expect", "10m").expect == 600


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_refuses_an_expected_time_longer_than_the_limit():
    with pytest.raises(card.CardError) as caught:
        parse_run("--expect", "20m")
    assert (caught.value.code, caught.value.message) == (
        2, "card: --expect 20m is longer than --limit 10m: give the time the job is expected to take, at most its limit")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_refuses_an_expected_time_that_is_not_a_duration():
    with pytest.raises(card.CardError) as caught:
        parse_run("--expect", "soon")
    assert (caught.value.code, caught.value.message) == (
        2, "card: 'soon' is not a duration: give a number and s, m or h, such as 90s, 45m or 2h")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_the_words_for_a_longer_expected_time_give_both_as_card_writes_durations():
    with pytest.raises(card.CardError) as caught:
        parse_run("--expect", "90m", limit="1h")
    assert caught.value.message.startswith("card: --expect 1h30m is longer than --limit 1h:")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 53)")
def test_run_help_names_expect(capsys):
    assert card.main(["run", "--help"]) == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "--expect DURATION" in out
    assert "the time the job is expected to take" in out
