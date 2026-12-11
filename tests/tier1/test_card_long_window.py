"""Tier 1: the long-jobs window (bernstein's Request 61; PLAN.md "card: long jobs wait for a long-jobs window").

Long means a job's size (its limit, plus the WAIT of each service it uses that was not loaded when it was queued) is
over SHORT. Outside LONG_WINDOW a long job that cannot be stopped is held; inside it, it starts if it would end before
the window shuts. The owner's jobs are never held (open question 48's default)."""
import calendar
import importlib

import pytest

from servertools import card
from servertools.cardstate import whose_turn, why_waiting

CONF = {"OWNER": "ana", "SHORT": 300, "GRACE": 60, "LONG_WINDOW": (0, 390)}
DAY = calendar.timegm((2027, 1, 15, 0, 0, 0))
START = DAY + 8 * 3600  # 08:00Z: the window is shut


def window():
    """cardwindow, the module the code is to bring."""
    return importlib.import_module("servertools.cardwindow")


def at(hours, minutes=0, day=DAY):
    return day + hours * 3600 + minutes * 60


def job(number, who="film", limit=3600, stoppable=False, state="waiting", **extra):
    return {"id": number, "who": who, "command": ["make", str(number)], "limit": limit,
            "stoppable": stoppable, "added": START - 100 + number, "state": state, "pid": 1,
            "started": None, "requeued": False, **extra}


def state_of(*jobs, reservation=None, window_set=None):
    state = {"next": len(jobs) + 1, "jobs": list(jobs), "reservation": reservation, "ended": []}
    if window_set is not None:
        state["window"] = window_set
    return state


# card.conf's LONG_WINDOW

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_reads_long_window_as_minutes_of_the_day_in_utc():
    assert card.parse_conf("OWNER=ana\nLONG_WINDOW=00:00-06:30\n")["LONG_WINDOW"] == (0, 390)


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_reads_a_long_window_that_crosses_midnight():
    assert card.parse_conf("OWNER=ana\nLONG_WINDOW=22:00-04:15\n")["LONG_WINDOW"] == (1320, 255)


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
@pytest.mark.parametrize("value", ["night", "00:00", "24:00-06:30", "00:00-06:60", "06:30-06:30", "00:00-06:30-07:00"])
def test_refuses_a_long_window_that_is_not_one_naming_the_line(value):
    with pytest.raises(card.CardError) as caught:
        card.parse_conf(f"OWNER=ana\nLONG_WINDOW={value}\n")
    assert (caught.value.code, caught.value.message) == (
        120,
        (f"card: card.conf line 2: LONG_WINDOW: '{value}' is not a window: give its start and end in UTC as "
         "HH:MM-HH:MM, such as 00:00-06:30 (it may cross midnight)"),
    )


def test_without_long_window_card_conf_has_none():
    assert "LONG_WINDOW" not in card.parse_conf("OWNER=ana\n")


# Whose turn, with the window

def test_without_long_window_a_long_job_that_cannot_be_stopped_starts_by_day():
    conf = {key: value for key, value in CONF.items() if key != "LONG_WINDOW"}
    assert whose_turn(state_of(job(1)), conf, START) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_outside_the_window_a_long_job_that_cannot_be_stopped_is_held():
    held = job(1)
    state = state_of(held)
    assert (whose_turn(state, CONF, START), why_waiting(state, CONF, held, START)) == (
        None, "held for the long-jobs window, 00:00Z to 06:30Z")


def test_outside_the_window_a_long_job_that_can_be_stopped_starts_when_nothing_else_waits():
    assert whose_turn(state_of(job(1, stoppable=True)), CONF, START) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_held_long_job_is_passed_over_for_the_next_long_one_that_may_start():
    assert whose_turn(state_of(job(1), job(2, stoppable=True)), CONF, START) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_held_job_is_not_counted_among_those_that_go_first():
    state = state_of(job(1), job(2, stoppable=True), job(3, stoppable=True))
    assert why_waiting(state, CONF, state["jobs"][2], START) == "1 job goes first"


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_held_job_says_it_is_held_even_while_another_job_runs():
    held = job(2)
    state = state_of(job(1, limit=60, state="running", started=START - 10), held)
    assert why_waiting(state, CONF, held, START) == "held for the long-jobs window, 00:00Z to 06:30Z"


def test_short_jobs_are_never_held():
    assert whose_turn(state_of(job(1, limit=300)), CONF, START) == 1


def test_the_owners_long_job_is_never_held():
    assert whose_turn(state_of(job(1, who="ana")), CONF, START) == 1


def test_inside_the_window_a_long_job_that_would_end_before_it_shuts_starts():
    assert whose_turn(state_of(job(1, limit=2 * 3600)), CONF, at(1)) == 1


def test_inside_the_window_a_long_job_ending_exactly_as_it_shuts_starts():
    assert whose_turn(state_of(job(1, limit=2 * 3600)), CONF, at(4, 30)) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_inside_the_window_a_long_job_that_would_run_past_its_end_is_held():
    held = job(1, limit=2 * 3600)
    state = state_of(held)
    assert (whose_turn(state, CONF, at(5)), why_waiting(state, CONF, held, at(5))) == (
        None, "held: it would not end before the long-jobs window shuts at 06:30Z")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_window_shuts_at_its_end_and_opens_at_its_start():
    assert [whose_turn(state_of(job(1, limit=600)), CONF, moment) for moment in
            (at(0) - 1, at(0), at(6, 20), at(6, 30))] == [None, 1, 1, None]


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_window_that_crosses_midnight_is_open_either_side_of_it_and_shuts_on_the_next_day():
    conf = {**CONF, "LONG_WINDOW": (1320, 240)}
    two_hours = job(1, limit=2 * 3600)
    assert [whose_turn(state_of(two_hours), conf, moment) for moment in (at(21), at(23), at(1), at(3))] == [
        None, 1, 1, None]
    assert why_waiting(state_of(two_hours), conf, two_hours, at(3)) == (
        "held: it would not end before the long-jobs window shuts at 04:00Z")


def test_a_window_opened_by_hand_lets_a_long_job_start_whatever_its_size():
    opened = {"open": True, "until": at(0, day=DAY + 86400), "who": "ana"}
    assert whose_turn(state_of(job(1, limit=20 * 3600), window_set=opened), CONF, START) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_window_shut_by_hand_holds_a_long_job_inside_its_hours():
    shut = {"open": False, "until": at(6, 30), "who": "ana"}
    assert whose_turn(state_of(job(1, limit=600), window_set=shut), CONF, at(1)) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_window_set_by_hand_counts_no_longer_once_its_time_has_passed():
    opened = {"open": True, "until": at(7), "who": "ana"}
    assert whose_turn(state_of(job(1), window_set=opened), CONF, START) is None


# A job's size

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_job_whose_size_is_over_short_is_long_though_its_limit_is_not():
    assert whose_turn(state_of(job(1, limit=200, size=400)), CONF, START) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_jobs_are_ranked_short_or_long_by_their_size():
    state = state_of(job(1, limit=200, size=400, stoppable=True), job(2, limit=250, size=250))
    assert whose_turn(state, CONF, START) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_jobs_size_is_its_limit_and_the_wait_of_each_service_it_uses_that_is_not_loaded():
    assert window().job_size(60, ["a", "b", "c"], {"a": 600, "b": 120, "c": 30}, {"a": {"since": 1}}) == 210


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_jobs_size_with_no_services_is_its_limit():
    assert window().job_size(60, [], {}, {}) == 60


# The window as card status shows it

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_window_line_when_shut_by_its_hours():
    assert window().window_line(state_of(), CONF, START) == (
        "Long-jobs window: 00:00Z to 06:30Z, shut (opens in 16h).")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_window_line_when_open_by_its_hours():
    assert window().window_line(state_of(), CONF, at(1)) == (
        "Long-jobs window: 00:00Z to 06:30Z, open (shuts in 5h30m).")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_window_line_when_opened_by_hand():
    opened = {"open": True, "until": at(0, day=DAY + 86400), "who": "ana"}
    assert window().window_line(state_of(window_set=opened), CONF, START) == (
        "Long-jobs window: 00:00Z to 06:30Z, open: opened by ana until 00:00Z, then by its hours.")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_window_line_when_shut_by_hand():
    shut = {"open": False, "until": at(6, 30), "who": "ana"}
    assert window().window_line(state_of(window_set=shut), CONF, at(1)) == (
        "Long-jobs window: 00:00Z to 06:30Z, shut: shut by ana until 06:30Z, then by its hours.")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_no_window_line_without_long_window():
    conf = {key: value for key, value in CONF.items() if key != "LONG_WINDOW"}
    assert window().window_line(state_of(), conf, START) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_next_edge_of_the_window_by_its_hours():
    assert [window().next_edge(CONF, moment) for moment in (START, at(1), at(6, 30))] == [
        at(0, day=DAY + 86400), at(6, 30), at(0, day=DAY + 86400)]


# A long job running by day gives way to a short one

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_by_day_a_running_long_stoppable_job_gives_way_to_a_waiting_short_one():
    running = job(1, stoppable=True, state="running", started=START - 60)
    state = state_of(running, job(2, limit=120))
    assert window().gives_way_to(state, CONF, running, START) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_running_long_job_does_not_give_way_inside_the_window():
    running = job(1, stoppable=True, state="running", started=at(1))
    assert window().gives_way_to(state_of(running, job(2, limit=120)), CONF, running, at(2)) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_running_long_job_gives_way_to_no_long_job():
    running = job(1, stoppable=True, state="running", started=START - 60)
    assert window().gives_way_to(state_of(running, job(2, stoppable=True)), CONF, running, START) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_owners_running_long_job_does_not_give_way():
    running = job(1, who="ana", stoppable=True, state="running", started=START - 60)
    assert window().gives_way_to(state_of(running, job(2, limit=120)), CONF, running, START) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_without_long_window_a_running_long_job_does_not_give_way():
    conf = {key: value for key, value in CONF.items() if key != "LONG_WINDOW"}
    running = job(1, stoppable=True, state="running", started=START - 60)
    assert window().gives_way_to(state_of(running, job(2, limit=120)), conf, running, START) is None
