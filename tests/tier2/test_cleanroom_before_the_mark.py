"""Tier 2: what is looked at before a drive is marked as closing, or opened (gardener's M1, M3 and M5 of its reading of 1699a63, 26 December 2026): a program of a film's ends itself when it sees the mark, so whatever refuses a plain close is found before; and the leak check of a session that was
cut off is made before the drive is opened again. Stand-ins as in test_cleanroom_close.py."""
import pytest
from test_cleanroom_checks import box, cleanroom, look  # noqa: F401
from test_cleanroom_close import AGAIN, close, private  # noqa: F401
from test_cleanroom_holds_and_stops import with_state
from test_cleanroom_open import ready  # noqa: F401
from test_cleanroom_stays_open import MARK, no_scope, steps, talk  # noqa: F401
from test_cleanroom_whose_program import MAY_END

from servertools import cardapart, typed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
SCRIPT = "/data/work/lab/transcript.txt"
FILM = f"cleanroom: c07 stays open: in use by python3 (812): {SCRIPT}: {AGAIN}"


def film(machine):
    """A program of a film's between two turns: no job of card's runs, and it holds its transcript open."""
    machine.program(812, "python3", SCRIPT, "0100001")


def without_a_group(machine):
    machine.write("proc/700/cgroup", "0::/user.slice\n")


def service(machine, health):
    machine.write("data/work/services/talk.conf", f"START=true\nSTOP=true\nHEALTH={health}\nMAINTAINER=us\n")


# M1: a service that has died, or that somebody else started

@WAITING
@pytest.mark.parametrize("scope", [True, False])
def test_a_service_on_cards_record_that_has_died_hinders_no_look(talk, capfd, steps, scope):  # noqa: F811
    if not scope:
        no_scope(talk)
    service(talk, "false")
    without_a_group(talk)
    with_state(talk, loaded={"talk": 1})
    film(talk)
    assert close(capfd, left=3) == ([], f"{FILM}\n") and "marked" not in steps


@WAITING
def test_with_scope_one_that_answers_and_runs_in_no_group_of_its_own_refuses_the_close_and_names_the_way(talk, capfd, steps):  # noqa: F811
    """Loaded before SCOPE was set, or started by somebody else. A refusal costs a line; a film that ended cannot be made good."""
    without_a_group(talk)
    film(talk)
    lines, err = close(capfd, left=3)
    assert lines == [] and "marked" not in steps
    assert err == f"{FILM}; if it is the card's service talk, which runs in no group of its own, close with --stop-now, which stops it\n"


def test_without_scope_it_goes_on_and_says_what_that_may_end(talk, capfd, steps):  # noqa: F811
    no_scope(talk)
    film(talk)
    assert close(capfd, left=3)[0][0] == MAY_END and "marked" in steps


# I1: a program that ends between the two looks

@WAITING
def test_a_program_that_has_ended_since_it_was_found_is_nobodys(talk, capfd):  # noqa: F811
    from servertools import cleanroomservices
    gone = (4711, "python3", SCRIPT, "/user.slice")
    ours = (4712, "python3", SCRIPT, "/user.slice/card-service-talk.scope")
    film(talk)
    there = (812, "python3", SCRIPT, "/user.slice")
    assert cleanroomservices.none_of_cards([gone, ours, there]) == [there]


# M3: where card is not asked

@WAITING
@pytest.mark.parametrize("how", ["no answer", "a wrong line in the settings", "no CARD"])
def test_where_card_is_not_asked_a_program_refuses_the_close_before_the_mark_all_the_same(private, capfd, monkeypatch, steps, how):  # noqa: F811
    if how == "no answer":
        def silent(*_args):
            raise cardapart.CardUnusable("card cannot be asked: it gave no answer")
        monkeypatch.setattr(cardapart, "jobs_of", silent)
    else:
        private.write("etc/cleanroom.conf", "NONSENSE\n" if how != "no CARD" else "")
    film(private)
    assert FILM in close(capfd, left=3)[1] and "marked" not in steps


# M5: an opening while the mark is there

CUT_OFF = f"a closing that was cut off: its leak check is not made: {typed.line('cleanroom', 'close')} makes it (expected none)"


@WAITING
@pytest.mark.parametrize("args", [("open", "c07"), ("open", "c07", "--dry-run"), ("backup", "c07", "c08", "--dry-run")])
def test_no_drive_is_opened_while_the_mark_of_a_closing_is_there(ready, capfd, args):  # noqa: F811
    """`open` wrote /run/miao/opened anew, from which moment the leak check counts: what the first session left on the machine's disks was never told."""
    ready.write("run/miao/opened", "c07\n")
    ready.write(MARK, "c07\n1 x\n")
    capfd.readouterr()
    assert cleanroom(*args) == 3
    assert any(line.endswith(f"NOT OK: {CUT_OFF}") for line in capfd.readouterr().out.splitlines())
    assert ready.read("run/miao/opened") == "c07\n" and ready.read(MARK) == "c07\n1 x\n"


def test_with_no_mark_nothing_is_said_of_it(box, capfd):  # noqa: F811
    left, lines = look(capfd)
    assert left == 0 and not any("cut off" in line for line in lines)
