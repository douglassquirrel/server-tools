"""Tier 2: `card free` (film-director-tools' Request 29; PLAN.md "card free"; Squirrel, 22 December 2026): one plain command that frees the card.

    card [--dir DIR] free [--dry-run] [--reserve DURATION] [--who NAME]

It refuses, changing nothing, while a job runs or waits or the card is reserved (exit 121, saying which); otherwise it stops every loaded service, one
that is on card's record and one that only answers its HEALTH, each by its STOP, in name order, queues no job, and says what it did on stdout:

    card: memory in use before: 41000 MiB of 97887 MiB.        (only with MEMORY in card.conf)
    card: stopped alpha.                                       (one line for each, in name order)
    card: memory in use after: 0 MiB of 97887 MiB.             (only with MEMORY)
    card: the card is free: stopped alpha and beta.            (or: card: nothing is loaded: the card is free.)

A STOP that fails, or memory still in use after (more than 500 MiB), is exit 130 on stderr, naming the service or the memory, and the lines of the
optional HOLDERS= command of card.conf (the processes using the card) when there is one. `--dry-run` says what it would stop and stops nothing.
`--reserve DURATION [--who NAME]` reserves the card for NAME (default: OWNER) once it is free, as `card reserve` does.

The services are invented, as in test_card_gone.py: HEALTH answers while a mark file is there; STOP logs the name, takes the mark away, and sets the memory
file the MEMORY command reads."""
import json
import os
import shlex

import pytest
from conftest import card_main, other_job, read_state, write_state

TOTAL = 97887


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


def memory_file(marks, used):
    (marks / "memory").write_text(f"{used} MiB, {TOTAL} MiB\n", encoding="utf-8")


def write_service(path, name, text):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", 0o644)


def service_text(marks, name, after=0, stop_exit=0):
    q = shlex.quote
    up, log, mem = q(str(marks / f"{name}.up")), q(str(marks / "stopped.log")), q(str(marks / "memory"))
    stop = f"echo {name} >> {log}; rm -f {up}; echo '{after} MiB, {TOTAL} MiB' > {mem}; exit {stop_exit}"
    return f"START=sh -c 'touch {up}'\nSTOP=sh -c {q(stop)}\nHEALTH=test -e {up}\nMAINTAINER=film-director-tools\n"


@pytest.fixture
def services(folder, marks):
    """alpha and beta, and card.conf with SERVICES and MEMORY (41000 MiB in use)."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name in ("alpha", "beta"):
        write_service(path, name, service_text(marks, name))
    memory_file(marks, 41000)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SERVICES=services\nMEMORY=cat {shlex.quote(str(marks / 'memory'))}\n")
    return path


def load(folder, marks, *names, on_record=True):
    """These services answer; with on_record, card's record lists them as loaded too."""
    for name in names:
        (marks / f"{name}.up").touch()
    if on_record:
        write_state(folder)
        state = read_state(folder)
        state["loaded"] = {name: {"since": 1_799_999_000.0, "job": 1} for name in names}
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def free(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), "free", *args)


def stopped(marks):
    log = marks / "stopped.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []



# What it does

def test_two_loaded_services_are_stopped_and_the_card_is_said_to_be_free(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha", "beta")
    assert free(clock, folder) == 0
    assert stopped(marks) == ["alpha", "beta"]
    out = capsys.readouterr().out.splitlines()
    assert out == ["card: memory in use before: 41000 MiB of 97887 MiB.", "card: stopped alpha.", "card: stopped beta.",
                   "card: memory in use after: 0 MiB of 97887 MiB.", "card: the card is free: stopped alpha and beta."]
    assert read_state(folder).get("loaded", {}) == {}


def test_a_service_that_only_answers_its_health_is_stopped_too(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha", on_record=False)
    assert free(clock, folder) == 0
    assert stopped(marks) == ["alpha"]
    assert "card: the card is free: stopped alpha." in capsys.readouterr().out.splitlines()


def test_with_no_memory_setting_no_memory_line_is_said(clock, folder, marks, capsys):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service_text(marks, "alpha"))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    load(folder, marks, "alpha")
    assert free(clock, folder) == 0
    assert capsys.readouterr().out.splitlines() == ["card: stopped alpha.", "card: the card is free: stopped alpha."]


def test_nothing_loaded_is_said_and_is_exit_0(clock, folder, services, marks, capsys):
    assert free(clock, folder) == 0
    assert capsys.readouterr().out.splitlines() == ["card: nothing is loaded: the card is free."]
    assert stopped(marks) == []


def test_three_services_are_said_as_a_list(clock, folder, services, marks, capsys):
    write_service(services, "gamma", service_text(marks, "gamma"))
    load(folder, marks, "alpha", "beta", "gamma")
    assert free(clock, folder) == 0
    assert "card: the card is free: stopped alpha, beta and gamma." in capsys.readouterr().out.splitlines()


def test_no_job_is_queued_and_the_number_of_the_next_job_is_not_used(clock, folder, services, marks):
    load(folder, marks, "alpha")
    before = read_state(folder)["next"]
    assert free(clock, folder) == 0
    state = read_state(folder)
    assert state["next"] == before and state["jobs"] == []


# What it refuses

def test_a_running_job_refuses_it_and_nothing_is_stopped(clock, folder, services, marks, stand_in_process, capsys):
    load(folder, marks, "alpha")
    state = read_state(folder)
    state["jobs"] = [other_job(1, stand_in_process)]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert free(clock, folder) == 121
    err = capsys.readouterr().err
    assert "job 1" in err and "running" in err
    assert stopped(marks) == []
    assert "alpha" in read_state(folder)["loaded"]


def test_a_waiting_job_refuses_it_and_nothing_is_stopped(clock, folder, services, marks, stand_in_process, capsys):
    load(folder, marks, "alpha")
    state = read_state(folder)
    state["jobs"] = [other_job(2, stand_in_process, state="waiting")]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert free(clock, folder) == 121
    err = capsys.readouterr().err
    assert "job 2" in err and "waiting" in err
    assert stopped(marks) == []


def test_a_reservation_refuses_it_and_nothing_is_stopped(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert card_main(clock, "--dir", str(folder), "reserve", "10m") == 0
    capsys.readouterr()
    assert free(clock, folder) == 121
    err = capsys.readouterr().err
    assert "reserved" in err and "ana" in err
    assert stopped(marks) == []


def test_a_card_with_no_services_folder_is_refused_plainly(clock, folder, marks, capsys):
    assert free(clock, folder) == 121
    assert "SERVICES" in capsys.readouterr().err


# What goes wrong

def test_a_stop_that_fails_is_exit_130_naming_the_service_and_the_others_are_still_stopped(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service_text(marks, "alpha", after=41000, stop_exit=3))
    load(folder, marks, "alpha", "beta")
    assert free(clock, folder) == 130
    captured = capsys.readouterr()
    assert "alpha" in captured.err and "card: the card is free" not in captured.out
    assert stopped(marks) == ["alpha", "beta"]


def test_memory_still_in_use_after_is_exit_130_saying_how_much(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service_text(marks, "alpha", after=12000))
    write_service(services, "beta", service_text(marks, "beta", after=12000))
    load(folder, marks, "alpha", "beta")
    assert free(clock, folder) == 130
    captured = capsys.readouterr()
    assert "12000 MiB" in captured.err and "still" in captured.err
    assert "card: the card is free" not in captured.out


def test_a_rest_of_500_MiB_or_less_is_free_and_one_of_more_is_not(clock, folder, services, marks):
    write_service(services, "alpha", service_text(marks, "alpha", after=500))
    load(folder, marks, "alpha")
    assert free(clock, folder) == 0
    (marks / "stopped.log").unlink()
    write_service(services, "alpha", service_text(marks, "alpha", after=501))
    load(folder, marks, "alpha")
    assert free(clock, folder) == 130


def test_holders_names_what_holds_the_memory(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service_text(marks, "alpha", after=12000))
    (marks / "holders").write_text("4242,python3,11800 MiB\n4300,ffmpeg,200 MiB\n", encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"HOLDERS=cat {shlex.quote(str(marks / 'holders'))}\n")
    load(folder, marks, "alpha")
    assert free(clock, folder) == 130
    err = capsys.readouterr().err
    assert "4242,python3,11800 MiB" in err and "4300,ffmpeg,200 MiB" in err


def test_without_a_holders_line_no_process_is_named(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service_text(marks, "alpha", after=12000))
    load(folder, marks, "alpha")
    assert free(clock, folder) == 130
    assert "python3" not in capsys.readouterr().err


# --dry-run

def test_dry_run_says_what_it_would_stop_and_stops_nothing(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha", "beta")
    assert free(clock, folder, "--dry-run") == 0
    assert capsys.readouterr().out.splitlines() == ["card: would stop alpha and beta."]
    assert stopped(marks) == []
    assert set(read_state(folder)["loaded"]) == {"alpha", "beta"}


def test_dry_run_with_nothing_loaded_says_so(clock, folder, services, marks, capsys):
    assert free(clock, folder, "--dry-run") == 0
    assert capsys.readouterr().out.splitlines() == ["card: nothing is loaded: the card is free."]


def test_dry_run_says_when_it_would_refuse_and_refuses_the_same_way(clock, folder, services, marks, stand_in_process, capsys):
    load(folder, marks, "alpha")
    state = read_state(folder)
    state["jobs"] = [other_job(1, stand_in_process)]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert free(clock, folder, "--dry-run") == 121
    assert "job 1" in capsys.readouterr().err
    assert stopped(marks) == []


# --reserve

def test_reserve_holds_the_card_for_the_name_once_it_is_free(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--reserve", "10m", "--who", "film") == 0
    assert "reserved for film until" in capsys.readouterr().out
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Reserved: for film until" in capsys.readouterr().out


def test_reserve_without_who_is_for_the_owner(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--reserve", "10m") == 0
    assert "reserved for ana until" in capsys.readouterr().out


def test_no_reservation_is_made_when_the_freeing_failed(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service_text(marks, "alpha", after=12000))
    load(folder, marks, "alpha")
    assert free(clock, folder, "--reserve", "10m") == 130
    assert read_state(folder).get("reservation") is None


def test_dry_run_with_reserve_says_it_would_reserve_and_reserves_nothing(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--dry-run", "--reserve", "10m", "--who", "film") == 0
    assert capsys.readouterr().out.splitlines() == ["card: would stop alpha.", "card: would reserve the card for film for 10m."]
    assert read_state(folder).get("reservation") is None
    assert stopped(marks) == []


def test_a_duration_that_is_nonsense_is_refused_before_anything_is_stopped(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--reserve", "nonsense") == 2
    assert "nonsense" in capsys.readouterr().err
    assert stopped(marks) == []


# The command line

def test_a_shortened_flag_is_refused(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--dry") == 2
    assert "unrecognized arguments: --dry" in capsys.readouterr().err
    assert stopped(marks) == []


def test_who_alone_without_reserve_is_refused(clock, folder, services, marks, capsys):
    load(folder, marks, "alpha")
    assert free(clock, folder, "--who", "film") == 2
    assert "--who needs --reserve" in capsys.readouterr().err
    assert stopped(marks) == []


# On card's record of what is loaded, but its file has a fault since, or is gone (gardener's Request 54): card cannot stop it, so the card is not said to be free

@pytest.mark.parametrize("fault", ["NONSENSE\n", None])
def test_a_loaded_service_whose_file_cannot_be_used_is_named_and_the_card_is_not_said_to_be_free(clock, folder, services, marks, capsys, fault):
    load(folder, marks, "alpha", "beta")
    path = services / "beta.conf"
    path.unlink()
    if fault:
        write_service(services, "beta", fault)
    assert free(clock, folder, "--dry-run") == 130
    assert free(clock, folder) == 130
    out, err = capsys.readouterr()
    assert "the card is free" not in out and stopped(marks) == ["alpha"]
    assert "card: card has beta loaded, and cannot stop it: " in err and ("there is no beta.conf" in err if fault is None else "its service file cannot be used (" in err)


# While it stops services, which may take minutes, nobody's job starts on one of them (gardener's second reading, 25 December 2026)

@pytest.fixture
def seen(folder, monkeypatch):
    """The reservation as it stands at each STOP, by the name of the service."""
    from servertools import cardfree
    found, stop = {}, cardfree.stop_service
    monkeypatch.setattr(cardfree, "stop_service", lambda service: (found.update({service["name"]: read_state(folder)["reservation"]}), stop(service))[1])
    return found



@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("stop_exit, left", [(0, 0), (1, 130)])
def test_the_card_is_reserved_for_the_freeing_while_services_are_stopped_and_let_go_after(clock, folder, services, marks, seen, stop_exit, left):
    for name in ("alpha", "beta"):
        write_service(services, name, service_text(marks, name, stop_exit=stop_exit))
    load(folder, marks, "alpha", "beta")
    assert free(clock, folder) == left
    assert {name: held and held["who"] for name, held in seen.items()} == {"alpha": "card free", "beta": "card free"} and seen["beta"]["until"] > clock.now()
    assert read_state(folder)["reservation"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_that_comes_between_the_look_and_the_first_stop_keeps_its_services(clock, folder, services, marks, stand_in_process, capsys, monkeypatch):
    from servertools import cardfree
    load(folder, marks, "alpha", "beta")
    look = cardfree._loaded_services

    def slowly(*args):
        found = look(*args)
        state = read_state(folder)
        state["jobs"] = [other_job(1, stand_in_process)]
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
        return found
    monkeypatch.setattr(cardfree, "_loaded_services", slowly)
    assert free(clock, folder) == 121
    assert stopped(marks) == [] and "job 1" in capsys.readouterr().err and read_state(folder)["reservation"] is None
