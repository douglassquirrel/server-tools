"""Tier 1: whose turn it is on the card, from the state alone."""
from servertools import card

CONF = {"OWNER": "ana", "SHORT": 1800, "GRACE": 60}
NOW = 1_000_000.0


def job(number, who="film", limit=3600, state="waiting", requeued=False):
    return {"id": number, "who": who, "command": ["make", str(number)], "limit": limit,
            "stoppable": False, "added": NOW - 100 + number, "state": state, "pid": 1,
            "started": None, "requeued": requeued}


def state_of(*jobs, reservation=None):
    return {"next": len(jobs) + 1, "jobs": list(jobs), "reservation": reservation, "ended": []}


def test_nobody_has_the_turn_when_nothing_waits():
    assert card.whose_turn(state_of(), CONF, NOW) is None


def test_nobody_starts_while_a_job_runs():
    assert card.whose_turn(state_of(job(1, state="running"), job(2)), CONF, NOW) is None


def test_the_first_job_added_goes_first_among_equals():
    assert card.whose_turn(state_of(job(1), job(2)), CONF, NOW) == 1


def test_the_owners_job_goes_before_an_earlier_short_job():
    assert card.whose_turn(state_of(job(1, limit=60), job(2, who="ana", limit=7200)), CONF, NOW) == 2


def test_a_short_job_goes_before_an_earlier_long_one_and_short_includes_the_limit_itself():
    assert card.whose_turn(state_of(job(1, limit=1801), job(2, limit=1800)), CONF, NOW) == 2


def test_during_a_reservation_only_the_holders_jobs_start():
    reserved = {"who": "film", "until": NOW + 60}
    assert card.whose_turn(state_of(job(1, who="ana"), job(2), reservation=reserved), CONF, NOW) == 2


def test_during_a_reservation_with_none_of_the_holders_jobs_nobody_starts():
    reserved = {"who": "ana", "until": NOW + 60}
    assert card.whose_turn(state_of(job(1), reservation=reserved), CONF, NOW) is None


def test_a_reservation_that_has_run_out_holds_nothing_back():
    reserved = {"who": "ana", "until": NOW}
    assert card.whose_turn(state_of(job(1), reservation=reserved), CONF, NOW) == 1


def test_a_job_put_back_after_a_reservation_goes_first_of_all():
    assert card.whose_turn(state_of(job(1, who="ana"), job(2, requeued=True)), CONF, NOW) == 2
