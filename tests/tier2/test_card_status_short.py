"""Tier 2: card status --json gives card.conf's SHORT, and whether card counts each running and waiting job as short
(Miao task 60; bernstein's Request 68; Settled 100). A job is short when its size, else its limit, is at most SHORT."""
import json
import os

import pytest
from conftest import card_main, other_job, write_state


def status_json(clock, folder, capsys):
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    return json.loads(capsys.readouterr().out)


def with_conf(folder, text):
    (folder / "card.conf").write_text(text, encoding="utf-8")


def sized(number, process, size=None, state="waiting", limit=3600, **more):
    job = other_job(number, process, state=state, limit=limit, **more)
    if size is not None:
        job["size"] = size
    return job


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_status_json_gives_short_in_seconds_as_card_conf_has_it(clock, folder, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    assert status_json(clock, folder, capsys)["short"] == 600


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_status_json_gives_cards_own_short_when_card_conf_names_none(clock, folder, capsys):
    assert status_json(clock, folder, capsys)["short"] == 1800


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_each_running_and_waiting_job_says_whether_card_counts_it_as_short(clock, folder, stand_in_process, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    write_state(folder, [sized(1, stand_in_process, size=300, state="running"),
                         sized(2, stand_in_process, size=480), sized(3, stand_in_process, size=2700)])
    seen = status_json(clock, folder, capsys)
    assert seen["running"]["short"] is True
    assert {job["id"]: job["short"] for job in seen["waiting"]} == {2: True, 3: False}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_a_job_whose_size_is_short_exactly_is_short(clock, folder, stand_in_process, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    write_state(folder, [sized(2, stand_in_process, size=600)])
    assert status_json(clock, folder, capsys)["waiting"][0]["short"] is True


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_a_job_queued_before_sizes_were_kept_is_judged_by_its_limit(clock, folder, stand_in_process, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    write_state(folder, [sized(2, stand_in_process, limit=300), sized(3, stand_in_process, limit=3600)])
    assert {job["id"]: job["short"] for job in status_json(clock, folder, capsys)["waiting"]} == {2: True, 3: False}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 60)")
def test_short_changed_in_card_conf_between_two_looks_shows_the_new_one(clock, folder, stand_in_process, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=35m\n")
    write_state(folder, [sized(2, stand_in_process, size=1800)])
    first = status_json(clock, folder, capsys)
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    second = status_json(clock, folder, capsys)
    assert (first["short"], first["waiting"][0]["short"]) == (2100, True)
    assert (second["short"], second["waiting"][0]["short"]) == (600, False)


def test_the_text_form_of_status_says_nothing_new(clock, folder, stand_in_process, capsys):
    with_conf(folder, "OWNER=ana\nGRACE=5s\nSHORT=10m\n")
    write_state(folder, [sized(2, stand_in_process, size=480)])
    capsys.readouterr()
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "short" not in capsys.readouterr().out


def test_status_json_writes_nothing_in_the_state(clock, folder, stand_in_process, capsys):
    write_state(folder, [sized(2, stand_in_process, size=480)])
    before = (folder / "state.json").read_bytes()
    status_json(clock, folder, capsys)
    assert (folder / "state.json").read_bytes() == before
