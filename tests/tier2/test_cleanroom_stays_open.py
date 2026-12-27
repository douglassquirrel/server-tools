"""Tier 2: a closing that leaves the private drive open (gardener's M1, M3, M4 and I4 of its reading of 8859d83, 26 December 2026). "c07 stays open" is what a person goes by: where a stop of the machine is planned it was untrue within the minute, and no line said so. A plain close that
is refused marks nothing, as programs that look for the mark end their own work. And a mark that a killed closing left behind is named. Stand-ins as in test_cleanroom_close.py."""
import json
import os
import signal

import pytest
from test_cleanroom_checks import box, cleanroom, job, status  # noqa: F401
from test_cleanroom_close import (  # noqa: F401
    AGAIN,
    CLOSED,
    STATE,
    UNASKED,
    close,
    ends,
    private,
    state,
)
from test_cleanroom_drive_in_trouble import full
from test_cleanroom_edges import at_work
from test_cleanroom_holds_and_stops import (  # noqa: F401
    CALLED_OFF,
    may_stop,
    plan,
    shutdown,
    with_state,
)
from test_cleanroom_open import PLACE, ready  # noqa: F401

from servertools import cardapart, cleanroomclose, cleanroomsteps, typed

MARK = "run/miao/closing"
CARD = f"{typed.line('card')} --dir /data/work/card-queue"
WAITS = "let it end, or close with --when-done or --stop-now"


def stands(number, make_room=""):
    return (f"The machine's stop that is planned after job {number} (lab) STANDS, and may come as soon as card has nothing left to do, within a minute if that is now, with the drive open: {make_room}{CARD} cancel-stop calls it off")


WAS_OFF = "The machine's stop that was planned after job 7 (lab) is called off, though the drive stays open: plan it anew, if it is wanted still"
MAY_COME = "The machine's stop that was planned after job 7 (lab) could not be called off, and may come at any moment, with the drive open: sudo shutdown -c calls it off"
NOT_KNOWN = f"Whether a stop of the machine is planned is not known, and it may come at any moment, with the drive open: {CARD} status says it"


def stops_by_hand(monkeypatch, before=lambda: None):
    """Ctrl-C at the first look while it waits."""
    def sleep(_seconds):
        before()
        raise KeyboardInterrupt
    monkeypatch.setattr(cleanroomclose, "sleep", sleep)


@pytest.fixture
def steps(private, monkeypatch):  # noqa: F811
    """What was done, in its order: the mark written, the plan asked for (with the mark there or not), the reservation given back."""
    done, write, ask, release = [], cleanroomsteps.write, cardapart.planned_stop, cardapart.release

    def written(path, text):
        write(path, text)
        if path.endswith("/closing"):
            done.append("marked")
    monkeypatch.setattr(cleanroomsteps, "write", written)
    monkeypatch.setattr(cardapart, "planned_stop", lambda card: (done.append(f"asked, mark {(private.root / MARK).exists()}"), ask(card))[1])
    monkeypatch.setattr(cardapart, "release", lambda card: (done.append(f"released, mark {(private.root / MARK).exists()}"), release(card))[1])
    return done


# M1: a stop of the machine that is planned, where the drive stays open

@pytest.mark.parametrize("way", ["--stop-now", "--when-done"])
def test_ctrl_c_while_it_waits_for_the_jobs_names_the_stop_that_stands_in_the_last_line(private, capfd, monkeypatch, steps, way):  # noqa: F811
    with_state(private, job(7, "running"), stop_after=plan())
    stops_by_hand(monkeypatch)
    lines, err = close(capfd, way, left=3)
    assert err == f"cleanroom: c07 stays open: stopped by hand. {stands(7)}\n"
    assert steps == ["marked", "asked, mark True", "released, mark False"] and lines[-1] == stands(7)          # said before the reservation goes too: the stop may come there and then


def test_so_does_a_plan_after_a_job_that_waited_and_was_taken_off_the_queue(private, capfd, monkeypatch):  # noqa: F811
    with_state(private, job(7, "running"), job(8, "waiting"), stop_after=plan(8))
    stops_by_hand(monkeypatch)
    assert close(capfd, "--when-done", left=3)[1] == f"cleanroom: c07 stays open: stopped by hand. {stands(8)}\n"


def test_and_a_plain_close_that_a_job_refuses(private, capfd):  # noqa: F811
    """Whoever lets the job end, as told, makes the stop due before the second close."""
    with_state(private, job(7, "running"), stop_after=plan())
    assert close(capfd, left=3)[1] == f"cleanroom: c07 stays open: job 7 (film) runs: {WAITS}. {stands(7)}\n"


def test_and_a_job_that_card_cannot_ask_to_stop(private, capfd):  # noqa: F811
    with_state(private, job(7, "running"), stop_after=plan())
    full(private)
    assert close(capfd, "--stop-now", left=3)[1] == f"cleanroom: c07 stays open: job 7 (film) runs, and card cannot ask it to stop: end it by hand, and close again, or shut the machine down: once it is off, the drive is locked. {stands(7, 'make room, then ')}\n"


def test_ctrl_c_while_card_calls_it_off_is_heard_once_card_has_answered(private, capfd, monkeypatch, shutdown):  # noqa: F811
    """It was heard at once, the mark went, card was released, and the stop came within the minute. Now it is known what became of it."""
    may_stop(private)
    with_state(private, stop_after=plan())
    real = cardapart.call_stop_off

    def by_hand(card):
        os.kill(os.getpid(), signal.SIGINT)
        return real(card)
    monkeypatch.setattr(cardapart, "call_stop_off", by_hand)
    lines, err = close(capfd, left=3)
    assert CALLED_OFF in lines and err == f"cleanroom: c07 stays open: stopped by hand. {WAS_OFF}\n"
    assert state(private)["stop_after"] is None and "stop shutdown" not in shutdown()


def test_a_drive_that_stays_open_after_the_stop_was_called_off_says_so_in_the_last_line(private, capfd, shutdown):  # noqa: F811
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    lines, err = close(capfd, "--stop-now", left=3)
    assert CALLED_OFF in lines and err == f"cleanroom: c07 stays open: in use by less (812): {PLACE}/letter.txt: {AGAIN}. {WAS_OFF}\n"


def test_and_one_that_could_not_be_called_off(private, capfd, shutdown):  # noqa: F811
    may_stop(private, cancel="")
    with_state(private, stop_after=plan(shutdown_at=1))
    now = state(private)
    now["stop_after"]["shutdown_at"] = now["stop_after"]["given"]
    private.write(STATE, json.dumps(now))
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    assert close(capfd, "--stop-now", left=3)[1].endswith(f": {AGAIN}. {MAY_COME}\n")


def test_where_card_gives_no_answer_the_last_line_says_that_a_stop_may_come(private, capfd, monkeypatch):  # noqa: F811
    def silent(*_args):
        raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
    monkeypatch.setattr(cardapart, "planned_stop", silent)
    with_state(private, job(7, "running"), stop_after=plan())
    _lines, err = close(capfd, left=3)
    assert err == f"cleanroom: c07 stays open: job 7 (film) runs: {WAITS}. {NOT_KNOWN}\n"


def test_with_no_stop_planned_nothing_is_said_of_one(private, capfd):  # noqa: F811
    with_state(private, job(7, "running"))
    assert close(capfd, left=3) == ([], f"cleanroom: c07 stays open: job 7 (film) runs: {WAITS}\n")


def test_once_the_drive_is_closed_only_a_stop_that_was_asked_for_can_still_come(private, capfd, monkeypatch):  # noqa: F811
    """The plan is on the drive, and that is locked: card status would show the machine's own queue (I4)."""
    def silent(*_args):
        raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
    monkeypatch.setattr(cardapart, "planned_stop", silent)
    lines, err = close(capfd, left=1)
    words = "whether a stop of the machine was planned is not known: only one that was asked for already can still come: sudo shutdown -c calls it off"
    assert err == "" and lines.count(words) == 1 and lines.index(words) > lines.index(CLOSED[1]) and lines[-1] == UNASKED and not any("card status" in line for line in lines)


# M3: what is refused without a mark

def test_a_plain_close_that_a_job_refuses_marks_nothing(private, capfd, steps):  # noqa: F811
    """A film's program that looks for the mark ended itself, though the close was refused."""
    with_state(private, job(7, "running"))
    close(capfd, left=3)
    assert "marked" not in steps


@pytest.fixture
def talk(private):  # noqa: F811
    """A service of card's that is loaded, in a group of its own (SCOPE)."""
    services = private.root / "data/work/services"
    services.mkdir()
    private.write("data/work/services/talk.conf", "START=true\nSTOP=true\nHEALTH=true\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    private.write("data/work/card-queue/card.conf", f"OWNER=ana\nSCOPE=user\nSERVICES={services}\n")
    private.program(700, "tmux: server", "/dev/null", "0100000", "user.slice/user-999.slice/user@999.service/app.slice/card-service-talk.scope")
    return private


def test_nor_does_one_that_a_program_refuses_and_no_service_is_stopped_for_it(talk, capfd, steps):
    """The film's program between two turns: no job of card's runs, and it holds its transcript open."""
    talk.program(812, "python3", "/data/work/lab/transcript.txt", "0100001")
    lines, err = close(capfd, left=3)
    assert (lines, err) == ([], f"cleanroom: c07 stays open: in use by python3 (812): /data/work/lab/transcript.txt: {AGAIN}\n") and "marked" not in steps


@pytest.mark.parametrize("group", ["user.slice/user-1000.slice/user@1000.service/app.slice/card-service-talk.scope", "system.slice/card-svc-talk.service"])
def test_a_service_of_cards_does_not_refuse_it_as_it_is_stopped_first(talk, capfd, steps, group):
    talk.program(812, "python3", f"{PLACE}/work-upper/model.bin", "0100000", group)
    err = close(capfd, left=3)[1]          # the stand-in's program goes on after its service was stopped
    assert "marked" in steps and "(the card's service talk was stopped; card starts it when a job needs it)" in err


def test_a_job_that_begins_between_the_look_and_the_mark_refuses_it_too(private, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.write

    def and_begins(path, text):
        real(path, text)
        if path.endswith("/closing"):
            with_state(private, job(8, "running"))
    monkeypatch.setattr(cleanroomsteps, "write", and_begins)
    assert close(capfd, left=3)[1] == f"cleanroom: c07 stays open: job 8 (film) runs: {WAITS}\n" and not (private.root / MARK).exists()


# M4: a mark that a killed closing left behind

CUT_OFF = f"c07 is open at {PLACE}, but a closing of it was cut off: while its mark (/run/miao/closing) is there, no planned stop of the machine comes, and programs that look for it start nothing: close it again: {typed.line('cleanroom', 'close')}"


def test_status_names_a_closing_that_was_cut_off_and_the_next_close_ends_well(private, capfd):  # noqa: F811
    private.write(MARK, "c07\n")
    assert status(capfd) == (3, ("", f"cleanroom: {CUT_OFF}\n"))
    assert close(capfd)[0] == CLOSED and not (private.root / MARK).exists()


def test_a_closing_that_is_at_work_is_not_called_cut_off(private, capfd):  # noqa: F811
    private.write(MARK, "c07\n")
    with at_work(private):
        assert status(capfd) == (0, (f"cleanroom: c07 is open at {PLACE}\ncleanroom: a cleanroom or work-backup is at work just now, in another window\n", ""))


def test_whoever_asks_may_look_into_the_folder_of_the_marks_whatever_roots_umask_is(private, capfd):  # noqa: F811
    """Made under 077 no account could look, "cannot be looked at" counts as there, and no planned stop ever came."""
    (private.root / "run/miao").chmod(0o700)
    old = os.umask(0o077)
    try:
        close(capfd)
    finally:
        os.umask(old)
    assert (private.root / "run/miao").stat().st_mode & 0o777 == 0o755


def test_what_card_starts_for_it_hears_a_stop_though_cleanroom_holds_them_back(private, tmp_path, monkeypatch):  # noqa: F811
    """Ctrl-C and the rest are held back in cleanroom while card is asked, and a process begins with what its maker holds back."""
    from servertools import cardasked
    monkeypatch.setattr(cardasked, "work", lambda *_args: None)
    before = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM, signal.SIGINT])
    try:
        cardasked.main(["/nowhere"])
        assert not signal.pthread_sigmask(signal.SIG_BLOCK, []) & {signal.SIGTERM, signal.SIGINT}
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)




def no_scope(talk, health="true", more=""):
    talk.write("data/work/services/talk.conf", f"START=true\nSTOP=true\nHEALTH={health}\nMAINTAINER=us\n{more}")
    talk.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={talk.root / 'data/work/services'}\n")
    talk.write("proc/700/cgroup", "0::/user.slice\n")


def test_without_groups_of_their_own_a_service_that_is_not_loaded_hinders_no_look(talk, capfd, steps):
    """Seen on a real machine: card.conf had no SCOPE, no service was loaded, and the film's program ended itself all the same."""
    no_scope(talk, health="false")
    talk.program(812, "python3", "/data/work/lab/transcript.txt", "0100001")
    assert close(capfd, left=3)[1] == f"cleanroom: c07 stays open: in use by python3 (812): /data/work/lab/transcript.txt: {AGAIN}\n" and "marked" not in steps


def test_one_that_is_loaded_does_as_nobody_can_tell_it_from_another_program(talk, capfd, steps):
    no_scope(talk)
    talk.program(812, "python3", "/data/work/lab/transcript.txt", "0100001")
    assert "(the card's service talk was stopped" in close(capfd, left=3)[1] and "marked" in steps


def test_so_does_one_on_cards_record_whose_file_is_gone(talk, capfd, steps):
    no_scope(talk)
    (talk.root / "data/work/services/talk.conf").unlink()
    with_state(talk, loaded={"talk": {"since": 1, "job": None}})
    talk.program(812, "python3", "/data/work/lab/transcript.txt", "0100001")
    close(capfd, left=3)
    assert "marked" in steps


def test_a_stop_that_was_called_off_is_not_said_a_third_time(private, capfd, shutdown):  # noqa: F811
    """Before the mark goes only a stop that may still come is said: there and then nobody may be left to read the last line."""
    may_stop(private)
    with_state(private, stop_after=plan())
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    assert WAS_OFF not in close(capfd, "--stop-now", left=3)[0]
