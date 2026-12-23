"""Tier 1: the end of a job that had run, was put back in the queue (for a reservation, or for a short job by day) and
was then taken off while it waited to run again (PLAN.md, "More small mends for card and the help", item 4). Seen on a
server on 23 December 2026: such a job's end read "taken off ... before it started", though it had run for minutes.
A job put back after running carries `ran`; the record of its end keeps it, and the ending line says so."""
import pytest

from servertools.cardstate import ending_line, record_end

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
START = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def job(**extra):
    return {"id": 4, "who": "film", "command": ["make", "it now"], "limit": 600, "stoppable": True,
            "added": START - 600, "state": "waiting", "pid": 1, "started": None, "requeued": True, "name": None,
            "uses": [], "keeps": [], "size": 600, "expect": None, **extra}


def state_with(one):
    return {"next": 5, "jobs": [one], "reservation": None, "ended": []}


def ended(how, **extra):
    return {"id": 4, "who": "film", "command": ["make", "it now"], "exit": None, "how": how, "started": None,
            "ended": START - 60, "name": None, "expect": None, **extra}


@WAITING
def test_the_record_of_its_end_keeps_that_it_had_run():
    state = state_with(job(ran=True))
    record_end(state, state["jobs"][0], START, "card stopped", None)
    assert state["ended"] == [{"id": 4, "who": "film", "command": ["make", "it now"], "exit": None, "how": "card stopped",
                               "started": None, "ended": START, "name": None, "expect": None, "ran": True}]


@pytest.mark.parametrize("extra", [{}, {"ran": False}])
def test_the_record_of_any_other_end_has_no_such_key(extra):
    state = state_with(job(**extra))
    record_end(state, state["jobs"][0], START, "card stopped", None)
    assert state["ended"] == [{"id": 4, "who": "film", "command": ["make", "it now"], "exit": None, "how": "card stopped",
                               "started": None, "ended": START, "name": None, "expect": None}]


@WAITING
def test_taken_off_as_card_was_stopped_while_it_waited_to_run_again():
    assert ending_line(ended("card stopped", ran=True)) == (
        "job 4 (film) taken off at 07:59Z while it waited to run again, as card itself was stopped: make 'it now'")


@WAITING
def test_taken_off_by_card_stop_while_it_waited_to_run_again():
    assert ending_line(ended("stopped by card stop", ran=True)) == (
        "job 4 (film) taken off at 07:59Z by card stop, while it waited to run again: make 'it now'")


def test_a_job_that_never_ran_is_still_taken_off_before_it_started():
    assert ending_line(ended("card stopped")) == (
        "job 4 (film) taken off at 07:59Z before it started, as card itself was stopped: make 'it now'")
    assert ending_line(ended("stopped by card stop", ran=False)) == (
        "job 4 (film) taken off at 07:59Z by card stop, before it started: make 'it now'")


def test_a_job_that_ran_again_and_ended_is_said_as_any_other():
    entry = ended("ended", ran=True)
    entry.update(exit=0, started=START - 60 - 2400)
    assert ending_line(entry) == "job 4 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'"


def test_the_record_of_its_end_after_it_ran_again_has_no_such_key():
    state = state_with(job(ran=True, state="running", started=START - 300))
    record_end(state, state["jobs"][0], START, "ended", 0)
    assert state["ended"][0]["started"] == START - 300 and "ran" not in state["ended"][0]
