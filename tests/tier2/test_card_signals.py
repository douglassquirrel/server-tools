"""Tier 2: card itself stopped (Ctrl-C, SIGTERM) stops its job and takes it off; a hang-up does not (Settled 37:
test_card_outlives.py)."""
import os
import signal

import pytest
from conftest import card_main, other_job, read_state, write_state


@pytest.mark.parametrize("number, name", [(signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "SIGINT")])
def test_card_stopped_while_its_job_runs_stops_the_job_and_exits_124(clock, folder, capsys,
                                                                     number, name):
    clock.at(3, lambda: os.kill(os.getpid(), number))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--",
                     "sleep", "300")
    assert code == 124
    assert capsys.readouterr().err.splitlines()[-1] == (
        f"card: job 1 was stopped and taken off the queue, as card itself was stopped ({name})."
    )
    assert [(e["how"], e["exit"]) for e in read_state(folder)["ended"]] == [("card stopped", 143)]
    assert read_state(folder)["jobs"] == []


def test_card_stopped_while_its_job_waits_takes_it_off(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    clock.at(3, lambda: os.kill(os.getpid(), signal.SIGTERM))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--",
                     "sleep", "300")
    assert code == 124
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: job 2 was taken off the queue before it started, as card itself was stopped "
        "(SIGTERM)."
    )
    state = read_state(folder)
    assert [job["id"] for job in state["jobs"]] == [1]
    assert [(e["id"], e["how"]) for e in state["ended"]] == [(2, "card stopped")]


def test_card_puts_back_the_signal_handlers_it_found(clock, folder):
    before = signal.getsignal(signal.SIGTERM)
    card_main(clock, "--dir", str(folder), "status")
    assert signal.getsignal(signal.SIGTERM) is before
