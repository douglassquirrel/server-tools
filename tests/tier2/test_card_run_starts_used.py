"""Tier 2: card run starts the services a job uses before its command, and the job's limit starts with its command
(Miao task 14b, part 3; Settled 61; PLAN.md, "card services: loading around a job").

The services are invented, as in test_card_start_used.py: START writes the name in a log; HEALTH answers once a mark
file is there, put there at a fake time with clock.at; STOP takes the mark away and writes the name in another log."""
import json
import os
import shlex

import pytest
from conftest import START, card_main, read_state

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)


def service(marks, name, start=None):
    q = shlex.quote
    mark, started, stopped_log = (q(str(marks / f"{name}.up")), q(str(marks / "started.log")),
                                  q(str(marks / "stopped.log")))
    start = start or f"sh -c {q(f'echo {name} >> {started}')}"
    stop = f"sh -c {q(f'echo {name} >> {stopped_log}; rm -f {mark}')}"
    return f"START={start}\nSTOP={stop}\nHEALTH=test -e {mark}\nMAINTAINER=film-director-tools\n"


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


def up_at(clock, marks, seconds, name):
    clock.at(seconds, lambda: (marks / f"{name}.up").touch())


def logged(marks, what):
    log = marks / f"{what}.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def run(clock, folder, ran, *extra):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra,
                     "--", "touch", str(ran))


def test_a_service_the_job_uses_is_started_before_its_command(clock, folder, services, marks, tmp_path, capsys):
    up_at(clock, marks, 6, "alpha")
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, "--uses", "alpha") == 0
    assert ran.exists()
    assert logged(marks, "started") == ["alpha"]
    assert "card: job 1: starting alpha.\ncard: job 1: alpha answers, after 6s.\ncard: job 1 starts: " in (
        capsys.readouterr().err)
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": 1}}


def test_the_jobs_limit_starts_with_its_command_not_with_the_loading(clock, folder, services, marks, tmp_path):
    up_at(clock, marks, 50, "alpha")
    assert run(clock, folder, tmp_path / "ran", "--uses", "alpha") == 0
    [entry] = read_state(folder)["ended"]
    assert (entry["how"], entry["exit"], entry["started"]) == ("ended", 0, START + 50)


def test_what_the_job_does_not_use_is_stopped_before_what_it_uses_is_started(clock, folder, services, marks,
                                                                            tmp_path, capsys):
    (marks / "beta.up").touch()
    up_at(clock, marks, 2, "alpha")
    assert run(clock, folder, tmp_path / "ran", "--uses", "alpha") == 0
    assert (logged(marks, "stopped"), logged(marks, "started")) == (["beta"], ["alpha"])
    err = capsys.readouterr().err
    assert err.index("stopping beta") < err.index("starting alpha")


def test_a_service_that_will_not_start_refuses_the_job_its_command_never_runs(clock, folder, services, marks,
                                                                              tmp_path, capsys):
    write_service(services, "alpha", service(marks, "alpha", start="sh -c 'exit 3'"))
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, "--uses", "alpha") == 130
    assert not ran.exists()
    assert capsys.readouterr().err.endswith("card: job 1: alpha's START failed (exit 3): the job is not run.\n")
    state = read_state(folder)
    assert state["jobs"] == []
    assert [(entry["id"], entry["how"], entry["exit"]) for entry in state["ended"]] == [(1, "ended", 130)]


def test_after_a_service_would_not_start_card_wait_gives_130_and_the_card_is_free(clock, folder, services, marks,
                                                                                 tmp_path, capsys):
    write_service(services, "alpha", service(marks, "alpha", start="sh -c 'exit 3'"))
    assert run(clock, folder, tmp_path / "ran", "--uses", "alpha") == 130
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 130
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["running"] is None


def test_a_job_using_nothing_runs_at_once_as_before(clock, folder, services, marks, tmp_path, capsys):
    ran = tmp_path / "ran"
    assert run(clock, folder, ran) == 0
    assert ran.exists()
    assert "starting" not in capsys.readouterr().err
    assert read_state(folder)["ended"][0]["started"] == START
