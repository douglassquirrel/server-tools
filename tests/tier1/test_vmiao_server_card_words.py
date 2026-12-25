"""Tier 1: vmiao-server's reading of what card says is on the card, and how it says it (Settled 56)."""
import json
from datetime import datetime, timezone

import pytest

from servertools import awsserver

UTC = timezone.utc
STARTED = datetime(2026, 12, 9, 6, 35, 55, tzinfo=UTC).timestamp()
NOW = datetime(2026, 12, 9, 14, 35, 0, tzinfo=UTC).timestamp()
UNTIL = datetime(2026, 12, 9, 16, 0, 0, tzinfo=UTC).timestamp()


def status(running=None, waiting=0, reservation=None, ended=()):
    return json.dumps({
        "reservation": reservation, "running": running,
        "waiting": [{"id": 20 + n, "who": "model-bench", "state": "waiting"} for n in range(waiting)],
        "ended": [{"id": n, "who": "film", "ended": when} for n, when in enumerate(ended, 1)],
        "reservations_waiting": [], "memory": None})


def test_reads_a_job_running_jobs_waiting_and_a_reservation():
    text = status(running={"id": 7, "who": "film-director", "state": "running"}, waiting=2,
                  reservation={"who": "ana", "until": UNTIL})
    assert awsserver.read_card(text, STARTED) == {
        "running": {"id": 7, "who": "film-director"}, "waiting": 2, "reserved": {"who": "ana", "until": UNTIL},
        "idle_since": None}


def test_an_idle_card_has_been_idle_since_the_last_job_ended():
    ended = (STARTED + 3600, STARTED + 7200)
    assert awsserver.read_card(status(ended=ended), STARTED)["idle_since"] == STARTED + 7200


def test_an_idle_card_is_idle_since_the_server_started_when_nothing_ended_since():
    assert awsserver.read_card(status(ended=(STARTED - 9999,)), STARTED)["idle_since"] == STARTED
    assert awsserver.read_card(status(), STARTED)["idle_since"] == STARTED


@pytest.mark.parametrize("text", ["", "not json", "[]", "null", '{"running": null}',
                                  status().replace('"waiting": []', '"waiting": 3'),
                                  status(running={"who": "film"}), status(ended=("yesterday",))])
def test_refuses_an_answer_not_in_cards_form(text):
    with pytest.raises(ValueError):
        awsserver.read_card(text, STARTED)


def test_says_what_runs_waits_and_holds_the_card():
    card = {"running": {"id": 7, "who": "film-director"}, "waiting": 2, "reserved": {"who": "ana", "until": UNTIL},
            "idle_since": None}
    assert awsserver.card_line(card, NOW) == (
        "card: job 7 running for film-director; 2 waiting; reserved for ana until 16:00Z")
    assert awsserver.card_sentence(card, NOW) == (
        "On the card: job 7 running for film-director; 2 waiting; reserved for ana until 16:00Z. A stop cuts that off.")


def test_says_only_the_parts_that_apply():
    card = {"running": None, "waiting": 1, "reserved": None, "idle_since": None}
    assert awsserver.card_line(card, NOW) == "card: 1 waiting"


def test_says_since_when_the_card_has_been_idle():
    card = {"running": None, "waiting": 0, "reserved": None, "idle_since": NOW - 8700}
    assert awsserver.card_line(card, NOW) == "card: idle since 2026-12-09T12:10Z (2 h 25 min)"
    assert awsserver.card_sentence(card, NOW) == "The card has been idle since 12:10Z (2 h 25 min)."


def test_says_when_card_could_not_be_asked():
    card = {"problem": "cannot reach the server (ssh exit 255)"}
    assert awsserver.card_line(card, NOW) == "card: could not be asked (cannot reach the server (ssh exit 255))"
    assert awsserver.card_sentence(card, NOW) == "What is on the card could not be asked."


def test_gives_the_card_as_json():
    busy = {"running": {"id": 7, "who": "film-director"}, "waiting": 2, "reserved": {"who": "ana", "until": UNTIL},
            "idle_since": None}
    assert awsserver.card_json(busy, NOW) == {
        "running": {"id": 7, "who": "film-director"}, "waiting": 2,
        "reserved": {"who": "ana", "until": "2026-12-09T16:00:00Z"}, "idle_since": None, "idle_minutes": None}
    idle = {"running": None, "waiting": 0, "reserved": None, "idle_since": NOW - 8700}
    assert awsserver.card_json(idle, NOW) == {
        "running": None, "waiting": 0, "reserved": None, "idle_since": "2026-12-09T12:10:00Z", "idle_minutes": 145}
    assert awsserver.card_json({"problem": "no answer"}, NOW) == {"problem": "no answer"}


def test_says_a_running_job_alone():
    card = {"running": {"id": 3, "who": "film"}, "waiting": 0, "reserved": None, "idle_since": None}
    assert awsserver.card_line(card, NOW) == "card: job 3 running for film"


WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
PENDING = {"who": "ana", "until": None, "duration": 3600, "after_job": 7}


@WAITS
def test_a_reservation_that_waits_for_the_running_job_is_read_and_the_job_is_named():
    card = awsserver.read_card(status(running={"id": 7, "who": "film"}, reservation=PENDING), STARTED)
    assert card["running"] == {"id": 7, "who": "film"} and card["idle_since"] is None
    assert awsserver.card_line(card, NOW) == "card: job 7 running for film; reserved for ana once job 7 ends"
    assert awsserver.card_sentence(card, NOW) == "On the card: job 7 running for film; reserved for ana once job 7 ends. A stop cuts that off."
    assert awsserver.card_json(card, NOW)["reserved"] == {"who": "ana", "until": None, "after_jobs": [7]}


@WAITS
def test_a_reservation_that_waits_for_several_jobs_names_them():
    card = awsserver.read_card(status(running={"id": 7, "who": "film"}, reservation={**PENDING, "after_jobs": [7, 8]}), STARTED)
    assert awsserver.card_line(card, NOW).endswith("reserved for ana once jobs 7 and 8 end")
