"""Tier 2: reserve --after-current, a reservation that stops nobody (Miao task 26; PLAN.md, "card reserve
--after-current"; local-llm-trial's Request 08)."""

import pytest
from conftest import START, STUBS, card_main, end, other_job, read_state, write_state

PENDING = {"who": "ana", "until": None, "after_job": 1, "duration": 900}


def reserve(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), "reserve", *args)


@pytest.mark.parametrize("stoppable", [True, False])
def test_with_a_job_running_the_reservation_waits_for_its_end(clock, folder, stand_in_process, capsys, stoppable):
    write_state(folder, [other_job(1, stand_in_process, stoppable=stoppable)])
    assert reserve(clock, folder, "15m", "--after-current") == 0
    assert read_state(folder)["reservation"] == PENDING
    assert capsys.readouterr().out == (
        "card: reserved for ana for 15m once job 1 (film) ends; it is left to run, and ends by 08:59Z at the "
        "latest.\n")


def test_with_nothing_running_it_is_an_ordinary_reservation(clock, folder, capsys):
    assert reserve(clock, folder, "15m", "--after-current") == 0
    assert read_state(folder)["reservation"] == {"who": "ana", "until": START + 900}
    assert capsys.readouterr().out == "card: reserved for ana until 08:15Z. Nothing is running.\n"


def test_with_the_holders_own_job_running_it_is_an_ordinary_reservation(clock, folder, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process, who="ana", stoppable=True)])
    assert reserve(clock, folder, "15m", "--after-current") == 0
    assert read_state(folder)["reservation"] == {"who": "ana", "until": START + 900}


def test_a_dry_run_says_so_and_changes_nothing(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)])
    assert reserve(clock, folder, "15m", "--after-current", "--dry-run") == 0
    assert capsys.readouterr().out == (
        "card: would reserve for ana for 15m once job 1 (film) ends; it is left to run.\n")
    assert read_state(folder)["reservation"] is None


def test_a_stoppable_job_runs_on_and_the_reservation_begins_at_its_end(clock, folder, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CARD_TEST_MARK", str(tmp_path / "mark"))
    clock.at(3, lambda: reserve(clock, folder, "1m", "--after-current"))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s",
                     "--stoppable", "--", str(STUBS / "long-first-time"))
    assert code == 122
    assert "is stopped for" not in capsys.readouterr().err
    state = read_state(folder)
    assert state["reservation"] == {"who": "ana", "until": state["ended"][-1]["ended"] + 60}


def test_a_pending_reservation_begins_when_the_jobs_process_is_found_gone(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)], reservation=dict(PENDING))
    end(stand_in_process)
    assert card_main(clock, "--dir", str(folder), "release", "--dry-run") == 0
    assert card_main(clock, "--dir", str(folder), "status") == 0
    out = capsys.readouterr().out
    assert "Reserved: for ana until 08:15Z.\n" in out


def test_status_shows_a_pending_reservation(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)], reservation=dict(PENDING))
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Reserved: for ana for 15m once job 1 ends.\n" in capsys.readouterr().out


def test_a_pending_reservation_never_runs_out(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)], reservation=dict(PENDING))
    clock.time += 7200
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Reserved: for ana for 15m once job 1 ends.\n" in capsys.readouterr().out
    assert read_state(folder)["reservation"] == PENDING


def test_another_name_is_refused_while_it_is_pending(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)], reservation=dict(PENDING))
    assert reserve(clock, folder, "1h", "--who", "bo") == 121
    assert capsys.readouterr().err == (
        "card: the card is reserved for ana for 15m once job 1 ends: it cannot be reserved for bo as well. "
        "Queue with --wait, or ask for it to be released.\n")


def test_release_ends_a_pending_reservation(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)], reservation=dict(PENDING))
    assert card_main(clock, "--dir", str(folder), "release") == 0
    assert read_state(folder)["reservation"] is None
    assert capsys.readouterr().out == "card: the reservation for ana is ended.\n"


def test_plain_reserve_still_stops_a_stoppable_job(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)])
    assert reserve(clock, folder, "2h") == 0
    assert "Job 1 (film) will be stopped and put back at the head of the queue." in capsys.readouterr().out


def test_help_names_after_current(capsys):
    assert card_main(None, "reserve", "--help") == 0
    assert "--after-current" in capsys.readouterr().out


def test_a_job_of_another_name_waiting_says_the_reservation_is_pending(clock, folder, capsys):
    write_state(folder, [], reservation=dict(PENDING))
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m",
                     "--no-wait", "--", "true") == 121
    assert capsys.readouterr().err == (
        "card: job 1 cannot start now: the card is reserved for ana for 15m once job 1 ends. It was not queued.\n")
