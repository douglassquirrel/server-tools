"""Tier 2: card keeps, for each job, the user that ran it (open question 152; Settled 238): `user`, the login name of `card run`'s own user, in the
job's entry of state.json and in its line among the ended, shown only by `card status --json`. A job queued by an older card has none, and
its ending line then has none either. The log of use and the plain status stay as they were."""
import json

import pytest
from conftest import START, card_main, ended_job, other_job, read_state, write_state
from test_card_ran_before_run import waiting_job
from test_card_usage import usage_lines

from servertools import card, cardjobs, cardstate


@pytest.fixture
def as_miao(monkeypatch):
    monkeypatch.setattr(cardjobs, "running_user", lambda: (1001, "miao"), raising=False)


def run_a_job(folder, clock, *command, code=0):
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "shot 3", "--limit", "10m", "--", *command) == code


def status(folder, clock, capfd, *flags):
    capfd.readouterr()
    assert card_main(clock, "--dir", str(folder), "status", *flags) == 0
    return capfd.readouterr().out


# cardjobs: the job's entry

def test_a_job_s_entry_names_the_user_card_run_runs_as(folder, clock, as_miao):
    run_a_job(folder, clock, "cp", str(folder / "state.json"), str(folder / "seen.json"))
    seen = json.loads((folder / "seen.json").read_text(encoding="utf-8"))["jobs"][0]
    assert (seen["state"], seen["who"], seen["user"]) == ("running", "film", "miao")


# cardstate: the line among the ended

def test_an_ended_job_keeps_its_user():
    state = {"jobs": [waiting_job(4, user="miao")], "ended": [], "reservation": None}
    cardstate.record_end(state, state["jobs"][0], 220.0, "ended", 0)
    assert state["ended"][0]["user"] == "miao"


def test_a_job_taken_off_before_it_started_keeps_its_user():
    state = {"jobs": [waiting_job(4, user="miao", state="waiting", started=None)], "ended": [], "reservation": None}
    cardstate.record_end(state, state["jobs"][0], 220.0, "stopped by card stop", None)
    assert state["ended"][0]["user"] == "miao"


def test_an_older_card_s_job_ends_with_no_user():
    state = {"jobs": [waiting_job(4)], "ended": [], "reservation": None}
    cardstate.record_end(state, state["jobs"][0], 220.0, "ended", 0)
    assert "user" not in state["ended"][0]


def test_a_job_put_back_in_the_queue_keeps_its_user(folder, clock):
    write_state(folder, [waiting_job(1, user="miao")], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock)
    assert read_state(folder)["jobs"][0]["user"] == "miao"


# the whole way, and where it shows

def test_a_job_run_to_its_end_shows_its_user_in_the_status_for_programs(folder, clock, capfd, as_miao):
    run_a_job(folder, clock, "true")
    assert [entry["user"] for entry in json.loads(status(folder, clock, capfd, "--json"))["ended"]] == ["miao"]


def test_the_status_for_programs_shows_the_user_of_the_jobs_running_and_waiting(folder, clock, capfd, stand_in_process):
    write_state(folder, [dict(other_job(1, stand_in_process), user="miao"),
                         dict(other_job(2, stand_in_process, state="waiting"), user="squirrel")])
    out = json.loads(status(folder, clock, capfd, "--json"))
    assert (out["running"]["user"], [job["user"] for job in out["waiting"]]) == ("miao", ["squirrel"])


def test_the_plain_status_does_not_show_the_user(folder, clock, capfd, stand_in_process):
    write_state(folder, [dict(other_job(1, stand_in_process), user="miao")], ended=[dict(ended_job(7), user="miao")])
    assert "miao" not in status(folder, clock, capfd)


def test_the_log_of_use_is_as_it_was(folder, clock, as_miao):
    clock.real_wait = 0           # as on a very busy machine: `true` has not ended yet when the clock is asked
    run_a_job(folder, clock, "true")
    assert usage_lines(folder) == [{"kind": "job", "who": "film", "id": 1, "from": START, "to": START, "name": "shot 3", "uses": [],
                                    "taken": START}]
