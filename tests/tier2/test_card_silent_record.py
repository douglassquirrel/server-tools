"""Tier 2: when a job is queued, card takes off its loaded record every service whose HEALTH says twice (2 s apart) that nothing answers, whether or
not the job uses it (22 December 2026: q27-fp8-shared died with the unit of the film that had started it, at 02:02:50Z, and `card status` went on saying
"Loaded: q27-fp8-shared" for four and a half hours; qiang's mail of 06:59Z, Squirrel: "Do both"). Until now only the services a job used or kept were
looked at, at the job's end (test_card_gone.py). The wording of the line is that one's.

What does not change: a service that answers stays (and the job's own stop of unused services is as before); a service whose HEALTH does not end in
time, or answers on the second asking, stays; no STOP is run for a service that is taken off; a card with no SERVICES asks nothing.

The services are invented, as in test_card_gone.py."""
# ruff: noqa: F811  (fixtures imported from other test files are used as arguments)
import json
import os
import shlex

import pytest
from conftest import card_main, read_state, write_state
from test_card_gone import gone_lines, marks, service, services, write_service  # noqa: F401  (fixtures)

from servertools import cardjobs, cardload

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def record(folder, **loaded):
    write_state(folder)
    state = read_state(folder)
    state["loaded"] = {name: {"since": 1_799_999_000.0, "job": 1} for name in loaded}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def run(clock, folder, *job, keeps=None):
    extra = ["--keeps", keeps] if keeps else []
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra, "--", *job)


@WAITING
def test_a_silent_service_the_job_does_not_use_is_taken_off_the_record_when_the_job_is_queued(clock, folder, services, marks, capsys):
    record(folder, alpha=True)                      # on the record, nothing answers: it died unseen
    assert run(clock, folder, "true") == 0
    assert "alpha" not in read_state(folder).get("loaded", {})
    lines = gone_lines(capsys.readouterr().err)
    assert len(lines) == 1
    assert lines[0] == "card: job 1: alpha is gone (HEALTH says nothing answers): taken off the loaded record."


@WAITING
def test_no_stop_is_run_for_a_service_taken_off_that_way(clock, folder, services, marks):
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 0
    assert not (marks / "stopped.log").exists()


@WAITING
def test_the_line_comes_before_the_job_starts(clock, folder, services, marks, capsys):
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 0
    lines = capsys.readouterr().err.splitlines()
    gone = next(i for i, line in enumerate(lines) if "is gone" in line)
    starts = next(i for i, line in enumerate(lines) if "starts:" in line)
    assert gone < starts


def test_status_then_says_nothing_is_loaded(clock, folder, services, marks, capsys):
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 0
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Loaded: nothing." in capsys.readouterr().out


def test_a_service_that_answers_stays_on_the_record_and_nothing_is_said(clock, folder, services, marks, capsys):
    (marks / "alpha.up").touch()
    record(folder, alpha=True)
    assert run(clock, folder, "true", keeps="alpha") == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


def test_one_missed_answer_is_not_enough(clock, folder, marks, capsys):
    up, blip = shlex.quote(str(marks / "alpha.up")), shlex.quote(str(marks / "blip"))
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha", f"sh -c 'if [ ! -e {blip} ]; then touch {blip}; exit 1; fi; test -e {up}'"))
    (marks / "alpha.up").touch()
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    record(folder, alpha=True)
    assert run(clock, folder, "true", keeps="alpha") == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


def test_a_health_that_does_not_end_in_time_keeps_the_entry(clock, folder, marks, monkeypatch, capsys):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha", "sleep 5"))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    monkeypatch.setattr(cardload, "HEALTH_LIMIT", 0.2)
    record(folder, alpha=True)
    assert run(clock, folder, "true", keeps="alpha") == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


def test_a_card_with_no_services_folder_asks_nothing(clock, folder, capsys):
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


# Where it is asked: once, when `card run` has queued its job; not for a job refused before it is queued.

@pytest.fixture
def asked(monkeypatch):
    found = []

    def recorder(folder, job, clock):
        found.append((job["id"], [other["state"] for other in folder.load()["jobs"] if other["id"] == job["id"]]))
        return []
    monkeypatch.setattr(cardjobs, "forget_silent_services", recorder, raising=False)
    return found


@WAITING
def test_it_is_asked_once_when_the_job_is_queued(clock, folder, asked):
    assert run(clock, folder, "true") == 0
    assert asked == [(1, ["waiting"])]


@WAITING
def test_it_is_asked_before_each_job_that_is_queued(clock, folder, asked):
    assert run(clock, folder, "true") == 0
    assert run(clock, folder, "true") == 0
    assert [call[0] for call in asked] == [1, 2]


def test_it_is_not_asked_for_a_job_refused_before_it_is_queued(clock, folder, asked):
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "nonsense", "--", "true") == 2
    assert asked == []
