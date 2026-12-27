"""Tier 2: card run empties the card of what the job neither uses nor keeps before it starts (Miao task 14c;
Settled 61; PLAN.md, "card services: loading around a job").

The services are invented, as in test_card_stop_unused.py: HEALTH answers while a mark file is there; STOP takes it
away and writes the service's name in a log."""
import json
import os
import shlex

import pytest
from conftest import START, card_main, read_state, write_state

from servertools import cardload


def service(marks, name, stop=None):
    up = shlex.quote(str(marks / f"{name}.up"))
    log = shlex.quote(str(marks / "stopped.log"))
    stop = stop or f"sh -c 'echo {name} >> {log}; rm -f {up}'"
    return f"START=sh -c 'touch {up}'\nSTOP={stop}\nHEALTH=test -e {up}\nMAINTAINER=film-director-tools\n"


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
    for name in ("alpha", "beta", "gamma"):
        write_service(path, name, service(marks, name))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def write_service(path, name, text):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", 0o644)


def loaded(folder, record):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def stopped(marks):
    log = marks / "stopped.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def run(clock, folder, ran, *extra):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra,
                     "--", "touch", str(ran))


def test_a_loaded_service_the_job_does_not_use_is_stopped_before_it_starts(clock, folder, services, marks, tmp_path,
                                                                         capsys):
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    (marks / "beta.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, "--uses", "alpha") == 0
    assert ran.exists()
    assert stopped(marks) == ["beta"]
    err = capsys.readouterr().err
    # Since task 14b, alpha (used by the job, not up) is started between the two.
    assert ("card: job 1: stopping beta (not used by this job).\ncard: job 1: starting alpha.\n"
            "card: job 1: alpha answers, after 0s.\ncard: job 1 starts: ") in err
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": 1}}


def test_a_job_naming_no_service_gets_an_empty_card(clock, folder, services, marks, tmp_path):
    (marks / "gamma.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran) == 0
    assert ran.exists()
    assert stopped(marks) == ["gamma"]


def test_a_kept_service_is_left_loaded(clock, folder, services, marks, tmp_path):
    (marks / "beta.up").touch()
    assert run(clock, folder, tmp_path / "ran", "--keeps", "beta") == 0
    assert stopped(marks) == []


def test_a_stop_that_fails_refuses_the_job_its_command_never_runs(clock, folder, services, marks, tmp_path, capsys):
    write_service(services, "beta", service(marks, "beta", stop="sh -c 'exit 3'"))
    (marks / "beta.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran) == 130
    assert not ran.exists()
    assert capsys.readouterr().err.endswith(
        "card: job 1: beta's STOP failed (exit 3): the card may not be empty, so the job is not run. " + cardload.WAY_ON + "\n")
    state = read_state(folder)
    assert state["jobs"] == []
    assert [(entry["id"], entry["how"], entry["exit"]) for entry in state["ended"]] == [(1, "ended", 130)]
    assert state["loaded"] == {"beta": {"since": START, "job": None}}


def test_after_a_refused_job_card_wait_gives_130_and_the_card_is_free(clock, folder, services, marks, tmp_path,
                                                                      capsys):
    write_service(services, "beta", service(marks, "beta", stop="sh -c 'exit 3'"))
    (marks / "beta.up").touch()
    assert run(clock, folder, tmp_path / "ran") == 130
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 130
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Running: nothing.\n" in capsys.readouterr().out


def test_with_no_services_folder_a_job_runs_as_before(clock, folder, tmp_path, capsys):
    ran = tmp_path / "ran"
    assert run(clock, folder, ran) == 0
    assert ran.exists()
    assert "stopping" not in capsys.readouterr().err
