"""Tier 2: a job queued with --expect keeps its expected time, and its size starts from it (Miao task 54; Settled 85,
86; PLAN.md "card run --expect"). START is 08:00Z, so LONG_WINDOW=00:00-06:30 is shut."""
import os

import pytest
from conftest import card_main, other_job, write_state
from test_card_window_runs import (
    state_while_waiting,
    waits,  # noqa: F401 (the fixture: a service alpha whose WAIT is 10m, not loaded)
    with_window,
)


def run(clock, folder, *extra, limit="2m"):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "clip", "--limit", limit, *extra,
                     "--", "true")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 54)")
@pytest.mark.usefixtures("waits")
def test_a_job_keeps_its_expected_time_and_its_size_starts_from_it(clock, folder, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    seen = {}
    state_while_waiting(clock, folder, stand_in_process, seen)
    assert run(clock, folder, "--expect", "1m", "--uses", "alpha", limit="20m") == 0
    assert [(job["expect"], job["size"]) for job in seen["jobs"] if job["id"] == 2] == [(60, 660)]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 54)")
@pytest.mark.usefixtures("waits")
def test_a_job_with_no_expected_time_keeps_none_and_its_size_starts_from_its_limit(clock, folder,
                                                                                  stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    seen = {}
    state_while_waiting(clock, folder, stand_in_process, seen)
    assert run(clock, folder, "--uses", "alpha", limit="20m") == 0
    assert [(job["expect"], job["size"]) for job in seen["jobs"] if job["id"] == 2] == [(None, 1800)]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 54)")
def test_a_long_limit_with_a_short_expected_time_is_not_held_for_the_window(clock, folder, tmp_path):
    with_window(folder)
    ran = tmp_path / "ran"
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "clip", "--limit", "2h", "--expect",
                     "5m", "--no-wait", "--", "touch", str(ran)) == 0
    assert ran.exists()


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 54)")
def test_a_long_expected_time_is_held_for_the_window_as_a_long_limit_is(clock, folder, capsys):
    with_window(folder)
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "clip", "--limit", "2h", "--expect",
                     "1h", "--no-wait", "--", "true") == 121
    assert capsys.readouterr().err == (
        "card: job 1 cannot start now: held for the long-jobs window, 00:00Z to 06:30Z. It was not queued.\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 54)")
def test_a_dry_run_says_the_expected_time(clock, folder, capsys):
    assert run(clock, folder, "--expect", "1m", "--dry-run", limit="10m") == 0
    assert capsys.readouterr().out == (
        "card: would queue job 1 for film: true (limit 10m, expected 1m, cannot be stopped); nothing ahead of it.\n")


def test_a_dry_run_with_no_expected_time_says_as_before(clock, folder, capsys):
    assert run(clock, folder, "--dry-run", limit="10m") == 0
    assert capsys.readouterr().out == (
        "card: would queue job 1 for film: true (limit 10m, cannot be stopped); nothing ahead of it.\n")
