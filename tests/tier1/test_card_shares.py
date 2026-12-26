"""Tier 1: `card run --shares SERVICE`, several jobs at once on one model, by consent (PLAN.md, "card run --shares SERVICE"; Settled 267): whose turn it is, why a job waits, who gives way by day, and when a
reservation begins, from the state alone. Every other job is alone on the card, as before."""
import pytest
from test_card_turns import CONF, NOW, job, state_of

from servertools import cardidle, cardstate, cardwindow

RUNS = {"state": "running", "started": NOW - 60, "taken": NOW - 90}


def one(number, running=False, **more):
    """A job that shares nothing."""
    facts = {key: value for key, value in more.items() if key in ("who", "limit", "requeued")}
    return {**job(number, **facts), **(RUNS if running else {}), **more}


def sharer(number, running=False, service="flash", most=3, **more):
    return {**one(number, running, **more), "uses": [service], "shares": service, "share_most": most}


def turn(*jobs, conf=CONF, **state):
    return cardstate.whose_turn({**state_of(*jobs), **state}, conf, NOW)


def why(number, *jobs, conf=CONF, **state):
    whole = {**state_of(*jobs), **state}
    return cardstate.why_waiting(whole, conf, next(each for each in jobs if each["id"] == number), NOW)


# Who may start beside others

def test_a_sharer_starts_beside_jobs_that_share_the_same_service():
    assert turn(sharer(1, True), sharer(2)) == 2
    assert turn(sharer(1, True), sharer(2, True), sharer(3)) == 3
    assert why(2, sharer(1, True), sharer(2)) is None


def test_no_more_run_than_the_service_allows():
    assert turn(sharer(1, True, most=2), sharer(2, True, most=2), sharer(3, most=2)) is None
    assert turn(sharer(1, True, most=1), sharer(2, most=1)) is None


def test_the_smallest_number_among_them_counts_when_the_file_was_changed_meanwhile():
    assert turn(sharer(1, True, most=1), sharer(2, most=7)) is None
    assert turn(sharer(1, True, most=7), sharer(2, most=1)) is None


@pytest.mark.parametrize("running, waiting", [
    (sharer(1, True), one(2)), (sharer(1, True), one(2, uses=["flash"])), (sharer(1, True), sharer(2, service="other")),
    (one(1, True), sharer(2)), (one(1, True, uses=["flash"]), sharer(2)), (one(1, True), one(2))])
def test_whoever_does_not_share_the_same_service_is_alone_on_the_card(running, waiting):
    assert turn(running, waiting) is None
    assert why(2, running, waiting) == "job 1 (film) is running, since 13:45Z"


def test_one_job_that_does_not_share_among_those_running_lets_nobody_join():
    assert turn(sharer(1, True), one(2, True), sharer(3)) is None


def test_nobody_joins_while_a_job_is_still_getting_the_service_ready():
    assert turn(sharer(1, True, preparing=True), sharer(2)) is None


def test_with_nothing_running_a_sharer_takes_its_turn_as_any_job():
    assert turn(sharer(1), one(2, limit=60)) == 2
    assert turn(sharer(1), one(2)) == 1


# Nobody starves

def test_nobody_joins_past_a_job_that_goes_first_and_cannot_share():
    assert turn(sharer(1, True), one(2, limit=60), sharer(3, limit=60)) is None
    assert turn(sharer(1, True), sharer(2, service="other"), sharer(3)) is None


def test_a_job_behind_one_that_cannot_share_does_not_hinder_it():
    assert turn(sharer(1, True), sharer(2, limit=60), one(3)) == 2


def test_a_job_that_may_not_start_itself_is_passed_over_as_before():
    held = {**CONF, "LONG_WINDOW": (0, 1)}
    assert cardwindow.held(state_of(one(2, limit=7200)), held, one(2, limit=7200), NOW) is not None
    assert turn(sharer(1, True), one(2, limit=7200), sharer(3, limit=60), conf=held) == 3
    assert turn(sharer(1, True), one(2, limit=60, give_way=900), sharer(3)) == 3


def test_marked_jobs_share_among_themselves_and_not_with_one_that_is_not_marked():
    assert turn(sharer(1, True, give_way=900), sharer(2, give_way=900)) == 2
    assert turn(sharer(1, True), sharer(2, give_way=900)) is None
    assert why(2, sharer(1, True), sharer(2, give_way=900)) == "it gives way, and job 1 runs"


# Reservations

def held_by(who, until=NOW + 600, **more):
    return {"reservation": {"who": who, "until": until, **more}}


def test_the_holder_of_a_reservation_may_share_with_itself():
    assert turn(sharer(1, True, who="ana"), sharer(2, who="ana"), **held_by("ana")) == 2


def test_nobody_joins_while_a_reservation_waits_for_anothers_job_to_end():
    assert turn(sharer(1, True), sharer(2), **held_by("ana")) is None
    assert turn(sharer(1, True), sharer(2, who="ana"), **held_by("ana")) is None
    assert turn(sharer(1, True), sharer(2, who="ana"), **held_by("ana", until=None, after_job=1, duration=600)) is None


def test_a_reservation_after_the_jobs_that_run_begins_when_the_last_of_them_has_ended():
    state = {**state_of(sharer(1, True), sharer(2, True)), **held_by("ana", until=None, after_job=1, after_jobs=[1, 2], duration=600)}
    cardstate.record_end(state, state["jobs"][0], NOW, "ended", 0)
    assert state["reservation"]["until"] is None
    cardstate.record_end(state, state["jobs"][0], NOW + 5, "ended", 0)
    assert state["reservation"] == {"who": "ana", "until": NOW + 605}


def test_the_words_for_such_a_reservation_name_all_the_jobs():
    waits = {"who": "ana", "until": None, "after_job": 1, "after_jobs": [1, 2, 4], "duration": 600}
    assert cardstate.pending_words(waits) == "for ana for 10m once jobs 1, 2 and 4 end"
    assert cardstate.pending_words({key: value for key, value in waits.items() if key != "after_jobs"}) == "for ana for 10m once job 1 ends"


# Why a job waits

def test_the_new_reasons_in_words():
    assert why(3, sharer(1, True, most=2), sharer(2, True, most=2), sharer(3, most=2)) == "flash is shared by 2 jobs, the most that its file allows (SHARE=2)"
    assert why(2, sharer(1, True, most=1), sharer(2, most=1)) == "flash is shared by 1 job, the most that its file allows (SHARE=1)"
    assert why(2, sharer(1, True, preparing=True), sharer(2)) == "job 1 is still getting flash ready"
    assert why(3, sharer(1, True), sharer(2, True, name="b"), one(3)) == 'job 1 (film) and job 2 "b" (film) are running, sharing flash'
    assert why(3, sharer(1, True), one(2, limit=60), sharer(3)) == "1 job goes first"


# By day a long job gives way to a short one (the long-jobs window, shut now)

DAY = {**CONF, "LONG_WINDOW": (0, 1)}


def giving(*jobs, conf=DAY):
    """Which of the running jobs give way, and to whom."""
    state = state_of(*jobs)
    found = {each["id"]: cardwindow.gives_way_to(state, conf, each, NOW) for each in jobs if each["state"] == "running"}
    return {number: to for number, to in found.items() if to is not None}


def long(number, **more):
    return sharer(number, True, limit=7200, stoppable=True, **more)


def test_nobody_gives_way_to_a_short_job_that_can_join_as_it_is():
    assert giving(long(1), sharer(2, limit=60)) == {}


def test_nobody_gives_way_to_a_short_job_that_can_join_once_the_service_is_ready():
    assert giving(long(1, preparing=True), sharer(2, limit=60)) == {}


def test_one_gives_way_when_one_place_is_enough():
    assert giving(long(1, most=2), long(2, most=2), sharer(3, most=2, limit=60)) == {2: 3}


def test_all_give_way_to_a_short_job_that_needs_the_card_alone():
    assert giving(long(1), long(2), one(3, limit=60)) == {1: 3, 2: 3}


def test_nobody_gives_way_when_one_that_cannot_be_stopped_keeps_the_card_all_the_same():
    assert giving(long(1), sharer(2, True, limit=60), one(3, limit=60)) == {}


# A job that is idle

def test_an_idle_sharer_ends_only_for_a_job_that_could_then_start():
    jobs = [sharer(1, True, most=2), sharer(2, True, most=2), sharer(3, most=2)]
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) == 3
    jobs[2] = one(3)
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) is None




def test_an_idle_sharer_is_not_ended_for_a_job_that_can_start_beside_it():
    jobs = [sharer(1, True), sharer(2)]
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) is None


def test_nor_for_one_that_can_start_beside_it_once_another_has_the_service_ready():
    jobs = [sharer(1, True), sharer(2, True, preparing=True), sharer(3)]
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) is None


def test_an_idle_sharer_ends_for_a_job_that_needs_its_place_or_the_whole_card():
    jobs = [sharer(1, True, most=1), sharer(2, most=1)]
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) == 2
    jobs = [sharer(1, True), one(2)]
    assert cardidle.waits_behind(state_of(*jobs), CONF, jobs[0], NOW) == 2


# gardener's reading of d09ad33: a short job for the loaded service (Request 60) passes nobody while jobs run

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_sharer_passes_a_job_that_cannot_share_though_its_service_is_loaded():
    assert turn(sharer(1, True), one(2, limit=60), sharer(3, limit=60), loaded={"flash": {"since": NOW - 600}}) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_sharer_that_could_join_is_not_held_for_a_job_that_needs_the_card_alone():
    loaded = {"comfyui": {"since": NOW - 600}, "qwen": {"since": NOW - 600}}
    assert turn(sharer(1, True, service="comfyui", keeps=["qwen"]), sharer(2, service="comfyui", limit=60), one(3, limit=60, uses=["qwen"]), loaded=loaded) == 2
