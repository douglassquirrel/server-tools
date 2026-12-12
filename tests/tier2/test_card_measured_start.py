"""Tier 2: card keeps how long each service's last start took to answer, and counts that in a job's size in place of
the service's WAIT, which is only the longest card waits (Miao tasks 63a, in cardload.py, and 63b, in cardjobs.py;
film-director-tools' Request 13; Settled 103). START is 08:00Z; LONG_WINDOW=00:00-07:30 is shut."""
import json
import os

import pytest
from conftest import START, card_main, end, other_job, read_state, write_state
from test_card_start_used import service, up_at, write_service

from servertools import card, cardload


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def comfy(folder, marks):
    """card.conf with SHORT=10m and the window shut by day, and a service alpha whose WAIT is 5m."""
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\nSHORT=10m\nLONG_WINDOW=00:00-07:30\nSERVICES=services\n",
                                      encoding="utf-8")
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha", wait="5m"))
    write_state(folder)
    return folder


def with_starts(folder, starts):
    state = read_state(folder)
    state["starts"] = starts
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def job(number=5, uses=("alpha",)):
    return {"id": number, "who": "film", "uses": list(uses), "keeps": [], "stoppable": False, "limit": 600,
            "state": "running"}


def size_while_waiting(clock, folder, process, number, *args):
    """Queue a job behind job 1 (the stand-in), and give its size as card kept it while it waited."""
    state = read_state(folder)   # keeping its starts and loaded records
    state.update(jobs=[other_job(1, process)], next=2)
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    seen = {}
    clock.at(1, lambda: (seen.update(read_state(folder)), end(process), (folder.parent / "marks" / "alpha.up").touch()))
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "picture", "--stoppable", *args, "--",
                     "true") == 0
    return next(entry["size"] for entry in seen["jobs"] if entry["id"] == number)


# 63a: the measure kept

@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 63a)")
def test_a_start_that_answers_keeps_how_long_it_took(clock, comfy, marks):
    up_at(clock, marks, 42, "alpha")
    cardload.start_used(card.Folder(str(comfy)), job(), clock)
    assert read_state(comfy)["starts"] == {"alpha": 42}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 63a)")
def test_a_later_start_replaces_the_measure(clock, comfy, marks):
    with_starts(comfy, {"alpha": 200})
    up_at(clock, marks, 6, "alpha")
    cardload.start_used(card.Folder(str(comfy)), job(), clock)
    assert read_state(comfy)["starts"] == {"alpha": 6}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 63a)")
def test_the_measures_of_other_services_are_kept(clock, comfy, marks):
    with_starts(comfy, {"beta": 90})
    up_at(clock, marks, 10, "alpha")
    cardload.start_used(card.Folder(str(comfy)), job(), clock)
    assert read_state(comfy)["starts"] == {"alpha": 10, "beta": 90}


def test_a_start_that_never_answers_keeps_no_measure(clock, comfy, marks):
    with pytest.raises(card.CardError):
        cardload.start_used(card.Folder(str(comfy)), job(), clock)
    assert "alpha" not in read_state(comfy).get("starts", {})


def test_a_service_already_up_is_not_measured(clock, comfy, marks):
    (marks / "alpha.up").touch()
    cardload.start_used(card.Folder(str(comfy)), job(), clock)
    assert "alpha" not in read_state(comfy).get("starts", {})


# 63b: the measure counted in a job's size

@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 63b)")
def test_a_jobs_size_counts_the_services_last_start_in_place_of_its_wait(clock, comfy, stand_in_process):
    with_starts(comfy, {"alpha": 10})
    assert size_while_waiting(clock, comfy, stand_in_process, 2, "--limit", "20m", "--expect", "6m",
                              "--uses", "alpha") == 370


def test_a_service_never_measured_counts_its_wait_as_before(clock, comfy, stand_in_process):
    assert size_while_waiting(clock, comfy, stand_in_process, 2, "--limit", "20m", "--expect", "6m",
                              "--uses", "alpha") == 660


def test_a_service_loaded_counts_nothing_as_before(clock, comfy, stand_in_process):
    with_starts(comfy, {"alpha": 10})
    state = read_state(comfy)
    state["loaded"] = {"alpha": {"since": START - 60, "job": None}}
    (comfy / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert size_while_waiting(clock, comfy, stand_in_process, 2, "--limit", "20m", "--expect", "6m",
                              "--uses", "alpha") == 360


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 63b)")
def test_a_picture_expected_6m_from_a_cold_service_that_starts_in_seconds_is_not_held(clock, comfy, capsys):
    with_starts(comfy, {"alpha": 10})
    up_at(clock, comfy.parent / "marks", 3, "alpha")
    clock.at(120, lambda: (comfy / "state.json").write_text(json.dumps(   # a backstop: the window opened by hand
        {**read_state(comfy), "window": {"open": True, "until": START + 3600, "who": "ana"}}), encoding="utf-8"))
    assert card_main(clock, "--dir", str(comfy), "run", "--who", "film", "--name", "picture", "--limit", "20m",
                     "--expect", "6m", "--uses", "alpha", "--", "true") == 0
    assert "held" not in capsys.readouterr().err
    [entry] = read_state(comfy)["ended"]
    assert entry["started"] < START + 60


def test_a_picture_expected_6m_from_a_service_never_measured_is_held_as_before(clock, comfy, capsys):
    assert card_main(clock, "--dir", str(comfy), "run", "--who", "film", "--name", "picture", "--limit", "20m",
                     "--expect", "6m", "--uses", "alpha", "--no-wait", "--", "true") == 121
    assert "held for the long-jobs window" in capsys.readouterr().err


def test_a_job_expected_40m_is_long_whatever_its_services(clock, comfy, capsys):
    with_starts(comfy, {"alpha": 1})
    assert card_main(clock, "--dir", str(comfy), "run", "--who", "film", "--name", "render", "--limit", "1h",
                     "--expect", "40m", "--uses", "alpha", "--no-wait", "--", "true") == 121
    assert "held for the long-jobs window" in capsys.readouterr().err
