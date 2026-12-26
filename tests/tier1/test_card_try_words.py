"""Tier 1: what stops a card-try before anything is sent (PLAN.md, "card-try"; Request 78): what the look at the server found, in words."""
import pytest

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

NOW = 1_800_000_000.0          # 2027-01-15T08:00:00Z
FREE = {"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [], "holds": []}


def in_the_way(**status):
    from servertools import cardtry
    return cardtry.in_the_way({**FREE, **status}, "film", NOW)


def job(who, **more):
    return {"id": 7, "who": who, **more}


def test_an_idle_card_and_what_is_ones_own_are_not_in_the_way():
    ours = {"reservation": {"who": "film", "until": NOW + 60}, "running": job("film"), "running_beside": [job("film")], "waiting": [job("film")], "ended": [job("film", ended=NOW - 5)],
            "reservations_waiting": [{"who": "film"}], "holds": [{"id": 1, "who": "film", "until": NOW + 60, "what": "x"}]}
    assert in_the_way() is None and in_the_way(**ours) is None


@pytest.mark.parametrize("status, words", [
    ({"running": job("lab")}, "lab's job 7 runs"),
    ({"running": job("film"), "running_beside": [job("lab")]}, "lab's job 7 runs"),
    ({"waiting": [job("film"), job("lab")]}, "lab's job 7 waits"),
    ({"reservation": {"who": "lab", "until": NOW + 3600}}, "the card is reserved for lab until 09:00Z"),
    ({"reservations_waiting": [{"who": "lab"}]}, "lab waits for a reservation of the card"),
    ({"holds": [{"id": 3, "who": "lab", "until": NOW + 3600, "what": "the $third"}]}, "lab says until 09:00Z that a piece of work is going on (hold 3: the $third)"),
    ({"ended": [job("lab", ended=NOW - 899)]}, "lab's job 7 ended at 07:45Z, less than 15 minutes ago: it may be one of a chain")])
def test_what_is_another_projects_is_in_the_way(status, words):
    assert in_the_way(**status) == words


def test_all_that_is_in_the_way_is_said_and_of_what_ended_only_the_last_of_each_project():
    assert in_the_way(running=job("lab"), ended=[job("lab", ended=NOW - 60), {**job("voices", ended=NOW - 120), "id": 4}, {**job("voices", ended=NOW - 60), "id": 5}]) == (
        "lab's job 7 runs; lab's job 7 ended at 07:59Z, less than 15 minutes ago: it may be one of a chain; voices's job 5 ended at 07:59Z, less than 15 minutes ago: it may be one of a chain")


def test_what_ended_longer_ago_is_not_in_the_way():
    assert in_the_way(ended=[job("lab", ended=NOW - 900)]) is None


@pytest.mark.parametrize("look, words", [
    ({"user": 0}, "the login on gex is root, and what is tried is an account's: give --run-as ACCOUNT"),
    ({"drive": True}, "a private drive is open on gex: nothing is tried beside it"),
    ({"drive": "Permission denied"}, "whether a private drive is open on gex cannot be told (Permission denied): nothing is tried there")])
def test_what_a_look_finds_that_is_no_matter_of_the_card(look, words):
    from servertools import cardtry
    assert cardtry.why_not({"user": 501, "drive": False, "folder": False, "project": True, **look}, "gex", "/work/film/card-try-1", "film", None) == words
