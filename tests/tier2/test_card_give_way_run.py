"""Tier 2: `card run --give-way DURATION` (PLAN.md, "card run --give-way"; Settled 256): the flag, what is said, and that the job waits its time, with another card process's jobs in the state."""
import json

import pytest
from conftest import START, STUBS, card_main, end, other_job, read_state, write_state

RECORD = str(STUBS / "record-args")


def run(clock, folder, *more):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "batch", "--limit", "10m", *more, "--", RECORD, "x")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_mark_is_kept_with_the_job_and_only_when_it_was_given(clock, folder, record, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process, limit=60)])
    seen = {}
    clock.at(2, lambda: seen.update(read_state(folder)))
    clock.at(3, lambda: end(stand_in_process))
    run(clock, folder, "--give-way", "15m")
    assert [job.get("give_way") for job in seen["jobs"]] == [None, 900]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_marked_job_waits_out_its_time_after_the_last_other_job(clock, folder, record, capsys):
    write_state(folder, next_number=3)
    state = read_state(folder)
    state["unmarked"] = {"id": 2, "ended": START - 60}

    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert run(clock, folder, "--give-way", "15m") == 0
    assert clock.now() >= START + 840
    assert "card: job 3 waits: it gives way until 08:14Z, as job 2 ended at 07:59Z." in capsys.readouterr().err.replace(' "batch"', "").splitlines()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_wait_refuses_a_job_that_would_give_way(clock, folder, record, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, state="waiting")])
    assert run(clock, folder, "--give-way", "15m", "--no-wait") == 121
    assert "cannot start now: it gives way, and job 1 waits" in capsys.readouterr().err
    assert not record.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_says_that_the_job_gives_way(clock, folder, record, capsys):
    assert run(clock, folder, "--give-way", "15m", "--dry-run") == 0
    assert "(limit 10m, cannot be stopped, gives way for 15m)" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("given", ["15", "0m", "x", "25h", ""])
def test_a_bad_time_is_refused(clock, folder, record, capsys, given):
    assert run(clock, folder, "--give-way", given) == 2
    assert capsys.readouterr().err.startswith("card: --give-way: at most 24h" if given == "25h" else f"card: '{given}' is not a duration")
    assert not record.exists()


def test_the_flag_cannot_be_shortened(clock, folder, record):
    assert run(clock, folder, "--give", "15m") == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_help_says_it(clock, capsys):
    card_main(clock, "run", "--help")
    assert "--give-way DURATION" in capsys.readouterr().out
