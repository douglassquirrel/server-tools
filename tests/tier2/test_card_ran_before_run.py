"""Tier 2: card run and a job that had run, was put back in the queue and is taken off while it waits to run again
(PLAN.md, "More small mends for card and the help", item 4). Seen on a server on 23 December 2026: a job stopped for a
reservation after running, then taken off as card itself was stopped, was said to be taken off "before it started".
`put_back` now marks such a job `ran`, and card run's own words follow the mark. What the record of its end keeps, and
the ending line: tests/tier1/test_card_ran_before.py."""
import os
import signal
import time
from pathlib import Path

import pytest
from conftest import card_main, other_job, read_state, write_state

from servertools import card, cardjobs
from servertools.cardstate import ending_line

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
STUBS = Path(__file__).resolve().parent.parent / "stubs"


def reserve_once_begun(clock, folder, mark):
    """An action for the clock: once the job has written its mark, reserve the card for a minute."""
    def action():
        deadline = time.monotonic() + 20
        while not mark.exists():
            assert time.monotonic() < deadline, "the job did not begin within the time"
            time.sleep(0.01)
        assert card_main(clock, "--dir", str(folder), "reserve", "1m") == 0
    return action


def run_stoppable(clock, folder):
    return card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h",
                     "--stoppable", "--", str(STUBS / "long-first-time"))


@pytest.fixture
def mark(tmp_path, monkeypatch):
    path = tmp_path / "mark"
    monkeypatch.setenv("CARD_TEST_MARK", str(path))
    return path


def waiting_job(number, **extra):
    return {"id": number, "who": "film", "command": ["make", "video"], "limit": 3600, "stoppable": True, "added": 0,
            "state": "running", "pid": os.getpid(), "started": 100, "requeued": False, **extra}


# put_back and gave_way: the mark

@WAITING
def test_a_job_put_back_is_marked_as_having_run(folder, clock):
    write_state(folder, [waiting_job(1)], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock)
    job = read_state(folder)["jobs"][0]
    assert (job["state"], job["started"], job["requeued"], job["ran"]) == ("waiting", None, True, True)


@WAITING
def test_a_job_put_back_before_its_command_ran_is_not_marked(folder, clock):
    write_state(folder, [waiting_job(1)], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock, requeued=False, ran=False)
    job = read_state(folder)["jobs"][0]
    assert (job["state"], job["started"], job["requeued"]) == ("waiting", None, False)
    assert not job.get("ran")


@WAITING
def test_the_mark_stays_when_it_is_put_back_again_before_its_command_ran(folder, clock):
    write_state(folder, [waiting_job(1, ran=True)], next_number=2)
    cardjobs.put_back(card.Folder(folder), 1, clock, requeued=False, ran=False)
    assert read_state(folder)["jobs"][0]["ran"] is True


@WAITING
@pytest.mark.parametrize("ran", [True, False])
def test_giving_way_passes_on_whether_its_command_had_run(folder, clock, capsys, ran):
    write_state(folder, [waiting_job(1)], next_number=3)
    cardjobs.gave_way(card.Folder(folder), 1, 2, clock, ran)
    assert bool(read_state(folder)["jobs"][0].get("ran")) is ran
    assert capsys.readouterr().err == ("card: job 1 is stopped for job 2, a short job, outside the long-jobs window; "
                                       "it will start again when no short job waits.\n")


# card run's own words

@WAITING
def test_card_stopped_while_the_job_waits_to_run_again_says_so(clock, folder, mark, capsys):
    clock.at(3, reserve_once_begun(clock, folder, mark))
    clock.at(20, lambda: os.kill(os.getpid(), signal.SIGTERM))
    assert run_stoppable(clock, folder) == 124
    err = [line for line in capsys.readouterr().err.splitlines() if line.startswith("card: job")]
    assert err[-3:] == [
        "card: job 1 is stopped for ana's reservation until 08:01Z; it will start again after it.",
        "card: job 1 waits: the card is reserved for ana until 08:01Z.",
        "card: job 1 was taken off the queue while it waited to run again, as card itself was stopped (SIGTERM).",
    ]
    state = read_state(folder)
    assert state["jobs"] == []
    assert [(e["id"], e["how"], e["started"], e.get("ran")) for e in state["ended"]] == [(1, "card stopped", None, True)]
    assert "while it waited to run again, as card itself was stopped" in ending_line(state["ended"][0])


@WAITING
def test_card_stop_while_the_job_waits_to_run_again_says_so(clock, folder, mark, capsys):
    clock.at(3, reserve_once_begun(clock, folder, mark))
    clock.at(20, lambda: card_main(clock, "--dir", str(folder), "stop", "1"))
    assert run_stoppable(clock, folder) == 128
    out, err = capsys.readouterr()
    assert "card: job 1 was taken off the queue by card stop while it waited to run again.\n" in err
    assert "before it started" not in err
    assert "taken off at 08:00Z by card stop, while it waited to run again" in out
    state = read_state(folder)
    assert [(e["id"], e["how"], e["started"], e.get("ran")) for e in state["ended"]] == [(1, "stopped by card stop", None, True)]


def test_a_job_that_never_ran_is_still_taken_off_before_it_started(folder, clock, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, who="voices")], next_number=2)
    clock.at(3, lambda: os.kill(os.getpid(), signal.SIGTERM))
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                     "true") == 124
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: job 2 was taken off the queue before it started, as card itself was stopped (SIGTERM).")
    assert "ran" not in read_state(folder)["ended"][-1]


def test_a_job_put_back_that_runs_again_ends_as_any_other(clock, folder, mark, capsys):
    def reserve_then_wait_longer():
        reserve_once_begun(clock, folder, mark)()
        clock.real_wait = 5

    clock.at(3, reserve_then_wait_longer)
    assert run_stoppable(clock, folder) == 0
    assert capsys.readouterr().err.splitlines()[-1] == "card: job 1 ended with exit 0 after 0s."
    ended = read_state(folder)["ended"]
    assert [(e["id"], e["how"]) for e in ended] == [(1, "ended")] and "ran" not in ended[0]
