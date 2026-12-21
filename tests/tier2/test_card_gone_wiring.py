"""Tier 2: card run asks cardgone.forget_gone_services(folder, job, clock) once, at the end of a job that ran, before its end is recorded
(finding E of round 2 of Request 24; plan: requests/plan-card-stale-loaded-2026-12-21.md). The function itself is tested in test_card_gone.py;
here it is a recorder."""
import pytest
from conftest import card_main, read_state

from servertools import cardjobs

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def calls(monkeypatch):
    found = []

    def record(folder, job, clock):
        state = read_state(folder)
        found.append((job["id"], [other["state"] for other in state["jobs"] if other["id"] == job["id"]], len(state["ended"])))
        return []
    monkeypatch.setattr(cardjobs, "forget_gone_services", record, raising=False)
    return found


def run(clock, folder, *command, name="scene"):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", name, "--limit", "1m", "--", *command)


@WAITING
def test_it_is_asked_once_at_the_end_of_a_job_that_ran_while_the_job_is_still_running_in_the_state(clock, folder, calls):
    assert run(clock, folder, "true") == 0
    assert calls == [(1, ["running"], 0)]


@WAITING
def test_it_is_asked_for_a_job_that_ends_with_an_exit_code_too(clock, folder, calls):
    assert run(clock, folder, "false") == 1
    assert [call[0] for call in calls] == [1]


def test_it_is_not_asked_when_the_job_could_not_start(clock, folder, calls):
    assert run(clock, folder, "/no/such/program") == 123
    assert calls == []
