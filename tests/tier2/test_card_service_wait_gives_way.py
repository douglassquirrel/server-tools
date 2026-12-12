"""Tier 2: a long job that can be stopped gives way to a short one while card waits for its service to answer, as it
does once its command runs (Miao tasks 58a, in cardload.py, and 58b, in cardjobs.py; Settled 97; PLAN.md "card gives way during a service's start").

On 12 December 2026 a film picture waited behind a check still loading q27-fp8 (WAIT 30m): card looked for a short
job to give way to only once the check's command ran. START is 08:00Z; LONG_WINDOW=00:00-07:30 is shut. Services as in
test_card_run_starts_used.py: HEALTH answers once a mark file is there; STOP takes it away and logs the name."""
import json
import os

import pytest
from conftest import card_main, end, other_job, read_state, write_state
from test_card_run_starts_used import logged, service, up_at, write_service

from servertools import cardbase, cardload
from servertools.cardstate import Folder

GAVE_WAY = ("card: job 3 is stopped for job 7, a short job, outside the long-jobs window; it will start again when no "
            "short job waits.\n")


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def slow(folder, marks):
    """card.conf with the window shut by day, and a service alpha that may take 30m to answer."""
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\nSHORT=10m\nLONG_WINDOW=00:00-07:30\nSERVICES=services\n",
                                      encoding="utf-8")
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    write_service(path, "alpha", service(marks, "alpha") + "WAIT=30m\n")
    write_state(folder, next_number=3)
    return folder


def short_job_at(clock, folder, seconds, process):
    """At `seconds`, film queues a short picture, job 7 (5m, cannot be stopped), its card run stood in for by process."""
    def add():
        state = read_state(folder)
        state["jobs"].append(dict(other_job(7, process, limit=300, state="waiting"), size=300))
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(seconds, add)


def picture_done_and_alpha_up_at(clock, marks, seconds, process):
    """At `seconds`, job 7's card run has gone (card clears it) and alpha answers: job 3 may start."""
    up_at(clock, marks, seconds, "alpha")
    clock.at(seconds, lambda: end(process))


def read_job(clock, folder, *who):
    return card_main(clock, "--dir", str(folder), "run", "--who", *who, "--name", "read", "--limit", "1h", "--uses",
                     "alpha", "--", "true")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 58)")
def test_a_long_job_gives_way_while_its_service_starts_and_runs_after(clock, slow, marks, stand_in_process, capsys):
    short_job_at(clock, slow, 5, stand_in_process)
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "bob", "--stoppable") == 0
    assert GAVE_WAY in capsys.readouterr().err
    assert logged(marks, "stopped") == ["alpha"]   # the service being started was stopped for the picture
    [entry] = [ended for ended in read_state(slow)["ended"] if ended["id"] == 3]
    assert entry["exit"] == 0


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 58)")
def test_giving_way_in_the_wait_puts_the_job_back_and_takes_the_service_off_the_record(
        clock, slow, marks, stand_in_process):
    short_job_at(clock, slow, 5, stand_in_process)
    seen = {}
    clock.at(30, lambda: seen.update(read_state(slow)))
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "bob", "--stoppable") == 0
    [job] = [job for job in seen["jobs"] if job["id"] == 3]
    assert (job["state"], job["started"], job["requeued"]) == ("waiting", None, False)
    assert "alpha" not in seen.get("loaded", {})


def test_the_owners_job_does_not_give_way_while_its_service_starts(clock, slow, marks, stand_in_process, capsys):
    short_job_at(clock, slow, 5, stand_in_process)
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "ana", "--stoppable") == 0
    assert "is stopped for job 7" not in capsys.readouterr().err
    assert logged(marks, "stopped") == []


def test_a_job_that_cannot_be_stopped_does_not_give_way_while_its_service_starts(
        clock, slow, marks, stand_in_process, capsys):
    (slow / "card.conf").write_text("OWNER=ana\nGRACE=5s\nSHORT=10m\nLONG_WINDOW=07:00-23:00\nSERVICES=services\n",
                                    encoding="utf-8")   # the window open, so that the long job is not held
    short_job_at(clock, slow, 5, stand_in_process)
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "bob") == 0
    assert "is stopped for job 7" not in capsys.readouterr().err
    assert logged(marks, "stopped") == []


def test_inside_the_window_a_long_job_does_not_give_way_while_its_service_starts(
        clock, slow, marks, stand_in_process, capsys):
    (slow / "card.conf").write_text("OWNER=ana\nGRACE=5s\nSHORT=10m\nLONG_WINDOW=07:00-23:00\nSERVICES=services\n",
                                    encoding="utf-8")
    short_job_at(clock, slow, 5, stand_in_process)
    picture_done_and_alpha_up_at(clock, marks, 60, stand_in_process)
    assert read_job(clock, slow, "bob", "--stoppable") == 0
    assert "is stopped for job 7" not in capsys.readouterr().err
    assert logged(marks, "stopped") == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 58a)")
def test_start_used_stops_the_service_and_raises_gave_way_when_a_short_job_waits(clock, slow, marks, stand_in_process):
    reading = dict(other_job(3, stand_in_process, who="bob", limit=3600, state="running", stoppable=True),
                   uses=["alpha"], size=5400)
    picture = dict(other_job(7, stand_in_process, limit=300, state="waiting"), size=300)
    write_state(slow, [reading, picture], next_number=8)
    with pytest.raises(getattr(cardload, "GaveWay", type("NotThere", (Exception,), {}))) as caught:
        cardload.start_used(Folder(slow), reading, clock)
    assert caught.value.to == 7
    assert isinstance(caught.value, cardbase.CardError) is False   # so that empty_card does not end the job
    assert logged(marks, "stopped") == ["alpha"]
    assert "alpha" not in read_state(slow).get("loaded", {})
