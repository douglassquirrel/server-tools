"""Tier 2: which programs are a service of card's, for a plain `cleanroom close` (gardener's M1 of its reading of 27cd707, 26 December 2026). A program of a service's is stopped with it, any other refuses the close before anything is marked. tmux puts what it starts into a group of its own,
so ComfyUI, loaded by card, counted as somebody's program and the close was refused each time. The groups are as the server Ning showed them. Stand-ins as in test_cleanroom_close.py."""
import pytest
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_close import AGAIN, close, private  # noqa: F401
from test_cleanroom_open import ready  # noqa: F401
from test_cleanroom_stays_open import no_scope, steps, talk  # noqa: F401

APP = "user.slice/user-999.slice/user@999.service/app.slice"
PANE = f"{APP}/tmux-spawn-af995048-82a9-4100-9ef2-5d5698e644f6.scope"
MODEL = "/data/work/comfyui/main.py"
REFUSED = f"cleanroom: c07 stays open: in use by python (53761): {MODEL}: {AGAIN}\n"
MAY_END = ("programs that look for this closing may end their own work now, even if the drive stays open: what belongs to the card's service talk cannot be told from other programs, "
           "as it runs in no group of its own (card.conf has no SCOPE, or had none when it was loaded)")


def child_of(machine, number, parent):
    machine.write(f"proc/{number}/status", f"Name:\tx\nPPid:\t{parent}\n")


def pane(machine, parent):
    """What tmux started, in the group that tmux gave it."""
    machine.program(53761, "python", MODEL, "0100000", PANE)
    child_of(machine, 53761, parent)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_a_services_tmux_started_is_the_services(talk, capfd, steps):  # noqa: F811
    """700 is the tmux server, in the service's scope; the service is stopped, and the stand-in's program goes on after it."""
    pane(talk, 700)
    err = close(capfd, left=3)[1]
    assert "marked" in steps and "(the card's service talk was stopped" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_so_is_what_that_started_in_its_turn(talk, capfd, steps):  # noqa: F811
    talk.program(702, "sh", "/dev/null", "0100000", PANE)
    child_of(talk, 702, 700)
    pane(talk, 702)
    close(capfd, left=3)
    assert "marked" in steps


@pytest.mark.parametrize("parent", [1, 53761, 9999], ids=["none", "itself", "one that has ended"])
def test_what_somebody_elses_tmux_started_refuses_the_close(talk, capfd, steps, parent):  # noqa: F811
    pane(talk, parent)
    assert close(capfd, left=3) == ([], REFUSED) and "marked" not in steps


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_service_that_was_loaded_before_scope_was_set_is_stopped_first_and_what_that_may_end_is_said(talk, capfd, steps):  # noqa: F811
    """card.conf has SCOPE now, and nothing runs in a group of the service's: nobody can tell its programs from others."""
    talk.write("proc/700/cgroup", "0::/user.slice\n")
    pane(talk, 1)
    lines, err = close(capfd, left=3)
    assert lines[0] == MAY_END and "marked" in steps and "(the card's service talk was stopped" in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_is_said_where_card_conf_has_no_scope_too(talk, capfd):  # noqa: F811
    no_scope(talk)
    pane(talk, 1)
    assert close(capfd, left=3)[0][0] == MAY_END


def test_where_no_program_has_the_drive_open_nothing_is_said_of_it(talk, capfd):  # noqa: F811
    no_scope(talk)
    assert MAY_END not in close(capfd)[0]
