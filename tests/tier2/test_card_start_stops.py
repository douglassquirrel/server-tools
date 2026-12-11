"""Tier 2: while card waits for a service it started to answer, it heeds a stop: `card stop` on the job, or SIGTERM or
SIGINT to its `card run`. It runs the service's STOP and refuses the job, at once, not when the service's WAIT runs out
(Miao task 47; Settled 79; PLAN.md, "card services: after job 766": job 766 held the card 35 minutes because the
wait heeded neither).

The service is invented: START writes its name in a log; HEALTH never answers; STOP writes its name in another log.
The clock is fake: card's waits of 2 seconds take no real time, and the stop comes at a fake time with clock.at."""
import json
import os
import shlex
import signal

import pytest
from conftest import START, write_state

from servertools import card, cardbase, cardload


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def services(folder, marks):
    """alpha, which never answers, its WAIT two minutes, in a SERVICES folder named in card.conf; job 5 running in the
    state, its card run this test's own process."""
    q = shlex.quote
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    started, stopped = q(str(marks / "started.log")), q(str(marks / "stopped.log"))
    text = (f"START=sh -c {q(f'echo alpha >> {started}')}\nSTOP=sh -c {q(f'echo alpha >> {stopped}')}\n"
            f"HEALTH=false\nMAINTAINER=model-manager-tools\nWAIT=2m\n")
    (path / "alpha.conf").write_text(text, encoding="utf-8")
    os.chmod(path / "alpha.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder, jobs=[{"id": 5, "who": "model-manager-tools", "command": ["check"], "limit": 900,
                               "stoppable": False, "added": START - 60, "state": "running", "pid": os.getpid(),
                               "started": None, "requeued": False, "uses": ["alpha"], "keeps": []}],
                next_number=6)
    return path


@pytest.fixture
def no_signal(monkeypatch):
    monkeypatch.setitem(cardbase.STOPPED, "signal", None)


def job():
    return {"id": 5, "who": "model-manager-tools", "uses": ["alpha"], "keeps": []}


def refused(clock, folder):
    with pytest.raises(card.CardError) as caught:
        cardload.start_used(card.Folder(str(folder)), job(), clock)
    return caught.value.code, caught.value.message


def logged(marks, what):
    log = marks / f"{what}.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def mark_stop(folder):
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["jobs"][0]["stop"] = True
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 47)")
def test_card_stop_during_the_wait_stops_the_service_and_refuses_the_job_at_once(clock, folder, services, marks,
                                                                                no_signal):
    clock.at(10, lambda: mark_stop(folder))
    assert refused(clock, folder) == (
        130, "card: job 5: stopped by card stop while waiting for alpha to answer: the job is not run.")
    assert clock.now() - START <= 12
    assert logged(marks, "started") == ["alpha"]
    assert logged(marks, "stopped") == ["alpha"]
    assert json.loads((folder / "state.json").read_text(encoding="utf-8")).get("loaded", {}) == {}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 47)")
@pytest.mark.parametrize("number, name", [(signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "SIGINT")])
def test_a_signal_during_the_wait_stops_the_service_and_refuses_the_job_at_once(clock, folder, services, marks,
                                                                               no_signal, number, name):
    clock.at(10, lambda: cardbase.STOPPED.update(signal=int(number)))
    assert refused(clock, folder) == (
        130, f"card: job 5: stopped by {name} while waiting for alpha to answer: the job is not run.")
    assert clock.now() - START <= 12
    assert logged(marks, "stopped") == ["alpha"]


def test_with_no_stop_the_wait_still_runs_to_the_services_wait(clock, folder, services, marks, no_signal):
    assert refused(clock, folder) == (130, "card: job 5: alpha did not answer within 2m: the job is not run.")
    assert clock.now() == START + 120
    assert logged(marks, "stopped") == ["alpha"]
