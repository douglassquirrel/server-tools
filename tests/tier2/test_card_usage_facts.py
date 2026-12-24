"""Tier 2: card's log of use keeps three more facts of each job: its name, the services it uses, and `taken`, when card took it off the queue,
before its services loaded (`from` stays the start of its command, so `from` less `taken` is the loading). server-hours reads them. A job that
lacks a fact, queued by an older card, has its line without it. PLAN.md, "server-hours", part 1."""
import pytest
from conftest import START, card_main, end, other_job, write_state
from test_card_ran_before_run import mark, reserve_once_begun, run_stoppable, waiting_job  # noqa: F401
from test_card_service_wait_gives_way import (  # noqa: F401
    marks,
    picture_done_and_alpha_up_at,
    read_job,
    short_job_at,
    slow,
)
from test_card_start_used import up_at
from test_card_usage import usage_lines, write_usage

from servertools import card, cardjobs, cardstate

WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")


def film_jobs(folder):
    return [use for use in usage_lines(folder) if use["kind"] == "job"]


# cardstate: job_use, and record_end's line

@WAITS
def test_job_use_is_the_line_with_every_fact_the_job_has():
    job = {"id": 4, "who": "film", "command": ["make"], "started": 160.0, "taken": 100.0, "name": "shot 3", "uses": ["alpha", "beta"],
           "keeps": ["gamma"]}
    assert cardstate.job_use(job, 220.0) == {"kind": "job", "who": "film", "id": 4, "from": 160.0, "to": 220.0, "name": "shot 3",
                                             "uses": ["alpha", "beta"], "taken": 100.0}


@WAITS
def test_job_use_leaves_out_a_fact_the_job_does_not_have():
    assert cardstate.job_use({"id": 4, "who": "film", "started": 160.0}, 220.0) == {
        "kind": "job", "who": "film", "id": 4, "from": 160.0, "to": 220.0}
    assert "taken" not in cardstate.job_use({"id": 4, "who": "film", "started": 160.0, "uses": [], "name": None}, 220.0)


@WAITS
def test_job_use_keeps_an_empty_list_of_services_for_a_job_that_uses_none():
    assert cardstate.job_use({"id": 4, "who": "film", "started": 160.0, "uses": []}, 220.0)["uses"] == []


@WAITS
def test_a_gone_job_is_logged_with_its_facts(clock, folder, stand_in_process):
    write_state(folder, [dict(other_job(1, stand_in_process), name="shot 3", uses=["alpha"], taken=START - 90)])
    end(stand_in_process)
    card_main(clock, "--dir", str(folder), "release")
    assert usage_lines(folder) == [{"kind": "job", "who": "film", "id": 1, "from": START - 30, "to": START, "name": "shot 3",
                                    "uses": ["alpha"], "taken": START - 90}]


# cardjobs: taken is set when the job's turn comes, and put_back's line has the facts too

@WAITS
def test_a_job_put_back_is_logged_with_its_facts(folder, clock):
    write_state(folder, [waiting_job(1, started=START - 600, taken=START - 700, name="shot 3", uses=["alpha"])], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock)
    assert usage_lines(folder) == [{"kind": "job", "who": "film", "id": 1, "from": START - 600, "to": START, "name": "shot 3",
                                    "uses": ["alpha"], "taken": START - 700}]


@WAITS
def test_the_loading_of_a_job_s_service_is_the_time_between_taken_and_from(clock, slow, marks):  # noqa: F811
    up_at(clock, marks, 60, "alpha")
    assert read_job(clock, slow, "bob", "--stoppable") == 0     # a long job that cannot be stopped would wait for the night
    [line] = film_jobs(slow)
    assert (line["who"], line["name"], line["uses"], line["taken"]) == ("bob", "read", ["alpha"], START)
    assert START + 60 <= line["from"] <= START + 64
    assert line["from"] <= line["to"]


@WAITS
def test_a_job_that_uses_no_service_is_taken_when_it_starts(clock, folder):
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--", "true") == 0
    [line] = film_jobs(folder)
    assert (line["name"], line["uses"], line["taken"], line["from"]) == ("test job", [], START, START)


@WAITS
def test_a_job_that_ran_twice_has_a_taken_of_its_own_each_time(clock, folder, mark):  # noqa: F811
    clock.at(3, reserve_once_begun(clock, folder, mark))
    assert run_stoppable(clock, folder) == 0
    first, second = film_jobs(folder)
    assert first["taken"] == START
    assert first["to"] <= second["taken"] <= second["from"]


@WAITS
def test_a_job_that_gave_way_while_its_service_loaded_has_that_time_and_then_its_own(clock, slow, marks, stand_in_process):  # noqa: F811
    short_job_at(clock, slow, 5, stand_in_process)
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "bob", "--stoppable") == 0
    first, second = [line for line in film_jobs(slow) if line["who"] == "bob"]
    assert (first["taken"], first["from"]) == (START, START)     # its command never ran: the whole time is in from and to
    assert second["taken"] >= first["to"]


# what reads the log is unchanged by them

def test_card_usage_says_the_same_of_a_line_with_the_facts_and_one_without(clock, folder, capsys):
    write_usage(folder,
                {"kind": "job", "who": "film", "id": 1, "from": START, "to": START + 600},
                {"kind": "job", "who": "film", "id": 2, "from": START + 900, "to": START + 1500, "name": "shot 3", "uses": ["alpha"],
                 "taken": START + 600})
    assert card_main(clock, "--dir", str(folder), "usage") == 0
    assert capsys.readouterr().out == "Use of the card, finished jobs and reservations:\n  film: jobs 20m (2), reserved 0s (0)\n"
