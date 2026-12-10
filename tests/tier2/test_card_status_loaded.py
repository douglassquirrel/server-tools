"""Tier 2: card status says what is loaded on the card (Miao task 14d; Settled 61; PLAN.md, "card services: loading
around a job").

With SERVICES in card.conf, status gains a line `Loaded: alpha since 07:52Z (job 5); beta since ...` (or `Loaded:
nothing.`), and --json gains `loaded`, card's record as kept in state.json. Status only reads: it shows the record and
asks no service's HEALTH. Without SERVICES, status is as it was. The services are invented."""
import json
import os
import shlex

import pytest
from conftest import START, card_main, write_state

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)


def conf(folder, *lines):
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\n" + "".join(f"{line}\n" for line in lines),
                                      encoding="utf-8")


def loaded(folder, record):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def status(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "status", *extra)


IDLE = "Reserved: no.\nRunning: nothing.\nWaiting: nothing.\nEnded lately: nothing.\n"


def test_status_says_what_is_loaded_in_name_order_with_since_and_job(clock, folder, capsys):
    conf(folder, "SERVICES=services")
    loaded(folder, {"beta": {"since": START - 120, "job": 6}, "alpha": {"since": START - 480, "job": 5}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Loaded: alpha since 07:52Z (job 5); beta since 07:58Z (job 6).\n" + IDLE


def test_status_says_loaded_nothing_when_the_record_is_empty_or_missing(clock, folder, capsys):
    conf(folder, "SERVICES=services")
    loaded(folder, {})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Loaded: nothing.\n" + IDLE
    write_state(folder)
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Loaded: nothing.\n" + IDLE


def test_a_service_card_did_not_start_is_said_so(clock, folder, capsys):
    conf(folder, "SERVICES=services")
    loaded(folder, {"gamma": {"since": START - 300, "job": None}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Loaded: gamma since 07:55Z (not started by card)."


def test_the_loaded_line_comes_after_the_memory_line(clock, folder, capsys):
    conf(folder, "SERVICES=services", "MEMORY=echo 73001 MiB, 97887 MiB")
    loaded(folder, {"alpha": {"since": START - 480, "job": 5}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[:3] == [
        "Memory in use: 73001 MiB, 97887 MiB", "Loaded: alpha since 07:52Z (job 5).", "Reserved: no."]


def test_status_shows_the_record_and_asks_no_health_and_changes_nothing(clock, folder, tmp_path, capsys):
    services = folder / "services"
    services.mkdir(mode=0o755)
    os.chmod(services, 0o755)
    up = tmp_path / "delta.up"
    up.touch()
    asked = tmp_path / "health.log"
    health = f"sh -c 'echo asked >> {shlex.quote(str(asked))}; test -e {shlex.quote(str(up))}'"
    (services / "delta.conf").write_text(
        f"START=true\nSTOP=true\nHEALTH={health}\nMAINTAINER=film-director-tools\n", encoding="utf-8")
    os.chmod(services / "delta.conf", 0o644)
    conf(folder, "SERVICES=services")
    loaded(folder, {})
    before = (folder / "state.json").read_bytes()
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Loaded: nothing.\n" + IDLE
    assert not asked.exists()
    assert (folder / "state.json").read_bytes() == before


def test_status_shows_the_record_even_when_the_services_folder_is_not_there(clock, folder, capsys):
    conf(folder, "SERVICES=no such folder")
    loaded(folder, {"alpha": {"since": START - 480, "job": 5}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Loaded: alpha since 07:52Z (job 5).\n" + IDLE


def test_without_services_status_has_no_loaded_line(clock, folder, capsys):
    loaded(folder, {"alpha": {"since": START - 480, "job": 5}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == IDLE


def test_status_as_json_gives_the_loaded_record(clock, folder, capsys):
    conf(folder, "SERVICES=services")
    record = {"beta": {"since": START - 120, "job": 6}, "gamma": {"since": START - 300, "job": None}}
    loaded(folder, record)
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["loaded"] == record
    write_state(folder)
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["loaded"] == {}


def test_status_as_json_without_services_has_no_loaded(clock, folder, capsys):
    loaded(folder, {"alpha": {"since": START - 480, "job": 5}})
    assert status(clock, folder, "--json") == 0
    assert "loaded" not in json.loads(capsys.readouterr().out)
