"""Tier 2: a service that does not answer may still hold the card (gardener's reading of 7be9521, 27 December 2026, C M4; PLAN.md, Settled 330). It was called "gone" and taken off the record with no STOP run, and the next job started on a full card. Only HEALTH's exit 3 means down (test_card_gone.py, test_card_silent_record.py);
with any other the service stays on the record, marked, counts as not loaded, and the next job that does not use it runs its STOP. The services are invented, as in test_card_gone.py; here HEALTH ends with 1 while nothing answers."""
# ruff: noqa: F811  (fixtures imported from other test files are used as arguments)
import json

import pytest
from conftest import START, card_main, other_job, read_state, write_state
from test_card_gone import marks, run, services, write_service  # noqa: F401  (fixtures)
from test_card_silent_record import record
from test_card_silent_record import run as run_other

from servertools import card, cardload, cardloaded, cardstate, cardwindow

SAYS = "alpha does not answer (HEALTH ended with 1, twice): it may still hold the card, so it stays on card's record, and the next job that does not use it runs its STOP."


@pytest.fixture
def hung(services, marks):
    """alpha: HEALTH ends with 1 unless the mark is there; its STOP fails while `stuck` is there."""
    up, stuck, log = marks / "alpha.up", marks / "stuck", marks / "stopped.log"
    write_service(services, "alpha", f"START=sh -c 'touch \"{up}\"'\nSTOP=sh -c 'echo alpha >> \"{log}\"; test ! -e \"{stuck}\"'\nHEALTH=sh -c 'test -e \"{up}\" || exit 1'\nMAINTAINER=film-director-tools\n")
    return stuck


def stopped(marks):
    log = marks / "stopped.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def test_a_job_that_does_not_use_it_runs_its_stop_before_it_starts(clock, folder, hung, marks, capsys):
    record(folder, alpha=True)
    assert run_other(clock, folder, "true") == 0
    err = capsys.readouterr().err
    assert f"card: job 1: {SAYS}\n" in err and "is gone" not in err
    assert err.index(SAYS) < err.index("stopping alpha (not used by this job)") < err.index("starts:")
    assert stopped(marks) == ["alpha"] and read_state(folder)["loaded"] == {}


def test_while_its_stop_fails_no_such_job_runs(clock, folder, hung, marks, capsys):
    hung.touch()
    record(folder, alpha=True)
    assert run_other(clock, folder, "true") == 130 and run_other(clock, folder, "true") == 130
    assert capsys.readouterr().err.count(SAYS) == 1                    # it is marked already the second time
    assert stopped(marks) == ["alpha", "alpha"] and "alpha" in read_state(folder)["loaded"]
    hung.unlink()
    assert run_other(clock, folder, "true") == 0


def test_one_that_went_silent_during_its_job_is_said_to_be_so_by_status(clock, folder, hung, marks, capsys):
    assert run(clock, folder, "rm", "-f", str(marks / "alpha.up")) == 0
    assert f"card: job 1: {SAYS}\n" in capsys.readouterr().err
    assert read_state(folder)["loaded"]["alpha"]["silent"] is True and stopped(marks) == []
    card_main(clock, "--dir", str(folder), "status")
    assert "(job 1), which does not answer." in capsys.readouterr().out
    card_main(clock, "--dir", str(folder), "status", "--json")
    assert json.loads(capsys.readouterr().out)["loaded"]["alpha"]["silent"] is True


def test_one_that_answers_again_is_marked_no_more(clock, folder, hung, marks):
    run(clock, folder, "rm", "-f", str(marks / "alpha.up"))
    (marks / "alpha.up").touch()
    assert run(clock, folder, "true") == 0
    assert read_state(folder)["loaded"]["alpha"].get("silent") is None


def test_it_counts_as_not_loaded_for_the_order_and_for_sizes(folder):
    def job(number, uses):
        return {"id": number, "who": f"p{number}", "limit": 60, "added": START, "state": "waiting", "requeued": False, "stoppable": True, "uses": uses, "keeps": []}
    first, other, conf = job(1, ["films"]), job(2, ["talk"]), cardstate.Folder(folder).conf
    state = {"next": 3, "jobs": [first, other], "reservation": None, "ended": [], "loaded": {"talk": {"since": START, "job": None}}}
    assert cardloaded.goes_first([first, other], state, conf, START) is other
    state["loaded"]["talk"]["silent"] = True
    assert cardloaded.goes_first([first, other], state, conf, START) is None
    assert cardwindow.job_size(60, ["talk"], {"talk": 600}, cardloaded.answering(state)) == 660


def test_a_stop_that_fails_after_a_failed_start_is_said(clock, folder, hung, services, marks, capsys):
    hung.touch()
    (services / "alpha.conf").write_text((services / "alpha.conf").read_text(encoding="utf-8").replace("START=sh -c 'touch", "START=sh -c 'exit 5; touch"), encoding="utf-8")
    assert run(clock, folder, "true") == 130
    assert "card: alpha's STOP failed (exit 1): it may still hold the card, so it stays on card's record.\n" in capsys.readouterr().err


# card free

def memory(folder, used):
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=/bin/echo {used} MiB, 24000 MiB\nHOLDERS=/bin/echo 812, python3\n")


@pytest.mark.parametrize("more", [[], ["--dry-run"], ["--reserve", "1h", "--who", "lab"]])
def test_a_card_with_nothing_on_record_is_not_free_while_its_memory_is_held(clock, folder, services, capsys, more):
    memory(folder, 9000)
    assert card_main(clock, "--dir", str(folder), "free", *more) == 130
    out, err = capsys.readouterr()
    assert out == "" and err == "card: nothing is loaded that card knows of, and the card is not free: 9000 MiB are in use (more than 500 MiB).\nHeld by:\n812, python3\n"
    assert read_state(folder).get("reservation") is None if (folder / "state.json").exists() else True


@pytest.mark.parametrize("used", [0, 500])
def test_and_is_where_it_is_not(clock, folder, services, capsys, used):
    memory(folder, used)
    assert card_main(clock, "--dir", str(folder), "free") == 0
    assert capsys.readouterr().out == "card: nothing is loaded: the card is free.\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("more", [[], ["--dry-run"]])
def test_whether_a_card_is_free_is_not_known_where_its_memory_cannot_be_read(clock, folder, services, capsys, more):
    """nvidia-smi fails where the driver is gone (gardener, 27 December 2026)."""
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("MEMORY=false\n")
    assert card_main(clock, "--dir", str(folder), "free", *more) == 130
    out, err = capsys.readouterr()
    assert out == "" and err == "card: nothing is loaded that card knows of, and whether the card is free is not known: MEMORY cannot be read.\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_is_it_after_the_stops(clock, folder, hung, marks, capsys):
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("MEMORY=false\n")
    record(folder, alpha=True)
    assert card_main(clock, "--dir", str(folder), "free", "--reserve", "1h", "--who", "lab") == 130
    out, err = capsys.readouterr()
    assert "the card is free" not in out and err == "card: alpha was stopped, but whether the card is free is not known: MEMORY cannot be read.\n"
    assert stopped(marks) == ["alpha"] and read_state(folder).get("reservation") is None


# A job that uses the silent service itself (gardener, 27 December 2026): it was started beside what still held the card, and refused for want of room, one job after another

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_that_uses_it_runs_its_stop_and_then_starts_it(clock, folder, hung, marks, capsys):
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 0
    err = capsys.readouterr().err
    assert err.index("stopping alpha (it is on card's record and does not answer).") < err.index("starting alpha.")
    assert stopped(marks) == ["alpha"] and "silent" not in read_state(folder)["loaded"]["alpha"]


def test_one_that_is_not_on_the_record_is_started_with_no_stop(clock, folder, hung, marks):
    assert run(clock, folder, "true") == 0 and stopped(marks) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_fails_then_refuses_the_job_and_says_the_way_on(clock, folder, hung, marks, capsys):
    hung.touch()
    record(folder, alpha=True)
    assert run(clock, folder, "true") == 130
    assert capsys.readouterr().err.endswith("alpha's STOP failed (exit 1): the card may not be empty, so the job is not run. " + cardload.WAY_ON + "\n")
    assert not (marks / "alpha.up").exists() and "alpha" in read_state(folder)["loaded"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_that_answers_the_second_time_is_not_stopped(clock, folder, services, marks):
    write_service(services, "alpha", f"START=false\nSTOP=sh -c 'echo alpha >> \"{marks}/stopped.log\"'\nHEALTH=sh -c 'n=$(cat \"{marks}/asked\" 2>/dev/null || echo 0); echo $((n + 1)) > \"{marks}/asked\"; test $n -ne 1'\nMAINTAINER=film-director-tools\n")
    record(folder, alpha=True)
    (marks / "asked").write_text("1\n", encoding="ascii")
    started = cardload.start_used(card.Folder(str(folder)), {"id": 1, "uses": ["alpha"]}, clock)
    assert started == [] and stopped(marks) == []


def test_while_another_job_runs_it_is_not_stopped(clock, folder, hung, marks, stand_in_process):
    """The other job may share it, and it be too busy to answer."""
    write_state(folder, [other_job(3, stand_in_process)])
    state = read_state(folder)
    state["loaded"] = {"alpha": {"since": START, "job": 3}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    cardload.start_used(card.Folder(str(folder)), {"id": 4, "uses": ["alpha"]}, clock)
    assert stopped(marks) == []
