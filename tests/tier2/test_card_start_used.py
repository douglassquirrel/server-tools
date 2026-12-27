"""Tier 2: before a job runs, card starts each service it uses that does not answer, and waits for its HEALTH (Miao
task 14b, part 2; Settled 61; PLAN.md, "card services: loading around a job").

The services are invented: START writes the service's name in a log (and, for most, nothing else); HEALTH answers
while a mark file is there, which a test puts there at a fake time with clock.at; STOP takes the mark away and writes
the name in another log. The clock is fake: card's waits of 2 seconds take no real time."""
import json
import os
import shlex

import pytest
from conftest import START, read_state, write_state

from servertools import card, cardload


def service(marks, name, start=None, stop=None, wait=None):
    q = shlex.quote
    mark, started, stopped_log = (q(str(marks / f"{name}.up")), q(str(marks / "started.log")),
                                  q(str(marks / "stopped.log")))
    start = start or f"sh -c {q(f'echo {name} >> {started}')}"
    stop = stop or f"sh -c {q(f'echo {name} >> {stopped_log}; rm -f {mark}')}"
    return (f"START={start}\nSTOP={stop}\nHEALTH=test -e {mark}\nMAINTAINER=film-director-tools\n"
            + (f"WAIT={wait}\n" if wait else ""))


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
    write_state(folder)
    return path


def write_service(path, name, text, mode=0o644):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", mode)


def up(marks, *names):
    for name in names:
        (marks / f"{name}.up").touch()


def up_at(clock, marks, seconds, name):
    clock.at(seconds, lambda: up(marks, name))


def loaded(folder, record):
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def logged(marks, what):
    log = marks / f"{what}.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def job(uses=(), keeps=()):
    return {"id": 5, "who": "film", "uses": list(uses), "keeps": list(keeps)}


def start_used(clock, folder, the_job):
    return cardload.start_used(card.Folder(str(folder)), the_job, clock)


def refused(clock, folder, the_job):
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, the_job)
    return caught.value.code, caught.value.message


def test_starts_a_service_the_job_uses_and_waits_for_it_to_answer(clock, folder, services, marks, capsys):
    up_at(clock, marks, 42, "alpha")
    assert start_used(clock, folder, job(uses=["alpha"])) == ["alpha"]
    assert logged(marks, "started") == ["alpha"]
    assert capsys.readouterr().err == "card: job 5: starting alpha.\ncard: job 5: alpha answers, after 42s.\n"
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": 5}}
    assert clock.now() == START + 42


def test_one_that_answers_as_soon_as_it_has_started_waits_no_time(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service(marks, "alpha", start=f"touch {shlex.quote(str(marks / 'alpha.up'))}"))
    assert start_used(clock, folder, job(uses=["alpha"])) == ["alpha"]
    assert capsys.readouterr().err == "card: job 5: starting alpha.\ncard: job 5: alpha answers, after 0s.\n"
    assert clock.now() == START


def test_the_record_is_written_before_start_runs(clock, folder, services, marks):
    seen = shlex.quote(str(marks / "seen"))
    state = shlex.quote(str(folder / "state.json"))
    script = shlex.quote(f"grep -q alpha {state} && touch {seen}")
    write_service(services, "alpha", service(marks, "alpha", start=f"sh -c {script}"))
    up_at(clock, marks, 2, "alpha")
    start_used(clock, folder, job(uses=["alpha"]))
    assert (marks / "seen").exists()


def test_start_runs_in_a_session_of_its_own(clock, folder, services, marks):
    where = shlex.quote(str(marks / "where"))
    script = shlex.quote(f"echo $$ $(ps -o pgid= -p $$) > {where}")
    write_service(services, "alpha", service(marks, "alpha", start=f"sh -c {script}"))
    up_at(clock, marks, 2, "alpha")
    start_used(clock, folder, job(uses=["alpha"]))
    pid, group = (marks / "where").read_text(encoding="utf-8").split()
    assert pid == group


def test_a_used_service_that_answers_already_is_not_started_and_goes_on_the_record(clock, folder, services, marks,
                                                                                   capsys):
    up(marks, "alpha")
    assert start_used(clock, folder, job(uses=["alpha"])) == []
    assert logged(marks, "started") == []
    assert capsys.readouterr().err == ""
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": None}}


def test_a_used_service_on_the_record_that_answers_is_left_as_it_is(clock, folder, services, marks):
    up(marks, "alpha")
    loaded(folder, {"alpha": {"since": START - 600, "job": 3}})
    assert start_used(clock, folder, job(uses=["alpha"])) == []
    assert read_state(folder)["loaded"] == {"alpha": {"since": START - 600, "job": 3}}


def test_a_service_on_the_record_that_does_not_answer_is_started_again(clock, folder, services, marks):
    loaded(folder, {"alpha": {"since": START - 600, "job": 3}})
    up_at(clock, marks, 4, "alpha")
    assert start_used(clock, folder, job(uses=["alpha"])) == ["alpha"]
    assert read_state(folder)["loaded"] == {"alpha": {"since": START + 2, "job": 5}}          # asked twice, two seconds apart, and its STOP run first


def test_only_what_the_job_uses_is_started_in_the_order_given(clock, folder, services, marks):
    # film-director-tools' Request 22 (Settled 128): ComfyUI must start before the text model, whatever their names sort as
    up_at(clock, marks, 2, "gamma")
    up_at(clock, marks, 4, "alpha")   # after gamma answers at 2, so alpha does not answer when its turn comes
    assert start_used(clock, folder, job(uses=["gamma", "alpha"], keeps=["beta"])) == ["gamma", "alpha"]
    assert logged(marks, "started") == ["gamma", "alpha"]
    assert set(read_state(folder)["loaded"]) == {"alpha", "gamma"}


def test_a_job_using_nothing_starts_nothing(clock, folder, services, marks):
    assert start_used(clock, folder, job(keeps=["beta"])) == []
    assert logged(marks, "started") == []


def test_without_services_nothing_is_started(clock, folder, marks):
    write_state(folder)
    assert start_used(clock, folder, job(uses=["alpha"])) == []


def test_a_start_that_fails_refuses_the_job_and_stops_the_service(clock, folder, services, marks):
    write_service(services, "alpha", service(marks, "alpha", start="sh -c 'exit 3'"))
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, "card: job 5: alpha's START failed (exit 3): the job is not run.")
    assert logged(marks, "stopped") == ["alpha"]
    assert read_state(folder)["loaded"] == {}


def test_a_start_that_cannot_be_started_refuses_the_job(clock, folder, services, marks):
    write_service(services, "alpha", service(marks, "alpha", start=str(marks / "no such program")))
    code, message = refused(clock, folder, job(uses=["alpha"]))
    assert (code, message.split(" (")[0]) == (130, "card: job 5: alpha's START could not be started")
    assert message.endswith("): the job is not run.")
    assert read_state(folder)["loaded"] == {}


def test_a_start_that_does_not_return_refuses_the_job(clock, folder, services, marks, monkeypatch):
    monkeypatch.setattr(cardload, "START_LIMIT", 0.5)
    write_service(services, "alpha", service(marks, "alpha", start="sleep 30"))
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, "card: job 5: alpha's START did not end within 0s: the job is not run.")
    assert logged(marks, "stopped") == ["alpha"]


def test_a_service_that_does_not_answer_within_its_wait_refuses_the_job(clock, folder, services, marks):
    write_service(services, "alpha", service(marks, "alpha", wait="10s"))
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, "card: job 5: alpha did not answer within 10s: the job is not run.")
    assert clock.now() == START + 10
    assert logged(marks, "stopped") == ["alpha"]
    assert read_state(folder)["loaded"] == {}


def test_the_wait_is_ten_minutes_when_the_file_gives_none(clock, folder, services, marks):
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, "card: job 5: alpha did not answer within 10m: the job is not run.")
    assert clock.now() == START + 600


def test_when_the_stop_after_a_failed_start_fails_too_the_service_stays_on_the_record(clock, folder, services,
                                                                                      marks):
    write_service(services, "alpha", service(marks, "alpha", start="sh -c 'exit 3'", stop="sh -c 'exit 4'"))
    assert refused(clock, folder, job(uses=["alpha"]))[0] == 130
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": 5}}


def test_a_used_service_that_can_no_longer_be_used_refuses_the_job(clock, folder, services, marks):
    write_service(services, "alpha", service(marks, "alpha"), mode=0o666)
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, ("card: job 5: service alpha cannot be used: alpha.conf can be written by others than card's user: "
              "the job is not run."))
    assert logged(marks, "started") == []


def test_names_with_quotes_and_spaces_in_paths_are_passed_as_data(clock, folder, services, tmp_path):
    odd = tmp_path / "it's \"odd\" $HOME `x` café"
    odd.mkdir()
    write_service(services, "alpha", service(odd, "alpha"))
    clock.at(2, lambda: (odd / "alpha.up").touch())
    assert start_used(clock, folder, job(uses=["alpha"])) == ["alpha"]
    assert logged(odd, "started") == ["alpha"]


def test_a_services_folder_others_can_write_refuses_the_job(clock, folder, services, marks):
    os.chmod(services, 0o777)
    assert refused(clock, folder, job(uses=["alpha"])) == (
        130, (f"card: job 5: the SERVICES folder {services} can be written by others than card's user: no service in it "
             "is used: the job is not run."))
    assert logged(marks, "started") == []


def test_when_the_stop_after_a_failed_start_cannot_be_run_the_service_stays_on_the_record(clock, folder, services,
                                                                                          marks):
    write_service(services, "alpha", service(marks, "alpha", start="sh -c 'exit 3'", stop=str(marks / "no such")))
    assert refused(clock, folder, job(uses=["alpha"]))[0] == 130
    assert read_state(folder)["loaded"] == {"alpha": {"since": START, "job": 5}}
