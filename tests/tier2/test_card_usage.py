"""Tier 2: card keeps a log of who used the card and for how long, and card usage sums it."""
import json

import pytest
from conftest import START, STUBS, card_main, end, other_job, write_state

RECORD = str(STUBS / "record-args")


def usage_lines(folder):
    path = folder / "usage.log"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_usage(folder, *entries):
    (folder / "usage.log").write_text("".join(json.dumps(e) + "\n" for e in entries),
                                      encoding="utf-8")


def test_a_job_that_ran_is_logged_with_its_start_and_end(clock, folder):
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--",
              "sleep", "300")
    [entry] = usage_lines(folder)
    assert (entry["kind"], entry["who"], entry["id"], entry["from"]) == ("job", "film", 1, START)
    assert START + 10 <= entry["to"] < START + 12


def test_a_released_reservation_is_logged_from_when_it_began(clock, folder):
    card_main(clock, "--dir", str(folder), "reserve", "2h", "--who", "film")
    clock.time += 1800
    card_main(clock, "--dir", str(folder), "release")
    assert usage_lines(folder) == [
        {"kind": "reservation", "who": "film", "from": START, "to": START + 1800}]


def test_a_reservation_that_ran_out_is_logged_to_its_end_when_card_next_writes(clock, folder,
                                                                                record):
    card_main(clock, "--dir", str(folder), "reserve", "30m", "--who", "film")
    clock.time += 3600
    clock.real_wait = 5
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "voices", "--limit", "1m", "--", RECORD)
    entries = usage_lines(folder)
    assert entries[0] == {"kind": "reservation", "who": "film", "from": START, "to": START + 1800}
    assert (entries[1]["kind"], entries[1]["who"]) == ("job", "voices")


def test_the_holder_reserving_again_keeps_when_it_began(clock, folder):
    card_main(clock, "--dir", str(folder), "reserve", "30m", "--who", "film")
    clock.time += 600
    card_main(clock, "--dir", str(folder), "reserve", "1h", "--who", "film")
    clock.time += 600
    card_main(clock, "--dir", str(folder), "release")
    assert usage_lines(folder) == [
        {"kind": "reservation", "who": "film", "from": START, "to": START + 1200}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_gone_job_that_had_started_is_logged(clock, folder, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    end(stand_in_process)
    card_main(clock, "--dir", str(folder), "release")
    assert usage_lines(folder) == [
        {"kind": "job", "who": "film", "id": 1, "from": START - 30, "to": START, "lost": True}]


def test_usage_sums_jobs_and_reservations_by_name(clock, folder, capsys):
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START, "to": START + 3000},
                {"kind": "job", "who": "film", "id": 2, "from": START, "to": START + 1800},
                {"kind": "reservation", "who": "film", "from": START, "to": START + 7200},
                {"kind": "job", "who": "voices", "id": 3, "from": START, "to": START + 600})
    assert card_main(clock, "--dir", str(folder), "usage") == 0
    assert capsys.readouterr().out == (
        "Use of the card, finished jobs and reservations:\n"
        "  film: jobs 1h20m (2), reserved 2h (1)\n"
        "  voices: jobs 10m (1), reserved 0s (0)\n")


def test_usage_since_a_date_counts_only_the_time_after_it(clock, folder, capsys):
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START - 9 * 3600, "to": START + 1800},
                {"kind": "job", "who": "film", "id": 2, "from": START - 10 * 3600, "to": START - 9 * 3600})
    assert card_main(clock, "--dir", str(folder), "usage", "--since", "2027-01-15") == 0
    assert capsys.readouterr().out == (
        "Use of the card since 2027-01-15, finished jobs and reservations:\n"
        "  film: jobs 8h30m (1), reserved 0s (0)\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_as_json(clock, folder, capsys):
    write_usage(folder, {"kind": "reservation", "who": "film", "from": START, "to": START + 60})
    card_main(clock, "--dir", str(folder), "usage", "--json")
    assert json.loads(capsys.readouterr().out) == {
        "since": None, "lost": [],
        "by": {"film": {"jobs": 0, "job_count": 0, "reserved": 60, "reservation_count": 1}}}


def test_usage_with_nothing_recorded_says_so(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "usage") == 0
    assert capsys.readouterr().out == "No use of the card recorded yet.\n"


def test_usage_refuses_a_date_it_cannot_read(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "usage", "--since", "yesterday") == 2
    assert capsys.readouterr().err == (
        "card: --since 'yesterday' is not a date: give it as YYYY-MM-DD, such as 2026-12-07\n")
