"""Tier 2: before a job runs, card stops the loaded services it neither uses nor keeps (Miao task 14; Settled 61;
PLAN.md, "card services: loading around a job").

The services are invented: each one's HEALTH answers while a mark file is there, and its STOP takes the mark away
and writes its name in a log."""
import json
import os
import shlex

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import START, read_state, write_state

from servertools import card, cardservices


def service(marks, name, stop=None):
    up = shlex.quote(str(marks / f"{name}.up"))
    log = shlex.quote(str(marks / "stopped.log"))
    stop = stop or f"sh -c 'echo {name} >> {log}; rm -f {up}'"
    return (f"START=sh -c 'touch {up}'\nSTOP={stop}\nHEALTH=test -e {up}\n"
            "MAINTAINER=film-director-tools\n")


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def services(folder, marks):
    """alpha, beta and gamma, none of them up, in a SERVICES folder named in card.conf."""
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


def up(marks, *names):
    for name in names:
        (marks / f"{name}.up").touch()


def loaded(folder, record):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def stopped(marks):
    log = marks / "stopped.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def job(uses=(), keeps=()):
    return {"id": 5, "who": "film", "uses": list(uses), "keeps": list(keeps)}


def stop_unused(clock, folder, the_job):
    return cardservices.stop_unused(card.Folder(str(folder)), the_job, clock)


def test_stops_a_recorded_service_the_job_does_not_use(clock, folder, services, marks, capsys):
    up(marks, "beta")
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    assert stop_unused(clock, folder, job(uses=["alpha"])) == ["beta"]
    assert stopped(marks) == ["beta"]
    assert read_state(folder)["loaded"] == {}
    assert capsys.readouterr().err == "card: job 5: stopping beta (not used by this job).\n"


def test_leaves_a_used_and_a_kept_service_alone(clock, folder, services, marks):
    up(marks, "alpha", "beta")
    record = {"alpha": {"since": START - 600, "job": 3}, "beta": {"since": START - 300, "job": 4}}
    loaded(folder, record)
    assert stop_unused(clock, folder, job(uses=["alpha"], keeps=["beta"])) == []
    assert stopped(marks) == []
    assert read_state(folder)["loaded"] == record


def test_stops_a_service_whose_health_answers_though_card_did_not_start_it(clock, folder, services, marks, capsys):
    up(marks, "gamma")
    assert stop_unused(clock, folder, job(uses=["alpha"])) == ["gamma"]
    assert stopped(marks) == ["gamma"]
    assert "card: job 5: stopping gamma (not used by this job).\n" in capsys.readouterr().err


def test_runs_no_stop_for_a_service_neither_recorded_nor_answering(clock, folder, services, marks, capsys):
    assert stop_unused(clock, folder, job()) == []
    assert stopped(marks) == []
    assert capsys.readouterr().err == ""


def test_a_job_naming_no_service_gets_an_empty_card_in_name_order(clock, folder, services, marks):
    up(marks, "gamma", "alpha")
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    assert stop_unused(clock, folder, job()) == ["alpha", "beta", "gamma"]
    assert stopped(marks) == ["alpha", "beta", "gamma"]


def test_a_stop_that_fails_refuses_the_job_and_keeps_the_service_on_the_record(clock, folder, services, marks):
    write_service(services, "beta", service(marks, "beta", stop="sh -c 'exit 3'"))
    up(marks, "beta")
    with pytest.raises(card.CardError) as caught:
        stop_unused(clock, folder, job(uses=["alpha"]))
    assert (caught.value.code, caught.value.message) == (
        130, "card: job 5: beta's STOP failed (exit 3): the card may not be empty, so the job is not run.")
    assert read_state(folder)["loaded"] == {"beta": {"since": START, "job": None}}


def test_a_stop_that_cannot_be_started_refuses_the_job(clock, folder, services, marks):
    write_service(services, "beta", service(marks, "beta", stop="/no/such/stop now"))
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    with pytest.raises(card.CardError) as caught:
        stop_unused(clock, folder, job())
    assert (caught.value.code, caught.value.message) == (
        130, ("card: job 5: beta's STOP could not be started (No such file or directory): the card may not be "
              "empty, so the job is not run."))
    assert read_state(folder)["loaded"] == {"beta": {"since": START - 600, "job": 3}}


def test_a_stop_that_does_not_end_in_time_refuses_the_job(clock, folder, services, marks, monkeypatch):
    write_service(services, "beta", service(marks, "beta", stop="sleep 30"))
    up(marks, "beta")
    monkeypatch.setattr(cardservices, "STOP_LIMIT", 1)
    with pytest.raises(card.CardError) as caught:
        stop_unused(clock, folder, job())
    assert caught.value.code == 130
    assert caught.value.message == (
        "card: job 5: beta's STOP did not end within 1s: the card may not be empty, so the job is not run.")


def test_a_health_that_does_not_answer_in_time_counts_as_not_up(clock, folder, services, marks, monkeypatch):
    text = service(marks, "beta").replace("HEALTH=test -e", "HEALTH=sh -c 'sleep 30' ")
    write_service(services, "beta", text)
    monkeypatch.setattr(cardservices, "HEALTH_LIMIT", 0.3)
    assert stop_unused(clock, folder, job()) == []
    assert stopped(marks) == []


def test_runs_nothing_from_a_file_that_cannot_be_used(clock, folder, services, marks):
    write_service(services, "beta", service(marks, "beta"))
    os.chmod(services / "beta.conf", 0o666)
    up(marks, "beta")
    assert stop_unused(clock, folder, job()) == []
    assert stopped(marks) == []


def test_with_no_services_folder_named_it_does_nothing(clock, folder, capsys):
    assert stop_unused(clock, folder, job()) == []
    assert capsys.readouterr().err == ""


def test_a_folder_others_can_write_stops_nothing_and_says_so(clock, folder, services, marks, capsys):
    up(marks, "beta")
    os.chmod(services, 0o775)
    try:
        assert stop_unused(clock, folder, job()) == []
    finally:
        os.chmod(services, 0o755)
    assert stopped(marks) == []
    assert capsys.readouterr().err == (
        f"card: job 5: the SERVICES folder {services} can be written by others than card's user: no service in it "
        "is used, so nothing was stopped.\n")
