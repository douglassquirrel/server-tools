"""Tier 1: a short job for the service that is loaded goes before a short job that would stop it, for three jobs or five minutes at most (model-bench-tools' Request 60;
PLAN.md, "card: a short job for the loaded model before one that throws it out"). From the state alone."""
import pytest

from servertools import card, cardstate

CONF = {"OWNER": "ana", "SHORT": 1800, "GRACE": 60}
NOW = 1_000_000.0


def job(number, uses=(), who="film", limit=60, keeps=(), **more):
    return {"id": number, "who": who, "command": ["make", str(number)], "limit": limit, "stoppable": False, "added": NOW - 100 + number,
            "state": "waiting", "pid": 1, "started": None, "requeued": False, "uses": list(uses), "keeps": list(keeps), **more}


def state_of(*jobs, loaded=("qwen",)):
    return {"next": len(jobs) + 1, "jobs": list(jobs), "reservation": None, "ended": [], "loaded": {name: {"since": NOW - 600} for name in loaded}}


def test_a_short_job_on_the_loaded_service_goes_before_one_that_would_stop_it():
    assert card.whose_turn(state_of(job(2, ["comfyui"]), job(3, ["qwen"])), CONF, NOW) == 3


def test_with_nothing_loaded_it_is_first_come_first_served():
    assert card.whose_turn(state_of(job(2, ["comfyui"]), job(3, ["qwen"]), loaded=()), CONF, NOW) == 2


def test_the_order_among_the_jobs_of_one_service_stays():
    assert card.whose_turn(state_of(job(2, ["comfyui"]), job(3, ["qwen"]), job(4, ["qwen"])), CONF, NOW) == 3


def passed_over(times, ago):
    return state_of(job(2, ["comfyui"], passed={"times": times, "since": NOW - ago, "by": list(range(10, 10 + times))}), job(3, ["qwen"]))


@pytest.mark.parametrize("times, ago", [(2, 60), (1, 299)])
def test_a_job_passed_over_fewer_than_three_times_and_for_less_than_five_minutes_is_passed_over_again(times, ago):
    assert card.whose_turn(passed_over(times, ago), CONF, NOW) == 3


@pytest.mark.parametrize("times, ago", [(3, 60), (1, 300)])
def test_a_job_passed_over_three_times_or_for_five_minutes_is_taken(times, ago):
    assert card.whose_turn(passed_over(times, ago), CONF, NOW) == 2


@pytest.mark.parametrize("first, then", [
    (job(2, ["comfyui"], who="ana"), job(3, ["qwen"])),                        # the owner's job is never passed over
    (job(2, ["comfyui"], requeued=True), job(3, ["qwen"])),                   # nor one that was put back
    (job(2, ["comfyui"], limit=3600), job(3, ["qwen"], limit=3600)),          # nor a long one, by a long one
    (job(2, ["comfyui"], keeps=["qwen"]), job(3, ["qwen"])),                  # nor one that would stop nothing
    (job(2, ["comfyui"]), job(3, ["qwen", "whisper"])),                       # nor for one that needs a load as well
    (job(2, ["comfyui"]), job(3, ["qwen"], give_way=600)),                    # nor for one that gives way
    (job(2, ["comfyui"]), job(3, [])),                                        # nor for one that uses no service
])
def test_what_is_never_passed_over_and_what_never_passes(first, then):
    assert card.whose_turn(state_of(first, then), CONF, NOW) == 2


def test_a_job_with_no_service_named_would_stop_the_loaded_one_and_is_passed_over():
    assert card.whose_turn(state_of(job(2), job(3, ["qwen"])), CONF, NOW) == 3


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_time_a_job_is_passed_over_it_is_kept_on_it():
    from servertools import cardloaded  # not there before the code
    state = state_of(job(2, ["comfyui"]), job(3, ["qwen"]), job(4, ["qwen"]))
    cardloaded.note_start(state, CONF, state["jobs"][1], NOW)
    assert state["jobs"][0]["passed"] == {"times": 1, "since": NOW, "by": [3], "for": ["qwen"]}
    del state["jobs"][1]
    cardloaded.note_start(state, CONF, state["jobs"][1], NOW + 10)
    assert state["jobs"][0]["passed"] == {"times": 2, "since": NOW, "by": [3, 4], "for": ["qwen"]}


def test_the_job_whose_turn_it_was_is_not_said_to_be_passed_over_when_it_starts():
    from servertools import cardloaded
    state = state_of(job(2, ["comfyui"]), job(3, ["comfyui"]))
    cardloaded.note_start(state, CONF, state["jobs"][0], NOW)
    assert "passed" not in state["jobs"][0] and "passed" not in state["jobs"][1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_why_it_waits_says_that_it_is_passed_over_and_until_when():
    first = state_of(job(2, ["comfyui"]), job(3, ["qwen"]))
    assert cardstate.why_waiting(first, CONF, first["jobs"][0], NOW) == (
        "job 3 goes first, as it uses qwen, which is loaded, and this job would stop it: no other job starts before it more than 3 times, nor 5 minutes after the first")
    passed = state_of(job(2, ["comfyui"], passed={"times": 1, "since": NOW - 60, "by": [9]}), job(3, ["qwen"]))
    assert cardstate.why_waiting(passed, CONF, passed["jobs"][0], NOW) == (
        "job 3 goes first, as it uses qwen, which is loaded, and this job would stop it: passed over 1 time since 13:45Z, no other job starts before it after 2 more, nor after 13:50Z")


# gardener's reading of d09ad33

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_job_passes_where_it_would_stop_what_the_first_one_uses():
    assert card.whose_turn(state_of(job(2, ["whisper"]), job(3, ["qwen"]), loaded=("whisper", "qwen")), CONF, NOW) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_that_was_passed_over_says_so_whenever_it_is_looked_at():
    passed = {"times": 3, "since": NOW - 60, "by": [3, 4, 5], "for": ["qwen"]}
    state = state_of(job(2, ["comfyui"], passed=passed), job(6, ["qwen"]))
    assert cardstate.passed_over(state, CONF, state["jobs"][0], NOW) == "passed over 3 times since 13:45Z (jobs 3, 4 and 5), for the loaded qwen"
