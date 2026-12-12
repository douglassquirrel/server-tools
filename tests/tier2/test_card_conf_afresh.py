"""Tier 2: card reads card.conf afresh each time it looks at the queue, so that every card run judges by the file as
it is now, not as it was when that card run started (Miao task 57; Settled 96; PLAN.md "card reads card.conf afresh").

On 12 December 2026 SHORT went from 35m to 10m while a job's card run, started before, still judged by 35m: it took a
30m job for a short one and waited for it, while every newer card run waited for it. START is 08:00Z."""
import json
import os

import pytest
from conftest import START, card_main, other_job, read_state, write_state

from servertools.cardstate import Folder

CONF = "OWNER=ana\nGRACE=5s\nSHORT=35m\nLONG_WINDOW=00:00-07:30\n"
KEEPS = "card goes on with the settings it read last.\n"


def set_conf(folder, text):
    (folder / "card.conf").write_text(text, encoding="utf-8")


def take_off(folder, number):
    """What card stop would do to a waiting job: off the queue (the test's backstop)."""
    state = read_state(folder)
    state["jobs"] = [job for job in state["jobs"] if job["id"] != number]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_a_waiting_card_run_judges_by_short_as_card_conf_says_now(clock, folder, stand_in_process, capsys):
    set_conf(folder, CONF)
    thirty = dict(other_job(7, stand_in_process, limit=1800, state="waiting", stoppable=True), size=1800)
    write_state(folder, [thirty], next_number=3)
    clock.at(10, lambda: set_conf(folder, CONF.replace("SHORT=35m", "SHORT=10m")))
    clock.at(600, lambda: take_off(folder, 7))   # without the change, job 3 would wait for job 7 for ever
    assert card_main(clock, "--dir", str(folder), "run", "--who", "bob", "--name", "read", "--limit", "1h", "--stoppable", "--",
                     "true") == 0
    assert "card: job 3 waits: 1 job goes first.\n" in capsys.readouterr().err   # job 7 was short, under 35m
    [entry] = read_state(folder)["ended"]
    assert entry["started"] == START + 10   # job 7 is long under 10m too, and job 3 comes first


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_a_held_job_starts_when_card_conf_opens_the_window_for_it(clock, folder, capsys):
    set_conf(folder, CONF)
    clock.at(10, lambda: set_conf(folder, CONF.replace("LONG_WINDOW=00:00-07:30", "LONG_WINDOW=08:00-10:00")))
    clock.at(600, lambda: (folder / "state.json").write_text(json.dumps(
        {**read_state(folder), "window": {"open": True, "until": START + 3600, "who": "ana"}}), encoding="utf-8"))
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "render", "--limit", "1h", "--", "true") == 0
    assert "card: job 1 waits: held for the long-jobs window, 00:00Z to 07:30Z.\n" in capsys.readouterr().err
    [entry] = read_state(folder)["ended"]
    assert entry["started"] == START + 10


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_each_look_at_the_state_reads_card_conf_again(folder, capsys):
    set_conf(folder, CONF)
    seen = Folder(folder)
    set_conf(folder, CONF.replace("SHORT=35m", "SHORT=10m"))
    seen.load()
    assert seen.conf["SHORT"] == 600
    set_conf(folder, CONF.replace("SHORT=35m", "SHORT=5m"))
    with seen.changing(START):
        assert seen.conf["SHORT"] == 300
    assert capsys.readouterr().err == ""


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_a_card_conf_made_wrong_keeps_the_settings_read_last_and_says_so_once(folder, capsys):
    set_conf(folder, CONF)
    seen = Folder(folder)
    set_conf(folder, CONF + "COLOUR=blue\n")
    seen.load()
    with seen.changing(START):
        pass
    assert seen.conf["SHORT"] == 2100
    assert capsys.readouterr().err == (
        "card: card.conf cannot be used now (card.conf line 5: unknown setting 'COLOUR': the settings are OWNER, "
        "SHORT, GRACE, FREE, MEMORY, SHUTDOWN, SHUTDOWN_CANCEL, SERVICES and LONG_WINDOW); " + KEEPS)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_a_card_conf_taken_away_keeps_the_settings_read_last_and_says_so_once(folder, capsys):
    set_conf(folder, CONF)
    seen = Folder(folder)
    (folder / "card.conf").unlink()
    seen.load()
    seen.load()
    assert seen.conf["SHORT"] == 2100
    assert capsys.readouterr().err == "card: card.conf cannot be used now (it is not there); " + KEEPS


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 57)")
def test_a_card_conf_mended_counts_again_and_a_new_fault_is_said_again(folder, capsys):
    set_conf(folder, CONF)
    seen = Folder(folder)
    set_conf(folder, "GRACE=5s\n")
    seen.load()
    set_conf(folder, CONF.replace("SHORT=35m", "SHORT=10m"))
    seen.load()
    assert seen.conf["SHORT"] == 600
    set_conf(folder, "GRACE=5s\n")
    seen.load()
    assert seen.conf["SHORT"] == 600
    owner = ("card: card.conf cannot be used now (card.conf names no OWNER: add a line OWNER=NAME, the name whose "
             "commands come first); " + KEEPS)
    assert capsys.readouterr().err == owner + owner
