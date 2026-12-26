"""Tier 2: every ending of a closing that leaves the private drive open, or not locked, says what is known of a planned stop of the machine (gardener's I1, I3 and I4 of its reading of 27cd707, and its answer on SCOPE, 26 December 2026). Stand-ins as in test_cleanroom_close.py."""
import os
import signal
import subprocess
import sys
import time

import pytest
from test_cleanroom_checks import box, cleanroom, job, look, status  # noqa: F401
from test_cleanroom_close import AGAIN, CLOSED, CLOSING, close, private  # noqa: F401
from test_cleanroom_drive_in_trouble import PULLED
from test_cleanroom_edges import at_work
from test_cleanroom_holds_and_stops import (  # noqa: F401
    CALLED_OFF,
    HEARD_LATER,
    may_stop,
    plan,
    shutdown,
    with_state,
)
from test_cleanroom_open import PLACE, opened, ready  # noqa: F401
from test_cleanroom_stays_open import MARK, MAY_COME, WAS_OFF, talk  # noqa: F401

from servertools import (
    cardapart,
    cardstate,
    cardstopwaits,
    cleanroomchecks,
    cleanroomclose,
    cleanroomsteps,
    typed,
)

NOT_LOOKED = "Whether a stop of the machine is planned was not looked at"
ASKED_FOR = "hether a stop of the machine was planned is not known: only one that was asked for already can still come: sudo shutdown -c calls it off"


def silent(*_args):
    raise cardapart.CardUnusable("card cannot be asked: it gave no answer")


def cannot_be_unmounted(box):  # noqa: F811
    (box.folder / "fails-once").write_text(CLOSING[1], encoding="utf-8")


def pulled_out_at_the_end(box, monkeypatch):  # noqa: F811
    real = cleanroomsteps.umount
    monkeypatch.setattr(cleanroomsteps, "umount", lambda place: (box.drives() if place == PLACE else None, real(place))[1])


# I1: not locked, or pulled out

def test_not_locked_after_card_gave_no_answer_says_that_a_stop_may_still_come(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cardapart, "call_stop_off", silent)
    cannot_be_unmounted(private)
    err = close(capfd, left=4)[1]
    assert "c07 is NOT locked yet" in err and err.endswith(f". W{ASKED_FOR}\n")


def test_and_after_a_stop_that_could_not_be_called_off(private, capfd, shutdown):  # noqa: F811
    may_stop(private, cancel="")
    with_state(private, stop_after=plan(shutdown_at=time.time()))
    cannot_be_unmounted(private)
    err = close(capfd, left=4)[1]
    assert "c07 is NOT locked yet" in err and err.endswith(f". {MAY_COME}\n")


def test_and_nothing_of_one_that_was_called_off(private, capfd, shutdown):  # noqa: F811
    """The mark is there still, so no new plan comes."""
    may_stop(private)
    with_state(private, stop_after=plan())
    cannot_be_unmounted(private)
    lines, err = close(capfd, left=4)
    assert CALLED_OFF in lines and err.endswith("once it is off, the drive is locked\n")


def test_a_drive_that_was_pulled_out_after_card_gave_no_answer_says_so_too(private, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cardapart, "call_stop_off", silent)
    pulled_out_at_the_end(private, monkeypatch)
    lines = close(capfd, left=1)[0]
    assert PULLED in lines and lines[-2] == f"w{ASKED_FOR}" and lines[-1].startswith("c07 is let go")


# I1: before anything was asked

def test_ctrl_c_before_card_is_asked_says_that_it_was_not_looked_at(private, capfd, monkeypatch):  # noqa: F811
    def by_hand(_code):
        raise KeyboardInterrupt
    monkeypatch.setattr(cleanroomchecks, "is_there", by_hand)
    assert close(capfd, left=3)[1] == f"cleanroom: stopped by hand; c07 is open at {PLACE}: do not unplug anything, and run cleanroom close again. {NOT_LOOKED}\n"


def test_so_does_a_fault_before_that(private, capfd, monkeypatch):  # noqa: F811
    def broken(*_args):
        raise RuntimeError("for the test")
    monkeypatch.setattr(cleanroomclose, "_mounts_of", broken)
    err = close(capfd, left=3)[1]
    assert err.startswith("cleanroom: c07 stays open: ") and err.endswith(f". {NOT_LOOKED}\n")


@pytest.fixture
def no_overlay(private):  # noqa: F811
    """An opening that was cut off: the queue in force is the machine's own."""
    private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if not line.startswith("overlay /data/work ")))
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    return private


def test_and_a_drive_without_its_overlay(no_overlay, capfd):
    lines, err = close(capfd, left=3)
    assert err == f"cleanroom: c07 stays open: in use by less (812): {PLACE}/letter.txt: {AGAIN}. {NOT_LOOKED}\n" and NOT_LOOKED not in lines


# I3: Ctrl-C that waits is announced

def test_before_ctrl_c_is_held_back_it_is_said_for_how_long(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan())
    assert close(capfd)[0] == [HEARD_LATER, CALLED_OFF, *CLOSED]


@pytest.mark.parametrize("slow", ["lock_is_free", "planned_stop"])
def test_ctrl_c_during_the_looks_before_it_is_heard_at_once(private, capfd, monkeypatch, shutdown, slow):  # noqa: F811
    """The look at card's lock takes up to 90 seconds; the one at the plan, after a full drive was found, as many again."""
    may_stop(private)
    with_state(private, stop_after=plan())
    real, asked = getattr(cardapart, slow), []

    def by_hand(*args):
        if not asked:
            asked.append(1)
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(0.01)
            asked.append("went on")
        return real(*args)
    monkeypatch.setattr(cardapart, slow, by_hand)
    err = close(capfd, left=3)[1]
    assert asked == [1] and err.startswith("cleanroom: c07 stays open: stopped by hand. The machine's stop that is planned after job 7 (lab) STANDS")


# I4: the mark of a closing that was killed

CUT_OFF = ("no private drive is open, but the closing of c07 was cut off before its leak check: while its mark (/run/miao/closing) is there, no planned stop of the machine comes, and programs that look for it start nothing: "
           "run sudo ./cleanroom close")


def test_status_names_the_mark_where_no_drive_is_open_too(box, capfd):  # noqa: F811
    """Killed between the locking and the leak check: the machine's own queue is in force again, and a stop that is planned there was held back for good."""
    box.write("run/miao/opened", "c07\n")
    box.write(MARK, "c07\n1 x\n")
    assert status(capfd) == (3, ("", f"cleanroom: {CUT_OFF}\n"))
    with at_work(box):
        assert status(capfd)[0] == 0


def test_the_mark_says_which_process_closes(private, capfd, monkeypatch):  # noqa: F811
    seen, real = [], cardapart.call_stop_off
    monkeypatch.setattr(cardstate, "boot_id", lambda: "this-boot")
    monkeypatch.setattr(cardapart, "call_stop_off", lambda folder: (seen.append(private.read(MARK)), real(folder))[1])
    assert close(capfd)[0] == CLOSED and seen == [f"c07\n{os.getpid()} this-boot\n"]


@pytest.fixture
def mark(tmp_path, monkeypatch):
    path = tmp_path / "closing"
    monkeypatch.setattr(cardstate, "CLOSING", str(path))
    monkeypatch.setattr(cardstate, "boot_id", lambda: "this-boot")
    return path


def ended_process():
    with subprocess.Popen([sys.executable, "-c", ""]) as child:
        child.wait()
    return child.pid


def test_card_tells_a_closing_that_was_cut_off_from_one_at_work(mark):
    assert not cardstate.closing_was_cut_off()
    for text, cut_off in ((f"c07\n{os.getpid()} this-boot\n", False), (f"c07\n{ended_process()} this-boot\n", True), (f"c07\n{os.getpid()} another\n", True), ("c07\n", False), ("c07\nx y\n", False)):
        mark.write_text(text, encoding="utf-8")
        assert cardstate.closing_was_cut_off() is cut_off, text
        assert cardstate.drive_is_closing()          # for the words alone: the stop is held back as before


def test_and_says_so_where_the_stop_waits_for_it():
    close_it = typed.line("cleanroom", "close")
    assert cardstopwaits.waits_for(9, [], closing=True, cut_off=True) == f" It waits for the end of cleanroom's closing of a private drive, which was cut off ({close_it}), too."


# SCOPE: told before the opening, while it can be mended: the card.conf that is in force in a session is the machine's own, brought along at each opening

def of_scope(name):
    return (f"to note: the card's services: {name} would run in no group of its own, as card.conf has no SCOPE: a plain close cannot tell it from other programs then, and may end a film and leave the drive open all the same: "
            "add the line SCOPE=user (SCOPE=yes where card runs as root) to /data/work/card-queue/card.conf")


def services(box, conf, more=""):  # noqa: F811
    folder = box.root / "data/work/services"
    folder.mkdir(parents=True, exist_ok=True)
    box.write("data/work/services/talk.conf", f"START=true\nSTOP=true\nHEALTH=false\nMAINTAINER=us\n{more}")
    (folder / "talk.conf").chmod(0o600)
    box.write("data/work/card-queue/card.conf", f"OWNER=ana\n{conf}SERVICES={folder}\n")


def test_the_look_before_an_opening_notes_that_card_conf_has_no_scope(box, capfd):  # noqa: F811
    services(box, "")
    left, lines = look(capfd)
    assert left == 0 and lines.count(of_scope("talk")) == 1


@pytest.mark.parametrize("conf, more", [("SCOPE=user\n", ""), ("", "SANDBOX=films\n")])
def test_and_nothing_where_it_has_one_or_the_service_a_sandbox(box, capfd, conf, more):  # noqa: F811
    services(box, conf, more)
    left, lines = look(capfd)
    assert left == 0 and not any("SCOPE" in line for line in lines)


def test_nor_is_it_said_again_once_the_drive_is_open(ready, capfd):  # noqa: F811
    services(ready, "")
    assert not any("SCOPE" in line for line in opened(capfd)[0])


def test_a_card_that_gives_no_answer_to_it_is_no_hindrance(box, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cardapart, "without_groups", silent)
    services(box, "")
    assert look(capfd)[0] == 0


def test_the_words_of_a_stop_that_was_called_off_are_as_they_were(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    assert close(capfd, "--stop-now", left=3)[1].endswith(f". {WAS_OFF}\n")


# The two endings that still said nothing (gardener's small one of its reading of 1699a63)

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_that_somebody_opened_by_hand_says_that_it_was_not_looked_at(private, capfd):  # noqa: F811
    private.write("dev/mapper/old-c07", "/dev/sda\n")
    private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if "c07" not in line and "/data/work" not in line))
    (private.root / "dev/mapper/c07").unlink()
    err = close(capfd, left=3)[1]
    assert "c07 is open under another name, old-c07" in err and err.endswith(f". {NOT_LOOKED}\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_one_that_is_only_unlocked_and_cannot_be_locked(private, capfd):  # noqa: F811
    private.write("proc/mounts", "".join(line for line in private.read("proc/mounts").splitlines(True) if "c07" not in line and not line.startswith("overlay /data/work ")))
    (private.folder / "fails-once").write_text(CLOSING[-1], encoding="utf-8")
    err = close(capfd, left=4)[1]
    assert "c07 is NOT locked yet, it is still unlocked" in err and err.endswith(f". {NOT_LOOKED}\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_no_stop_is_planned_card_is_not_asked_to_call_one_off(private, capfd, monkeypatch):  # noqa: F811
    """While it is asked a Ctrl-C is held back, for up to three minutes, and that was not said."""
    monkeypatch.setattr(cardapart, "call_stop_off", lambda _card: pytest.fail("it was asked"))
    assert close(capfd)[0] == CLOSED
