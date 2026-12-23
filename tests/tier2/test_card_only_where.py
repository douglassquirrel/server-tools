"""Tier 2: a service file's ONLY_WHERE line: the service is offered only on a machine where that path is there (model-manager-tools'
Request 52; Settled 225; PLAN.md, "card services: `ONLY_WHERE=PATH`, a service offered only where a path is there").

The services are invented, as in test_card_run_stops_unused.py: HEALTH answers while a mark file is there; START makes it; STOP takes it
away and writes the service's name in a log. alpha has no ONLY_WHERE; beta has one, a path in the test's own folder (with a space and a
`$` in it) that each test makes or leaves out."""
import json
import os
import shlex

import pytest
from conftest import START, card_main, read_state, write_state

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


def service(marks, name, maintainer="model-manager-tools", stop=None, start=None, where=None):
    up = shlex.quote(str(marks / f"{name}.up"))
    log = shlex.quote(str(marks / "stopped.log"))
    start = start or f"sh -c 'touch {up}'"
    stop = stop or f"sh -c 'echo {name} >> {log}; rm -f {up}'"
    text = f"START={start}\nSTOP={stop}\nHEALTH=test -e {up}\nMAINTAINER={maintainer}\n"
    return text + (f"ONLY_WHERE={where}\n" if where is not None else "")


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def where(tmp_path):
    """The path beta's file names; nothing is at it until a test puts something there."""
    (tmp_path / "the store").mkdir()
    return tmp_path / "the store" / "models--Q25 $HOME"


@pytest.fixture
def services(folder, marks, where):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha"))
    write_service(path, "beta", service(marks, "beta", where=where))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def write_service(path, name, text, mode=0o644):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", mode)


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


def run(clock, folder, ran, *extra):
    return card(clock, folder, "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra, "--", "touch", str(ran))


def lines(marks, name):
    """What `card services` says of one of these services, without an ONLY_WHERE line."""
    up = shlex.quote(str(marks / f"{name}.up"))
    log = shlex.quote(str(marks / "stopped.log"))
    stop = shlex.quote(f"echo {name} >> {log}; rm -f {up}")
    start = shlex.quote(f"touch {up}")
    return (f"{name} (model-manager-tools)\n  start: sh -c {start}\n  stop: sh -c {stop}\n"
            f"  health: test -e {up}\n")


def loaded(folder, record):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def stopped(marks):
    log = marks / "stopped.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


# card services


@waiting
def test_with_a_folder_at_the_path_the_service_is_listed_with_one_more_line(clock, folder, services, marks, where, capsys):
    where.mkdir()
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + lines(marks, "beta") + f"  only where: {where}\n"


@waiting
def test_a_file_at_the_path_counts_as_there(clock, folder, services, marks, where, capsys):
    where.write_text("anything\n", encoding="utf-8")
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + lines(marks, "beta") + f"  only where: {where}\n"


@waiting
def test_a_link_that_leads_to_a_folder_counts_as_there(clock, folder, services, marks, where, tmp_path, capsys):
    (tmp_path / "elsewhere").mkdir()
    where.symlink_to(tmp_path / "elsewhere")
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + lines(marks, "beta") + f"  only where: {where}\n"


@waiting
def test_with_nothing_at_the_path_the_service_is_not_offered_and_that_is_no_fault(clock, folder, services, marks, where, capsys):
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + f"beta: not offered on this machine: {where} is not there\n"


@waiting
def test_a_link_that_leads_nowhere_is_not_there(clock, folder, services, marks, where, tmp_path, capsys):
    where.symlink_to(tmp_path / "no such folder")
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + f"beta: not offered on this machine: {where} is not there\n"


@waiting
def test_the_path_is_asked_afresh_at_each_call(clock, folder, services, marks, where, capsys):
    assert card(clock, folder, "services") == 0
    assert "beta: not offered on this machine" in capsys.readouterr().out
    where.mkdir()
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + lines(marks, "beta") + f"  only where: {where}\n"
    where.rmdir()
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == lines(marks, "alpha") + f"beta: not offered on this machine: {where} is not there\n"


@waiting
def test_json_gives_the_path_of_a_service_that_has_one_and_an_empty_third_list(clock, folder, services, marks, where, capsys):
    where.mkdir()
    assert card(clock, folder, "services", "--json") == 0
    said = json.loads(capsys.readouterr().out)
    assert [(each["name"], each.get("only_where", "no key")) for each in said["services"]] == [
        ("alpha", "no key"), ("beta", str(where))]
    assert (said["unusable"], said["not_offered"]) == ([], [])


@waiting
def test_json_names_a_service_not_offered_in_a_third_list_and_in_neither_of_the_two(clock, folder, services, where, capsys):
    assert card(clock, folder, "services", "--json") == 0
    said = json.loads(capsys.readouterr().out)
    assert [each["name"] for each in said["services"]] == ["alpha"]
    assert said["unusable"] == []
    assert said["not_offered"] == [{"name": "beta", "why": f"{where} is not there"}]
    assert list(said) == ["services", "unusable", "not_offered", "loaded"]


@waiting
def test_a_wrong_file_is_still_a_fault_and_the_one_not_offered_is_named_after_it(clock, folder, services, marks, where, capsys):
    write_service(services, "gamma", service(marks, "gamma"), mode=0o664)
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out == lines(marks, "alpha") + (
        "gamma: cannot be used: gamma.conf can be written by others than card's user\n"
        f"beta: not offered on this machine: {where} is not there\n")


@waiting
def test_a_path_that_is_not_whole_makes_the_file_wrong_whatever_is_there(clock, folder, services, marks, capsys):
    write_service(services, "beta", service(marks, "beta", where="the store/models"))
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out == lines(marks, "alpha") + (
        "beta: cannot be used: beta.conf line 5: ONLY_WHERE: 'the store/models' is not a whole path: give one beginning /\n")


# card services --check


@waiting
def test_check_passes_a_service_whose_path_is_there(clock, folder, services, where, capsys):
    where.mkdir()
    assert card(clock, folder, "services", "--check", "beta") == 0
    assert capsys.readouterr().out == "card: service beta: the file is right, and its programs are there (sh, sh, test).\n"


@waiting
def test_check_says_a_service_is_not_offered_before_it_looks_for_its_programs(clock, folder, services, marks, where, capsys):
    write_service(services, "beta", service(marks, "beta", start="/no/such/program up", where=where))
    assert card(clock, folder, "services", "--check", "beta") == 136
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", f"card: service beta: not offered on this machine: {where} is not there\n")


def test_check_of_a_wrong_file_is_the_file_s_fault_first(clock, folder, services, marks, where, capsys):
    write_service(services, "beta", service(marks, "beta", where=where), mode=0o664)
    assert card(clock, folder, "services", "--check", "beta") == 129
    assert capsys.readouterr().err == "card: service beta: beta.conf can be written by others than card's user\n"


# card run --uses and --keeps


@waiting
def test_a_job_that_uses_the_service_runs_where_the_path_is_there(clock, folder, services, marks, where, tmp_path):
    where.mkdir()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, "--uses", "beta") == 0
    assert ran.exists()
    assert read_state(folder)["loaded"] == {"beta": {"since": START, "job": 1}}


@waiting
@pytest.mark.parametrize("flag", ["--uses", "--keeps"])
def test_a_job_naming_a_service_not_offered_is_refused_with_nothing_queued_or_stopped(clock, folder, services, marks, where,
                                                                                    tmp_path, capsys, flag):
    (marks / "alpha.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, flag, "beta") == 136
    assert capsys.readouterr().err == f"card: {flag} beta: service beta is not offered on this machine: {where} is not there\n"
    assert not ran.exists()
    assert not (folder / "state.json").exists()
    assert stopped(marks) == [] and (marks / "alpha.up").exists() and not (marks / "beta.up").exists()


@waiting
def test_it_is_refused_in_a_dry_run_too(clock, folder, services, where, tmp_path, capsys):
    assert run(clock, folder, tmp_path / "ran", "--uses", "beta", "--dry-run") == 136
    assert capsys.readouterr().err == f"card: --uses beta: service beta is not offered on this machine: {where} is not there\n"


def test_a_name_that_is_no_service_is_told_only_of_the_services_offered(clock, folder, services, tmp_path, capsys):
    assert run(clock, folder, tmp_path / "ran", "--uses", "zeta") == 121
    assert capsys.readouterr().err == "card: --uses zeta: there is no service 'zeta': the services are alpha\n"


@waiting
def test_a_path_that_goes_after_the_job_was_queued_refuses_the_job_at_its_start(clock, folder, services, marks, where, tmp_path,
                                                                               capsys):
    """gamma is loaded and not used by the job, so it is stopped before beta is started: its STOP takes beta's path away."""
    where.mkdir()
    up = shlex.quote(str(marks / "gamma.up"))
    write_service(services, "gamma", service(marks, "gamma", stop=f"sh -c 'rmdir \"$1\"; rm -f {up}' sh {shlex.quote(str(where))}"))
    (marks / "gamma.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran, "--uses", "beta") == 130
    assert f"card: job 1: service beta is not offered on this machine: {where} is not there: the job is not run.\n" in (
        capsys.readouterr().err)
    assert not ran.exists()
    assert not (marks / "beta.up").exists()


# a service already loaded


@waiting
def test_a_loaded_service_whose_path_has_gone_is_still_stopped_by_its_stop(clock, folder, services, marks, where, tmp_path,
                                                                          capsys):
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    (marks / "beta.up").touch()
    ran = tmp_path / "ran"
    assert run(clock, folder, ran) == 0
    assert ran.exists()
    assert stopped(marks) == ["beta"]
    assert "card: job 1: stopping beta (not used by this job).\n" in capsys.readouterr().err
    assert read_state(folder)["loaded"] == {}


@waiting
def test_a_loaded_service_whose_path_has_gone_is_not_among_the_services_offered(clock, folder, services, marks, where, capsys):
    loaded(folder, {"beta": {"since": START - 600, "job": 3}})
    (marks / "beta.up").touch()
    assert card(clock, folder, "services", "--json") == 0
    said = json.loads(capsys.readouterr().out)
    assert [each["name"] for each in said["services"]] == ["alpha"]
    assert said["not_offered"] == [{"name": "beta", "why": f"{where} is not there"}]
    assert read_state(folder)["loaded"] == {"beta": {"since": START - 600, "job": 3}}
