"""Tier 2: the check card makes when a job is queued (test_card_silent_record.py) passes over a service that a job running now is still starting.

Seen on a real server on 23 December 2026: one job was starting a service (card writes the service on its loaded record before START, and a big
model takes minutes to answer); another job was queued a few seconds later, asked HEALTH of everything on the record, got no answer twice from the
service still starting, and said "is gone (HEALTH says nothing answers): taken off the loaded record". Status then showed the service as "not started
by card": the record had lost which job started it and since when.

So card marks the job while it starts a service (`starting`, the service's name, in the job's entry of the record; taken away when the service
answers or the start fails), and the check at queue time leaves alone a service named so by a job that is running. A mark names one service only;
every other silent service is taken off as before.

The services are invented, as in test_card_gone.py."""
# ruff: noqa: F811  (fixtures imported from other test files are used as arguments)
import json
import os
import shlex

import pytest
from conftest import card_main, end, other_job, read_state, stand_in_process, write_state  # noqa: F401  (fixtures)
from test_card_gone import gone_lines, marks, service, services, write_service  # noqa: F401  (fixtures)

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


def another_job_is_starting(folder, process, name):
    """The record as another card process leaves it while its job 1 starts `name`: the job running and marked, the service on the loaded record."""
    job = other_job(1, process)
    job["starting"] = name
    write_state(folder, jobs=[job])
    state = read_state(folder)
    state["loaded"] = {"alpha": {"since": 1_799_999_990.0, "job": 1}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def run(clock, folder, *job, uses=None, keeps=None):
    extra = (["--uses", uses] if uses else []) + (["--keeps", keeps] if keeps else [])
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra, "--", *job)


def the_other_job_ends(clock, marks, process, after=10):
    """After `after` seconds the service answers and the other card process has gone, so that the job queued behind it gets its turn."""
    def action():
        (marks / "alpha.up").touch()
        end(process)
    clock.at(after, action)


@waiting
def test_a_service_another_running_job_is_still_starting_stays_on_the_record(clock, folder, services, marks, stand_in_process, capsys):
    another_job_is_starting(folder, stand_in_process, "alpha")      # alpha does not answer yet
    the_other_job_ends(clock, marks, stand_in_process)
    assert run(clock, folder, "true", keeps="alpha") == 0
    assert gone_lines(capsys.readouterr().err) == []
    assert read_state(folder)["loaded"]["alpha"] == {"since": 1_799_999_990.0, "job": 1}


def test_the_mark_names_one_service_only_and_another_silent_one_is_taken_off(clock, folder, services, marks, stand_in_process, capsys):
    another_job_is_starting(folder, stand_in_process, "beta")       # it starts beta; alpha, on the record, is silent
    the_other_job_ends(clock, marks, stand_in_process)
    assert run(clock, folder, "true") == 0
    assert gone_lines(capsys.readouterr().err) == ["card: job 2: alpha is gone (HEALTH says nothing answers): taken off the loaded record."]


def test_a_mark_left_by_a_job_that_is_not_running_keeps_nothing(clock, folder, services, marks, capsys):
    write_state(folder, ended=[{"id": 1, "who": "film", "name": "scene", "command": ["true"], "starting": "alpha", "started": 1_799_999_000.0,
                                "ended": 1_799_999_500.0, "how": "ended", "exit": 0}], next_number=2)
    state = read_state(folder)
    state["loaded"] = {"alpha": {"since": 1_799_999_000.0, "job": 1}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert run(clock, folder, "true") == 0
    assert gone_lines(capsys.readouterr().err) == ["card: job 2: alpha is gone (HEALTH says nothing answers): taken off the loaded record."]


# Where the mark is written and taken away.

@pytest.fixture
def copying_start(folder, marks):
    """A service alpha whose START copies card's record as it is at that moment, then answers."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    up, copy = shlex.quote(str(marks / "alpha.up")), shlex.quote(str(marks / "at-start.json"))
    record = '"' + str(folder / "state.json") + '"'      # the folder's name has a space: double quotes inside START's single ones
    stopped = shlex.quote(str(marks / "stopped.log"))
    write_service(path, "alpha", f"START=sh -c 'cp {record} {copy}; touch {up}'\nSTOP=sh -c 'echo alpha >> {stopped}; rm -f {up}'\n"
                                 f"HEALTH=test -e {up}\nMAINTAINER=film-director-tools\n")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return marks / "at-start.json"


@waiting
def test_while_a_service_starts_the_jobs_entry_names_it(clock, folder, copying_start):
    assert run(clock, folder, "true", uses="alpha") == 0
    at_start = json.loads(copying_start.read_text(encoding="utf-8"))
    assert [(job["id"], job["state"], job.get("starting")) for job in at_start["jobs"]] == [(1, "running", "alpha")]
    assert at_start["loaded"]["alpha"]["job"] == 1


def test_when_the_jobs_command_runs_the_mark_is_gone(clock, folder, copying_start, marks):
    assert run(clock, folder, "cp", str(folder / "state.json"), str(marks / "at-command.json"), uses="alpha") == 0
    at_command = json.loads((marks / "at-command.json").read_text(encoding="utf-8"))
    assert [(job["id"], job["state"]) for job in at_command["jobs"]] == [(1, "running")]
    assert "starting" not in at_command["jobs"][0]


def test_when_a_start_fails_no_mark_is_left_anywhere(clock, folder, marks, capsys):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", "START=sh -c 'exit 3'\nSTOP=true\nHEALTH=false\nMAINTAINER=film-director-tools\n")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    assert run(clock, folder, "true", uses="alpha") != 0
    assert "starting" not in json.dumps(read_state(folder))
