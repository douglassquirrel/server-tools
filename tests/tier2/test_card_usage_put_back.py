"""Tier 2: the time a job ran before it was stopped and put back in the queue (for a reservation, or for a short job by day) is written to
card's log of use, and card usage counts the job once however often it ran (open question 153, its last part; Squirrel, 23 December 2026)."""
import json

import pytest
from conftest import START, card_main, other_job, read_state, write_state
from test_card_ran_before_run import mark, reserve_once_begun, run_stoppable, waiting_job  # noqa: F401
from test_card_usage import usage_lines, write_usage

from servertools import card, cardjobs

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


@waiting
@pytest.mark.parametrize("requeued", [True, False])     # after a reservation; after giving way to a short job
def test_putting_a_job_back_logs_the_time_it_ran(folder, clock, requeued):
    write_state(folder, [waiting_job(1, started=START - 600)], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock, requeued=requeued)
    assert usage_lines(folder) == [{"kind": "job", "who": "film", "id": 1, "from": START - 600, "to": START}]
    assert read_state(folder)["jobs"][0]["started"] is None


def test_a_job_put_back_before_it_had_started_logs_nothing(folder, clock):
    write_state(folder, [waiting_job(1, started=None)], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock, requeued=False, ran=False)
    assert not (folder / "usage.log").exists()


@waiting
def test_a_job_that_ran_twice_has_a_line_for_each_time_and_the_reservation_between(clock, folder, mark, capsys):  # noqa: F811
    clock.at(3, reserve_once_begun(clock, folder, mark))
    assert run_stoppable(clock, folder) == 0
    lines = usage_lines(folder)
    assert sorted((use["kind"], use["who"]) for use in lines) == [("job", "film"), ("job", "film"), ("reservation", "ana")]
    first, second = [use for use in lines if use["kind"] == "job"]
    assert first["id"] == second["id"] == 1
    assert first["from"] == START and first["from"] < first["to"] <= second["from"] <= second["to"]


@waiting
def test_usage_adds_the_times_of_a_job_that_ran_twice_and_counts_it_once(clock, folder, capsys):
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START, "to": START + 600},
                {"kind": "job", "who": "film", "id": 1, "from": START + 1200, "to": START + 3000},
                {"kind": "job", "who": "film", "id": 2, "from": START + 3000, "to": START + 3600},
                {"kind": "job", "who": "voices", "id": 3, "from": START, "to": START + 60},
                {"kind": "reservation", "who": "film", "from": START, "to": START + 60},
                {"kind": "reservation", "who": "film", "from": START + 600, "to": START + 660})
    assert card_main(clock, "--dir", str(folder), "usage") == 0
    assert capsys.readouterr().out == (
        "Use of the card, finished jobs and reservations:\n"
        "  film: jobs 50m (2), reserved 2m (2)\n"
        "  voices: jobs 1m (1), reserved 0s (0)\n")


@waiting
def test_usage_as_json_counts_such_a_job_once_too(clock, folder, capsys):
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START, "to": START + 600},
                {"kind": "job", "who": "film", "id": 1, "from": START + 1200, "to": START + 1800})
    assert card_main(clock, "--dir", str(folder), "usage", "--json") == 0
    assert json.loads(capsys.readouterr().out)["by"] == {
        "film": {"jobs": 1200, "job_count": 1, "reserved": 0, "reservation_count": 0}}


def test_since_leaves_out_the_time_before_it_and_still_counts_the_job(clock, folder, capsys):
    day = 86400
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START - 2 * day, "to": START - 2 * day + 600},
                {"kind": "job", "who": "film", "id": 1, "from": START, "to": START + 600})
    assert card_main(clock, "--dir", str(folder), "usage", "--since", "2027-01-15") == 0
    assert "film: jobs 10m (1), reserved 0s (0)\n" in capsys.readouterr().out


def test_a_running_job_is_left_out_until_it_ends_or_is_put_back(clock, folder, capsys, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    assert card_main(clock, "--dir", str(folder), "usage") == 0
    assert capsys.readouterr().out == "No use of the card recorded yet.\n"
