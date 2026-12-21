"""Tier 2: at the end of a job card takes off its loaded record a service the job used or kept whose HEALTH says nothing answers
(finding E of round 2 of Request 24: card's "Loaded" line stayed after a chat model's own stop; plan: requests/plan-card-stale-loaded-2026-12-21.md).
The check asks HEALTH once, and once more after 2 seconds if nothing answered; two misses and the entry goes with one line; a service that answers, one
that answered the second time, and one whose HEALTH does not end in time stay. No STOP is run.

The services are invented, as in test_card_run_stops_unused.py: HEALTH answers while a mark file is there; the job can take the mark away, as a model's own stop does."""
import json
import os
import shlex

import pytest
from conftest import card_main, read_state, write_state

from servertools import cardload

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def service(marks, name, health=None):
    up = shlex.quote(str(marks / f"{name}.up"))
    log = shlex.quote(str(marks / "stopped.log"))
    health = health or f"test -e {up}"
    return (f"START=sh -c 'touch {up}'\nSTOP=sh -c 'echo {name} >> {log}; rm -f {up}'\nHEALTH={health}\n"
            "MAINTAINER=film-director-tools\n")


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def services(folder, marks):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name in ("alpha", "beta"):
        write_service(path, name, service(marks, name))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def write_service(path, name, text):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", 0o644)


def run(clock, folder, *job, uses="alpha", keeps=None):
    extra = ["--keeps", keeps] if keeps else []
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", "--uses", uses, *extra,
                     "--", *job)


def gone_lines(err):
    return [line for line in err.splitlines() if "is gone" in line]


@WAITING
def test_a_service_whose_process_is_gone_at_the_jobs_end_is_taken_off_the_record_and_said(clock, folder, services, marks, capsys):
    assert run(clock, folder, "rm", "-f", str(marks / "alpha.up")) == 0
    assert "alpha" not in read_state(folder).get("loaded", {})
    lines = gone_lines(capsys.readouterr().err)
    assert len(lines) == 1
    assert lines[0].endswith("alpha is gone (HEALTH says nothing answers): taken off the loaded record.")
    assert lines[0].startswith("card: job ")
    assert not (marks / "stopped.log").exists()


@WAITING
def test_status_then_says_nothing_is_loaded(clock, folder, services, marks, capsys):
    run(clock, folder, "rm", "-f", str(marks / "alpha.up"))
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Loaded: nothing." in capsys.readouterr().out


def test_a_service_that_still_answers_stays_loaded_and_nothing_is_said(clock, folder, services, marks, capsys):
    assert run(clock, folder, "true") == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


def test_one_missed_answer_is_not_enough(clock, folder, marks, capsys):
    up, blip = shlex.quote(str(marks / "alpha.up")), shlex.quote(str(marks / "blip"))
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha", f"sh -c 'if [ -e {blip} ]; then rm -f {blip}; exit 1; fi; test -e {up}'"))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    assert run(clock, folder, "touch", str(marks / "blip")) == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


def test_a_health_that_does_not_end_in_time_keeps_the_entry(clock, folder, marks, monkeypatch, capsys):
    up, hang = shlex.quote(str(marks / "alpha.up")), shlex.quote(str(marks / "hang"))
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha", f"sh -c 'if [ -e {hang} ]; then sleep 5; fi; test -e {up}'"))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    monkeypatch.setattr(cardload, "HEALTH_LIMIT", 0.2)
    assert run(clock, folder, "touch", str(marks / "hang")) == 0
    assert "alpha" in read_state(folder)["loaded"]
    assert gone_lines(capsys.readouterr().err) == []


@WAITING
def test_a_service_the_job_keeps_is_checked_too_and_one_that_answers_stays(clock, folder, services, marks, capsys):
    (marks / "beta.up").touch()
    write_state(folder)
    state = read_state(folder)
    state["loaded"] = {"beta": {"since": 1_799_999_000.0, "job": 1}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert run(clock, folder, "rm", "-f", str(marks / "beta.up"), keeps="beta") == 0
    loaded = read_state(folder)["loaded"]
    assert "alpha" in loaded and "beta" not in loaded
    lines = gone_lines(capsys.readouterr().err)
    assert len(lines) == 1 and "beta is gone" in lines[0]


def test_a_job_that_uses_nothing_asks_nothing_and_says_nothing(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", "--", "true") == 0
    assert gone_lines(capsys.readouterr().err) == []


