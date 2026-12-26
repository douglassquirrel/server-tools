"""Tier 2: a short job for the loaded service goes first (model-bench-tools' Request 60): the start of a job keeps on the job it passed over that it was passed over, and
`card status` and its `--json` say that it is passed over and why. The rule itself: tests/tier1/test_card_loaded_first.py."""
import json
import os

import pytest
from conftest import START, card_main, read_state, write_state

from servertools import cardjobs, cardstate

WHY = "job 3 goes first, as it uses qwen, which is loaded, and this job would stop it: no other job starts before it more than 3 times, nor 5 minutes after the first"


def job(number, uses, **more):
    return {"id": number, "who": "film", "command": ["make", str(number)], "limit": 60, "stoppable": False, "added": START - 60 + number, "state": "waiting",
            "pid": os.getpid(), "started": None, "requeued": False, "uses": list(uses), "keeps": [], **more}


def still_waits():
    raise TimeoutError("job 3 still waits after a minute")


def with_loaded(folder, *jobs):
    write_state(folder, jobs, next_number=10)
    state = read_state(folder)
    state["loaded"] = {"qwen": {"since": START - 600}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def test_the_job_that_goes_first_starts_and_the_one_it_passed_over_keeps_it(clock, folder):
    with_loaded(folder, job(2, ["comfyui"]), job(3, ["qwen"]))
    clock.at(60, still_waits)
    assert cardjobs.wait_turn(cardstate.Folder(folder), 3, clock)["state"] == "running"
    assert read_state(folder)["jobs"][0]["passed"] == {"times": 1, "since": START, "by": [3]}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_that_a_job_is_passed_over_and_why(clock, folder, capsys):
    with_loaded(folder, job(2, ["comfyui"]), job(3, ["qwen"]))
    assert card_main(clock, "--dir", str(folder), "status") == 0
    [line] = [line for line in capsys.readouterr().out.splitlines() if line.startswith("  job 2")]
    assert f", {WHY};" in line


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_json_says_it_for_each_waiting_job(clock, folder, capsys):
    passed = {"times": 1, "since": START - 60, "by": [9]}
    with_loaded(folder, job(2, ["comfyui"], passed=passed), job(3, ["qwen"]))
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    waiting = json.loads(capsys.readouterr().out)["waiting"]
    assert [(one["id"], one.get("passed"), one["passed_over"]) for one in waiting] == [
        (2, passed, "job 3 goes first, as it uses qwen, which is loaded, and this job would stop it: passed over 1 time since 07:59Z, no other job starts before it after 2 more, nor after 08:04Z"),
        (3, None, None)]


def no_start():
    raise TimeoutError("job 2 still waits after nearly seven minutes")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_passed_over_for_one_that_never_starts_goes_after_five_minutes(clock, folder):
    """gardener's reading of d09ad33, its 1: the job that would go first never starts (its card run stopped by Ctrl-Z, or an older release that does not know the rule)."""
    with_loaded(folder, job(2, ["comfyui"]), job(3, ["qwen"]))
    clock.at(400, no_start)
    assert cardjobs.wait_turn(cardstate.Folder(folder), 2, clock)["started"] >= START + 300
    assert read_state(folder)["jobs"][0]["passed"]["since"] == START
