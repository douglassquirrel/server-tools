"""Tier 2: a job that was lost (its card process went, or the machine did) has a line in card's log of use that says so, and card usage names it and counts none of its time (gardener's Request 30)."""
import json

import pytest
from conftest import START, card_main, end, other_job, write_state
from test_card_usage import usage_lines, write_usage

LOST = {"kind": "job", "who": "film", "id": 5, "from": START - 7200, "to": START - 60, "lost": True}
ENDED = {"kind": "job", "who": "film", "id": 6, "from": START - 600, "to": START}


def usage(clock, folder, *more):
    return card_main(clock, "--dir", str(folder), "usage", *more)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_of_a_job_that_went_says_that_it_is_lost(clock, folder, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    end(stand_in_process)
    clock.time += 3 * 3600
    card_main(clock, "--dir", str(folder), "release")
    [line] = usage_lines(folder)
    assert (line["id"], line.get("lost")) == (1, True)


def test_the_line_of_a_job_that_ended_does_not(clock, folder):
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--", "true")
    [line] = usage_lines(folder)
    assert "lost" not in line


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_names_a_lost_job_and_counts_none_of_its_time(clock, folder, capsys):
    write_usage(folder, LOST, ENDED, {**LOST, "id": 9, "who": "voices"})
    assert usage(clock, folder) == 0
    assert capsys.readouterr().out == ("Use of the card, finished jobs and reservations:\n"
                                       "  film: jobs 10m (1), reserved 0s (0)\n"
                                       "Not counted, as their end is not known: job 5 (film), job 9 (voices)\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_with_only_a_lost_job_names_it(clock, folder, capsys):
    write_usage(folder, LOST)
    assert usage(clock, folder) == 0
    assert capsys.readouterr().out == "No use of the card recorded yet.\nNot counted, as its end is not known: job 5 (film)\n"


def test_usage_since_names_a_lost_job_only_if_its_line_ends_after_that(clock, folder, capsys):
    write_usage(folder, {**LOST, "to": START - 9 * 3600, "from": START - 10 * 3600}, ENDED)
    assert usage(clock, folder, "--since", "2027-01-15") == 0
    assert "Not counted" not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_as_json_names_the_lost_jobs(clock, folder, capsys):
    write_usage(folder, LOST, LOST, ENDED)
    assert usage(clock, folder, "--json") == 0
    said = json.loads(capsys.readouterr().out)
    assert (said["by"]["film"]["jobs"], said["by"]["film"]["job_count"], said["lost"]) == (600, 1, [{"id": 5, "who": "film"}])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_as_json_says_that_none_was_lost(clock, folder, capsys):
    write_usage(folder, ENDED)
    usage(clock, folder, "--json")
    assert json.loads(capsys.readouterr().out)["lost"] == []
