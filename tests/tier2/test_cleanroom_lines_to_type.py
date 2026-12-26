"""Tier 2: what cleanroom and card tell a person to type can be typed as it stands (gardener's M2 of its reading of 27cd707, 26 December 2026): `card` is on nobody's PATH, and a login that is not the queue's may not write there, while the machine may go off within the minute. And a stop
that was planned after another was called off is asked for too (its M3). Stand-ins as in test_cleanroom_close.py."""
import json
import os
import shlex
import time
from pathlib import Path

import pytest
from test_cleanroom_checks import box, cleanroom, job, refused  # noqa: F401
from test_cleanroom_close import AGAIN, STATE, close, private, state  # noqa: F401
from test_cleanroom_holds_and_stops import (  # noqa: F401
    CALLED_OFF,
    may_stop,
    plan,
    shutdown,
    with_state,
)
from test_cleanroom_open import PLACE, ready  # noqa: F401
from test_cleanroom_stays_open import MAY_COME, WAS_OFF, stops_by_hand

from servertools import cardapart, cardstopwaits

RELEASE = Path(__file__).resolve().parents[2]
CARD = f"sudo {RELEASE}/card --dir /data/work/card-queue"
CLOSE = f"sudo {RELEASE}/cleanroom close"
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def stands(number):
    return f"The machine's stop that is planned after job {number} (lab) STANDS, and may come as soon as card has nothing left to do, within a minute if that is now, with the drive open: {CARD} cancel-stop calls it off"


def silent(*_args):
    raise cardapart.CardUnusable("card cannot be asked: it gave no answer")


# M2

@WAITING
def test_the_line_that_calls_the_stop_off_names_the_program_by_its_whole_path_and_becomes_root(private, capfd, monkeypatch):  # noqa: F811
    with_state(private, job(7, "running"), stop_after=plan())
    stops_by_hand(monkeypatch)
    err = close(capfd, "--stop-now", left=3)[1]
    assert err == f"cleanroom: c07 stays open: stopped by hand. {stands(7)}\n"
    program = shlex.split(err.partition("with the drive open: ")[2])[1]
    assert os.access(program, os.X_OK)


@WAITING
def test_so_does_the_one_that_asks_whether_a_stop_is_planned(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cardapart, "planned_stop", silent)
    with_state(private, job(7, "running"), stop_after=plan())
    assert close(capfd, left=3)[1].endswith(f". Whether a stop of the machine is planned is not known, and it may come at any moment, with the drive open: {CARD} status says it\n")


@WAITING
def test_and_what_is_said_on_a_full_drive(private, capfd, monkeypatch):  # noqa: F811
    def unwritten(*_args):
        raise cardapart.Unwritten("No space left on device")
    monkeypatch.setattr(cardapart, "call_stop_off", unwritten)
    with_state(private, stop_after=plan())
    assert any(f"make room, and type {CARD} cancel-stop. If the server" in line for line in close(capfd)[0])


@WAITING
def test_and_card_where_the_stop_waits_for_a_closing():
    assert cardstopwaits.waits_for(9, [], closing=True) == f" It waits for the end of cleanroom's closing of a private drive (if none is at work: {CLOSE}) too."


@WAITING
def test_and_an_opening_that_a_planned_stop_refuses(box, capfd):  # noqa: F811
    with_state(box, stop_after=plan())
    assert cleanroom("open", "c07", "--dry-run") == 3
    assert f"it would come in the midst of this: {CARD} cancel-stop calls it off" in capfd.readouterr().out


@WAITING
def test_and_one_beside_a_drive_that_is_open(private, capfd):  # noqa: F811
    assert cleanroom("open", "c08", "--dry-run") == 3
    assert f"c07 is open at {PLACE}: close it first: {CLOSE}" in capfd.readouterr().err


@WAITING
def test_a_folder_with_a_space_or_a_quote_is_one_word_there():
    from servertools import typed
    assert shlex.split(typed.line("card", "--dir", "/data/it's here", "status")) == ["sudo", f"{RELEASE}/card", "--dir", "/data/it's here", "status"]


# M3

def planned_anew(box, number):  # noqa: F811
    """Somebody plans another stop, once the first is called off."""
    def write():
        now = state(box)
        now["stop_after"] = plan(number)
        box.write(STATE, json.dumps(now))
    return write


@WAITING
@pytest.mark.parametrize("number", [8, 7])
def test_a_stop_that_was_planned_after_another_was_called_off_is_named(private, capfd, monkeypatch, shutdown, number):  # noqa: F811
    """`less` still holds a file, the close waits for it, and nothing keeps a new plan away; "is called off" was said last, and the machine went off with the drive open."""
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    stops_by_hand(monkeypatch, planned_anew(private, number))
    lines, err = close(capfd, "--when-done", left=3)
    assert CALLED_OFF in lines and err == f"cleanroom: c07 stays open: stopped by hand. {stands(number)}\n" and lines[-1] == stands(number)


@WAITING
def test_and_beside_one_that_could_not_be_called_off(private, capfd, monkeypatch, shutdown):  # noqa: F811
    may_stop(private, cancel="")
    with_state(private, stop_after=plan(shutdown_at=time.time()))
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    stops_by_hand(monkeypatch, planned_anew(private, 8))
    assert close(capfd, "--when-done", left=3)[1] == f"cleanroom: c07 stays open: stopped by hand. {MAY_COME}. {stands(8)}\n"


@WAITING
def test_where_card_says_nothing_any_more_it_is_not_known_though_one_was_called_off(private, capfd, monkeypatch, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    stops_by_hand(monkeypatch)
    monkeypatch.setattr(cardapart, "planned_stop", silent)
    assert "is not known, and it may come at any moment" in close(capfd, "--when-done", left=3)[1]


def test_with_no_new_plan_the_last_line_says_that_it_was_called_off(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    assert close(capfd, "--stop-now", left=3)[1] == f"cleanroom: c07 stays open: in use by less (812): {PLACE}/letter.txt: {AGAIN}. {WAS_OFF}\n"
