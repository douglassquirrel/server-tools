"""Tier 2: where card's notes about a planned stop and the machine no longer agree (gardener's reading of 25 December 2026; PLAN.md, Settled 278): SHUTDOWN ran and the notes do not say so, or it ran and the server stays up; what outlasts
the plan; a card that is being ended itself. Whom SHUTDOWN runs as: test_card_stop_as_whom.py."""
import json
import os
import signal

import pytest
from conftest import START, other_job, read_state, write_state
from test_card_stop_as_whom import new_conf
from test_card_stop_told import (
    as_json,
    asked,
    boot,  # noqa: F401  (a fixture)
    calls,
    card,
    full_disk,
    planned,
    shutdown,  # noqa: F401  (a fixture)
    told,
)

from servertools import cardbase, cardstate

HOUR = 3600


def with_hold(folder, until, number=1, who="film"):
    state = read_state(folder)
    state["holds"] = [*state.get("holds", []), {"id": number, "who": who, "what": "the third film", "since": START, "until": until}]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def said_by_stop_after(clock, folder, process, capsys, *more):
    write_state(folder, [other_job(5, process)], next_number=6)
    return lambda: (card(clock, folder, "stop-after", "5", "--who", "lab", *more), capsys.readouterr().out)[1]


def queue_a_job(clock, folder):
    return card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/usr/bin/true")


# M1: SHUTDOWN may have run though the notes do not say so

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cancel_stop_calls_the_shutdown_off_when_it_may_have_run_unnoted(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    planned(clock, folder, stand_in_process)                          # the job has ended; a full disk kept what came after it out of the notes
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 0
    assert calls(shutdown) == ["stop cancel"]
    assert capsys.readouterr().out == ("card: the planned server stop after job 5 is cancelled, and SHUTDOWN_CANCEL ran, as the server may have been asked to stop: look that it "
                                       "stays up.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cancel_stop_calls_the_shutdown_off_after_one_that_failed(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "1")                   # a script whose second line fails has asked for the stop in its first
    planned(clock, folder, stand_in_process)
    card(clock, folder, "release")
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "0")
    assert card(clock, folder, "cancel-stop") == 0
    assert calls(shutdown) == ["stop shutdown -h +10", "stop cancel"]


def test_cancel_stop_while_the_plans_job_runs_calls_nothing_off(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    card(clock, folder, "stop-after", "5", "--who", "lab")
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 0
    assert calls(shutdown) == [] and capsys.readouterr().out == "card: the planned server stop after job 5 is cancelled.\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("cancel", "why"), [(None, "card.conf has no SHUTDOWN_CANCEL"), ("SHUTDOWN_CANCEL=/no/such/program", "SHUTDOWN_CANCEL could not start"),
                                             ("SHUTDOWN_CANCEL=/usr/bin/false", "SHUTDOWN_CANCEL exit 1")])
def test_a_plan_that_may_have_been_asked_is_cancelled_though_it_cannot_be_called_off(clock, folder, shutdown, stand_in_process, capsys, cancel, why):  # noqa: F811
    """To refuse would leave a plan standing that somebody wants gone, and the stop would come. What is not known is said."""
    new_conf(folder, "SHUTDOWN=/usr/bin/true", *([cancel] if cancel else []))
    planned(clock, folder, stand_in_process)
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 0
    said = capsys.readouterr()
    assert said.out == "card: the planned server stop after job 5 is cancelled.\n"
    assert said.err == f"card: the server may have been asked to stop already, and that is not called off ({why}): make sure on the server with shutdown -c\n"
    assert read_state(folder)["stop_after"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_helper_notes_the_stop_it_asked_for_though_a_job_has_come_since(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    """Room is made on the disk, and somebody queues a job before the helper looks again: the notes must say as soon as they can that the server goes down."""
    planned(clock, folder, stand_in_process)
    full_disk(monkeypatch, clock, START + 100)
    job = {**other_job(6, stand_in_process), "pid": os.getpid()}

    def somebody_queues():
        state = read_state(folder)
        state["jobs"] = [job]
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(100, somebody_queues)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 12 * HOUR)) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"]
    assert read_state(folder)["stop_after"]["shutdown_at"] == START + 60
    assert clock.time <= START + 110                                  # some seconds after there was room, not at the next minute


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_asked_on_a_full_disk_does_not_lapse(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    planned(clock, folder, stand_in_process, "--within", "1h")
    known = cardstate.Folder(folder)
    full_disk(monkeypatch, clock, START + 3590)
    clock.sleep(3580)
    with pytest.raises(cardbase.CardError, match="No space left"), known.changing(clock.now()):
        pass
    clock.sleep(60)                                                   # the plan's time is over
    with known.changing(clock.now()):
        pass
    assert read_state(folder)["stop_after"]["shutdown_at"] == START + 3580 and calls(shutdown) == ["stop shutdown -h +10"]


# M2: SHUTDOWN ran, and the server stays up

DID_NOT_COME = "Server stop: asked of the server at 08:00Z on 15 January, after job 5 (lab), and it did not come: the server runs on."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_did_not_come_in_an_hour_is_over_and_told(clock, folder, shutdown, stand_in_process, boot, capsys):  # noqa: F811
    asked(clock, folder, stand_in_process)
    clock.sleep(HOUR - 1)
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z, after job 5 (lab)."]
    clock.sleep(1)
    assert told(clock, folder, capsys) == [DID_NOT_COME]
    over = as_json(clock, folder, capsys)
    assert over["stop_after"] is None and (over["stop_over"]["how"], over["stop_over"]["ended"]) == ("did not come", START + HOUR)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_jobs_are_taken_again_once_a_stop_did_not_come(clock, folder, shutdown, stand_in_process, boot, capsys):  # noqa: F811
    asked(clock, folder, stand_in_process)
    clock.sleep(HOUR - 1)
    assert queue_a_job(clock, folder) == 121
    clock.sleep(2)
    assert queue_a_job(clock, folder) == 0
    assert told(clock, folder, capsys) == [DID_NOT_COME] and calls(shutdown) == ["stop shutdown -h +10"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_came_is_not_told_as_one_that_did_not(clock, folder, shutdown, stand_in_process, boot, capsys):  # noqa: F811
    asked(clock, folder, stand_in_process)
    boot["id"] = "after the restart"
    clock.sleep(5 * HOUR)
    assert told(clock, folder, capsys) == ["Server stop: asked of the server at 08:00Z on 15 January, after job 5 (lab); the machine has started again since."]


# M3: what outlasts the plan

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_after_names_a_hold_that_outlasts_the_plan(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    say = said_by_stop_after(clock, folder, stand_in_process, capsys, "--within", "1h")
    with_hold(folder, START + 5 * HOUR)
    assert say() == ("card: the server will stop after job 5 (film) ends and the card is empty, until 09:00Z.\n"
                     "card: It waits for the end of hold 1 (film, until 13:00Z) too. Hold 1 ends after this plan's time: the server will not stop unless film ends it sooner.\n")
    [line] = told(clock, folder, capsys)
    assert line == ("Server stop: after job 5 ends and the card is empty, until 09:00Z (lab). It waits for the end of hold 1 (film, until 13:00Z) too. Hold 1 ends after this plan's "
                    "time: the server will not stop unless film ends it sooner.")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_names_what_stands_too(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    say = said_by_stop_after(clock, folder, stand_in_process, capsys, "--dry-run")
    with_hold(folder, START + 5 * HOUR)
    assert say().splitlines()[1:] == ["card: It waits for the end of hold 1 (film, until 13:00Z) too."]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_two_holds_and_a_reservation_that_outlast_the_plan_are_all_named(clock, folder, shutdown, stand_in_process, capsys):  # noqa: F811
    say = said_by_stop_after(clock, folder, stand_in_process, capsys, "--within", "1h")
    with_hold(folder, START + 5 * HOUR)
    with_hold(folder, START + 600, number=2, who="lab")
    state = read_state(folder)
    state["reservation"] = {"who": "ana", "until": START + 30 * HOUR}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert say().splitlines()[1] == (
        "card: It waits for the end of hold 1 (film, until 13:00Z), hold 2 (lab, until 08:10Z) and ana's reservation (until 14:00Z on 16 January) too. Hold 1 and ana's reservation "
        "end after this plan's time: the server will not stop unless film and ana end them sooner.")


# I4: card is itself being ended, by a restart perhaps

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_card_that_is_being_ended_asks_for_no_stop(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    planned(clock, folder, stand_in_process)
    monkeypatch.setitem(cardbase.STOPPED, "signal", signal.SIGTERM)
    with cardstate.Folder(folder).changing(clock.now()):
        pass
    assert calls(shutdown) == [] and read_state(folder)["stop_after"]["shutdown_at"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_helper_ends_soon_after_a_signal_and_asks_for_nothing(clock, folder, shutdown, stand_in_process):  # noqa: F811
    planned(clock, folder, stand_in_process)
    clock.at(20, lambda: cardbase.on_signal(signal.SIGTERM, None))
    assert card(clock, folder, "look-for-stop", "--until", str(START + 12 * HOUR)) == 0
    assert calls(shutdown) == [] and clock.time <= START + 30


# A full disk, for whoever types

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_full_disk_is_said_in_words(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):  # noqa: F811
    asked(clock, folder, stand_in_process)
    capsys.readouterr()
    full_disk(monkeypatch, clock, START + HOUR)
    assert card(clock, folder, "cancel-stop") == 120
    assert capsys.readouterr().err == (f"card: the queue in {folder} cannot be written (No space left on device): what this command did may not be noted: make room on that disk, "
                                       "then run it again\n")
