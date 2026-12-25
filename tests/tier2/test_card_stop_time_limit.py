"""Tier 2: for how long SHUTDOWN and SHUTDOWN_CANCEL of card.conf may run at most, as they run under card's lock (gardener's I2 of 25 December 2026; PLAN.md, Settled 278). Whom they run as: test_card_becomes_the_owner.py."""
import time

from conftest import START, read_state
from test_card_stop_told import calls, card, planned, shutdown  # noqa: F401  (shutdown is a fixture)

from servertools import cardstate


def stop_command():
    from servertools import cardstopcommand
    return cardstopcommand


def new_conf(folder, *lines):
    (folder / "card.conf").write_text("\n".join(("OWNER=ana", "GRACE=5s", *lines)) + "\n", encoding="utf-8")



def test_a_shutdown_that_does_not_end_is_ended_and_has_failed(clock, folder, stand_in_process, capsys, monkeypatch):
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    new_conf(folder, "SHUTDOWN=/bin/sleep 20")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    card(clock, folder, "release")
    assert time.monotonic() - before < 10
    assert read_state(folder)["stop_after"]["failed"]["why"] == "SHUTDOWN did not end within 0.3 seconds, so it is not known whether the server stops"


def test_a_shutdown_that_leaves_a_program_behind_does_not_hold_card(clock, folder, stand_in_process, capsys):
    new_conf(folder, "SHUTDOWN=/bin/sh -c 'sleep 8 & echo on its way'")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    card(clock, folder, "release")
    assert time.monotonic() - before < 6
    assert "as planned after job 5: on its way\n" in capsys.readouterr().err and read_state(folder)["stop_after"]["shutdown_at"] == START


def test_words_of_shutdown_that_are_no_text_do_not_end_the_helper(clock, folder, stand_in_process, capsys):
    new_conf(folder, "SHUTDOWN=/usr/bin/printf 'caf\\351\\n'")
    planned(clock, folder, stand_in_process)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 3600)) == 0
    assert read_state(folder)["stop_after"]["shutdown_at"] == START + 60
    assert "caf\ufffd" in capsys.readouterr().err


def test_a_shutdown_cancel_that_does_not_end_keeps_the_plan(clock, folder, stand_in_process, capsys, monkeypatch):
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    new_conf(folder, "SHUTDOWN=/usr/bin/true", "SHUTDOWN_CANCEL=/bin/sleep 20")
    planned(clock, folder, stand_in_process)
    with cardstate.Folder(folder).changing(clock.now()):
        pass
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err.startswith("card: SHUTDOWN_CANCEL failed (did not end within 0.3 seconds): the server may still stop, and the plan stays")
