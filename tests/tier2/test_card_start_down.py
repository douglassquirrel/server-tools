"""Tier 2: a service's HEALTH may say the service is down, by exiting 3: not running, and not coming up. While card
waits for a service it started to answer, a HEALTH that says so ends the wait at once: card runs STOP and refuses the
job, rather than asking again until the service's WAIT runs out (Miao task 49; Settled 79; PLAN.md, "card services:
after job 766": job 766's model died at once, and card asked for an hour). Any other exit but 0 still means "not yet".

The service is invented: START and STOP write its name in logs; HEALTH exits with a code the test writes in a file.
The clock is fake: card's waits of 2 seconds take no real time."""
import os
import shlex

import pytest
from conftest import START, write_state

from servertools import card, cardload


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


def install(folder, marks, code):
    """alpha, its HEALTH exiting with the code in marks/health (written now), its WAIT one minute."""
    q = shlex.quote
    (marks / "health").write_text(f"{code}\n", encoding="utf-8")
    started, stopped, health = (q(str(marks / "started.log")), q(str(marks / "stopped.log")),
                                q(str(marks / "health")))
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    text = (f"START=sh -c {q(f'echo alpha >> {started}')}\nSTOP=sh -c {q(f'echo alpha >> {stopped}')}\n"
            f"HEALTH=sh -c {q(f'exit $(cat {health})')}\nMAINTAINER=model-manager-tools\nWAIT=1m\n")
    (path / "alpha.conf").write_text(text, encoding="utf-8")
    os.chmod(path / "alpha.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def job():
    return {"id": 5, "who": "model-manager-tools", "uses": ["alpha"], "keeps": []}


def refused(clock, folder):
    with pytest.raises(card.CardError) as caught:
        cardload.start_used(card.Folder(str(folder)), job(), clock)
    return caught.value.code, caught.value.message


def logged(marks, what):
    log = marks / f"{what}.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 49)")
def test_a_health_that_says_down_after_start_ends_the_wait_at_once(clock, folder, marks):
    install(folder, marks, 3)
    assert refused(clock, folder) == (130, "card: job 5: alpha's HEALTH says it is down: the job is not run.")
    assert clock.now() == START
    assert logged(marks, "started") == ["alpha"]
    assert logged(marks, "stopped") == ["alpha"]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 49)")
def test_a_health_that_says_down_part_way_through_the_wait_ends_it_then(clock, folder, marks):
    install(folder, marks, 1)
    clock.at(20, lambda: (marks / "health").write_text("3\n", encoding="utf-8"))
    assert refused(clock, folder) == (130, "card: job 5: alpha's HEALTH says it is down: the job is not run.")
    assert START + 20 <= clock.now() <= START + 22
    assert logged(marks, "stopped") == ["alpha"]


@pytest.mark.parametrize("code", [1, 2, 4, 127])
def test_any_other_exit_still_means_not_yet(clock, folder, marks, code):
    install(folder, marks, code)
    assert refused(clock, folder) == (130, "card: job 5: alpha did not answer within 1m: the job is not run.")
    assert clock.now() == START + 60


def test_a_health_that_says_down_before_start_is_started_as_any_service_not_answering(clock, folder, marks):
    install(folder, marks, 3)
    with pytest.raises(card.CardError):
        cardload.start_used(card.Folder(str(folder)), job(), clock)
    assert logged(marks, "started") == ["alpha"]
