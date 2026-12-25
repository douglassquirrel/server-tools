"""Tier 1: a job queued with `card run --give-way DURATION` starts only when no job without the mark runs, waits, or has ended within that time (PLAN.md, "card run --give-way"; Settled 256):
whose turn it is, and why a job waits, from the state alone."""
import pytest
from test_card_turns import CONF, NOW, job, state_of

from servertools import cardbase, cardgiveway, cardidle, cardstate, cardwindow

QUARTER = 900


def marked(number, give_way=QUARTER, **more):
    return {**job(number, **more), "give_way": give_way}


def ended(state, seconds_ago):
    """The state, in which a job without the mark ended so long ago."""
    return {**state, "unmarked": {"id": 7, "ended": NOW - seconds_ago}}


def turn(state):
    return cardstate.whose_turn(state, CONF, NOW)


def why(state, number):
    return cardstate.why_waiting(state, CONF, next(one for one in state["jobs"] if one["id"] == number), NOW)


def test_a_marked_job_starts_when_there_is_no_other():
    assert turn(state_of(marked(1))) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("first", [{"who": "ana"}, {"limit": 60}, {"requeued": True}])
def test_a_job_without_the_mark_goes_first_whatever_the_marked_one_is(first):
    assert turn(state_of(marked(1, **first), job(2, limit=7200))) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_marked_job_waits_after_the_last_job_without_the_mark_ended_and_then_starts():
    assert turn(ended(state_of(marked(1)), QUARTER - 1)) is None
    assert turn(ended(state_of(marked(1)), QUARTER)) == 1


def test_a_job_without_the_mark_does_not_wait_for_the_quiet():
    assert turn(ended(state_of(job(1)), 1)) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_marked_job_has_its_own_time():
    state = ended(state_of(marked(1), marked(2, give_way=60)), 100)
    assert turn(state) == 2


def test_marked_jobs_keep_cards_order_among_themselves():
    assert turn(state_of(marked(1), marked(2, limit=60), marked(3, who="ana"))) == 3


def test_a_job_that_the_long_jobs_window_holds_is_not_waited_for():
    noon = {**CONF, "LONG_WINDOW": (0, 390)}
    now = NOW - NOW % 86400 + 43200
    state = state_of(marked(1, limit=60), job(2, limit=7200))
    assert cardwindow.held(state, noon, state["jobs"][1], now) is not None
    assert cardstate.whose_turn(state, noon, now) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_why_it_waits_is_said():
    assert why(state_of(marked(1), job(2)), 1) == "it gives way, and job 2 waits"
    assert why(ended(state_of(marked(1)), 60), 1) == "it gives way until 14:00Z, as job 7 ended at 13:45Z"
    assert why(state_of(marked(1), job(2, state="running")), 1).startswith("job 2 is running")
    assert why(state_of(marked(1), job(2)), 2) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_behind_a_marked_one_that_gives_way_is_not_told_that_it_goes_first():
    state = ended(state_of(marked(1, limit=60), marked(2, limit=7200, give_way=30)), 40)
    assert (turn(state), why(state, 2)) == (2, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_end_is_kept_for_the_marked_jobs_only_when_the_job_ran_without_the_mark():
    started = {"state": "running", "started": NOW - 50}
    for one, kept in ((job(4), None), (marked(4), None), ({**job(4), **started}, {"id": 4, "ended": NOW}), ({**marked(4), **started}, None)):
        state = {**state_of(one), "ended": []}
        cardstate.record_end(state, one, NOW, "ended", 0)
        assert state.get("unmarked") == kept


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_idle_job_without_the_mark_is_not_stopped_for_one_that_would_give_way_to_it():
    running = {**job(1, state="running"), "started": NOW - 50, "stoppable": True}
    assert cardidle.waits_behind(state_of(running, marked(2)), CONF, running, NOW) is None
    assert cardidle.waits_behind(state_of(running, job(2)), CONF, running, NOW) == 2


def test_an_idle_job_with_the_mark_may_be_stopped_for_another_marked_one():
    running = {**marked(1, state="running"), "started": NOW - 50, "stoppable": True}
    assert cardidle.waits_behind(state_of(running, marked(2)), CONF, running, NOW) == 2


# The module's own three functions

def kept_back(state, number=1):
    return cardgiveway.kept_back(state, CONF, next(one for one in state["jobs"] if one["id"] == number), NOW)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_keeps_a_marked_job_back_is_said_in_words():
    assert kept_back(state_of(marked(1))) is None
    assert kept_back(state_of(marked(1), marked(2))) is None
    assert kept_back(state_of(marked(1), job(2), job(3))) == "it gives way, and job 2 waits"
    assert kept_back(state_of(marked(1), job(2, state="running"))) == "it gives way, and job 2 runs"
    assert kept_back(ended(state_of(marked(1)), 60)) == "it gives way until 14:00Z, as job 7 ended at 13:45Z"
    assert kept_back(ended(state_of(marked(1)), QUARTER)) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_without_the_mark_is_never_kept_back():
    assert kept_back(ended(state_of(job(1), job(2), job(3, state="running")), 1)) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_end_of_a_job_that_had_begun_without_the_mark_is_kept():
    state = state_of()
    for one in (job(4), {**marked(5), "started": NOW - 50}):
        cardgiveway.note_end(state, one, NOW)
    assert "unmarked" not in state
    cardgiveway.note_end(state, {**job(6), "started": NOW - 50}, NOW)
    assert state["unmarked"] == {"id": 6, "ended": NOW}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_time_is_read_in_seconds_up_to_a_day():
    assert [cardgiveway.parse_give_way(text) for text in (None, "90s", "15m", "24h")] == [None, 90, 900, 86400]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("text, words", [("25h", "card: --give-way: at most 24h"), ("15", "card: '15' is not a duration"), ("0m", "card: '0m' is not a duration")])
def test_a_time_that_is_none_is_refused(text, words):
    with pytest.raises(cardbase.CardError) as refused:
        cardgiveway.parse_give_way(text)
    assert str(refused.value).startswith(words) and refused.value.code == 2
