"""Tier 2: card's record of loaded services does not outlive the machine (Miao task 87b; PLAN.md, "card: a record of what
is loaded that does not outlive the machine"; Squirrel, 15 December 2026).

When a machine stops, the services on it die, but card is not running to say so: on 15 December 2026, aws came back with
`card status` still saying `Loaded: comfyui-shared since 18:40Z ...` while no memory was in use. A service on the record
whose `since` is before the machine's last boot (now minus the uptime) cannot be running: card leaves it out of what it
shows (`status`, `status --json`) and takes it off the record the next time it changes its state. One that began at the
boot itself or later stays, and so does everything when the uptime cannot be read. No HEALTH is asked. The uptime is
`cardstate.machine_uptime()`, given here as a number of seconds, or None."""
import json

import pytest
from conftest import START, card_main, read_state, write_state

from servertools import cardstate

OLD = {"since": START - 7200, "job": 5}     # before the boot
NEW = {"since": START - 300, "job": 6}      # after it


def uptime(monkeypatch, seconds):
    monkeypatch.setattr(cardstate, "machine_uptime", lambda path=None: seconds, raising=False)


def loaded(folder, record):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["loaded"] = record
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def configure(folder):
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\nSERVICES=services\n", encoding="utf-8")


def status(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "status", *extra)


@pytest.fixture
def up_600s(monkeypatch):
    uptime(monkeypatch, 600.0)    # the machine started at START - 600


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_leaves_out_a_service_loaded_before_the_last_boot(clock, folder, capsys, up_600s):
    configure(folder)
    loaded(folder, {"alpha": OLD, "beta": NEW})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Loaded: beta since 07:55Z (job 6)."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_loaded_nothing_when_every_entry_is_from_before_the_boot(clock, folder, capsys, up_600s):
    configure(folder)
    loaded(folder, {"alpha": OLD, "gamma": {"since": START - 900, "job": None}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Loaded: nothing."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_json_leaves_out_a_service_loaded_before_the_last_boot(clock, folder, capsys, up_600s):
    configure(folder)
    loaded(folder, {"alpha": OLD, "beta": NEW})
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["loaded"] == {"beta": NEW}


def test_a_service_loaded_at_the_boot_itself_stays(clock, folder, capsys, up_600s):
    configure(folder)
    loaded(folder, {"alpha": {"since": START - 600, "job": 7}})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Loaded: alpha since 07:50Z (job 7)."


def test_nothing_is_left_out_when_the_uptime_cannot_be_read(clock, folder, capsys, monkeypatch):
    uptime(monkeypatch, None)
    configure(folder)
    loaded(folder, {"alpha": OLD, "beta": NEW})
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Loaded: alpha since 06:00Z (job 5); beta since 07:55Z (job 6)."


def test_status_changes_nothing_in_the_file(clock, folder, capsys, up_600s):
    configure(folder)
    loaded(folder, {"alpha": OLD, "beta": NEW})
    before = (folder / "state.json").read_bytes()
    assert status(clock, folder) == 0
    assert (folder / "state.json").read_bytes() == before


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_run_takes_a_service_from_before_the_boot_off_the_record(clock, folder, up_600s):
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\n", encoding="utf-8")
    loaded(folder, {"alpha": OLD, "beta": NEW})
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "clip", "--limit", "2m", "--", "true") == 0
    assert read_state(folder)["loaded"] == {"beta": NEW}


def test_a_run_leaves_the_record_as_it_is_when_the_uptime_cannot_be_read(clock, folder, monkeypatch):
    uptime(monkeypatch, None)
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\n", encoding="utf-8")
    loaded(folder, {"alpha": OLD, "beta": NEW})
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "clip", "--limit", "2m", "--", "true") == 0
    assert read_state(folder)["loaded"] == {"alpha": OLD, "beta": NEW}
