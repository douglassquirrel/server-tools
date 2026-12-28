"""Tier 2: `server-setup update` from the Mac restarts the server, so it stops at whatever that would cut off: a job, a `card hold`, a reservation, a run of `server-job`; it asks before the OK, and again before the restart (gardener's Request 116, points 5 and 9, and its point 6 of 28 December 2026).
The stand-in ssh answers each call in turn: 1 the read, 2 and 3 card and the runs, 4 the upgrade, 5 the read again, 6 and 7 card and the runs again, 8 the restart, 9 the poll, 10 the read when back."""
import json

import pytest
from test_server_update import (  # noqa: F401
    AFTER_UPGRADE,
    BACK,
    BEFORE,
    NEW,
    answers,
    dialog,
    dialog_calls,
    said,
    update,
)

from servertools import serverhold, servers, serverupdate

JOB = {"id": 7, "who": "film"}
HOLD = {"id": 2, "who": "film", "what": "a film", "since": 1.0, "until": 4e9}
WAIT = "wait for its end, or ask whose it is"


def card(running=None, waiting=(), reservation=None, holds=()):
    """What `card status --json` says."""
    return json.dumps({"running": running, "waiting": list(waiting), "reservation": reservation, "ended": [], "holds": list(holds), "stop_after": None, "stop_over": None, "stop_line": None})


IDLE = card()


@pytest.fixture
def server(site, answers, dialog, monkeypatch):  # noqa: F811
    """A whole update of a server on which nothing goes on. The hold's own calls are not among the numbers."""
    asked = []

    def hold(_settings, _server, _name, action, dry_run=False):
        asked.append(action)
        return 0
    monkeypatch.setattr(serverhold, "hold", hold)
    for number, out in ((1, BEFORE), (2, IDLE), (3, ""), (5, AFTER_UPGRADE), (6, IDLE), (7, ""), (9, f"{NEW}\n"), (10, BACK)):
        answers.call(number, out)
    answers.held = asked
    return answers


def told(line, code=0):
    return f"server-setup: gex: update: {line}\n"


def test_a_whole_update_asks_before_the_ok_and_before_the_restart(site, server, dialog, capfd):  # noqa: F811
    assert update(site) == 0
    calls = [call[-1] for call in site.ssh_calls()]
    assert len(calls) == 10
    assert [number for number, call in enumerate(calls, 1) if "status --json" in call] == [2, 6]
    assert [number for number, call in enumerate(calls, 1) if "server-job-" in call] == [3, 7]
    assert server.sent(8) == serverupdate.REBOOT
    assert dialog_calls(dialog)[0][-2] == "Update gex? 4 packages change, the hold is let go and put back, and the server reboots."


GOING_ON = [
    (card(running=JOB), "", "work on the card (job 7 running for film)"),
    (card(waiting=[JOB]), "", "work on the card (1 waiting)"),
    (card(reservation={"who": "film", "until": 4e9}), "", "work on the card (reserved "),
    (card(holds=[HOLD]), "", "work that is going on ("),
    (IDLE, "system.slice/server-job-film-render.service\n", "a run of server-job (film-render)"),
]


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("status, runs, words", GOING_ON)
def test_it_is_refused_before_anything_is_asked_or_changed(site, server, dialog, capfd, status, runs, words, dry_run):  # noqa: F811
    server.call(2, status)
    server.call(3, runs)
    assert update(site, dry_run) == 212
    out, err = capfd.readouterr()
    assert out == "" and err.startswith(told(f"the server restarts at its end, which would cut off {words}")[:-1]) and err.endswith(f": nothing was changed; {WAIT}\n")
    assert (len(site.ssh_calls()), dialog_calls(dialog), server.held) == (3, [], [])


@pytest.mark.parametrize("status, runs, words", GOING_ON)
def test_what_began_during_the_upgrade_is_not_cut_off(site, server, capfd, status, runs, words):
    server.call(6, status)
    server.call(7, runs)
    assert update(site) == 212
    err = capfd.readouterr().err
    assert err.startswith(told(f"upgraded, and the hold is on, but the server was not restarted: that would cut off {words}")[:-1])
    assert err.endswith(": restart it yourself once that has ended, then run server-setup check\n")
    assert len(site.ssh_calls()) == 7 and server.held == ["on"]


def test_a_run_is_seen_where_card_gives_no_answer(site, server, capfd):
    server.call(2, "", "card: broken\n", 1)
    server.call(3, "system.slice/server-job-film-render.service\n")
    assert update(site) == 212
    assert "would cut off a run of server-job (film-render): nothing was changed" in capfd.readouterr().err


@pytest.mark.parametrize("card_code, runs_code, words", [(1, 0, "what is on the card (card status there ended with exit 1)"), (0, 3, "whether a run of server-job goes")])
def test_what_cannot_be_told_is_said_in_the_dialog(site, server, dialog, capfd, card_code, runs_code, words):  # noqa: F811
    for number in (2, 6):
        server.call(number, IDLE, code=card_code)
        server.call(number + 1, code=runs_code)
    assert update(site) == 0          # the OK was given with those words, and nothing more is unknown at the restart
    assert dialog_calls(dialog)[0][-2] == f"Update gex? 4 packages change, the hold is let go and put back, and the server reboots. It cannot be told {words}: a restart would cut it off."


CARD_WORDS = "what is on the card (card status there ended with exit 1)"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_two_things_that_cannot_be_told_are_both_named(site, server, dialog, capfd):  # noqa: F811
    server.call(2, "", code=1)
    server.call(3, code=3)
    assert update(site) == 0          # less is unknown at the restart
    assert dialog_calls(dialog)[0][-2].endswith(f" It cannot be told {CARD_WORDS} and whether a run of server-job goes: a restart would cut it off.")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_does_one_hide_that_the_other_can_no_longer_be_told(site, server, capfd):
    for number in (2, 6):
        server.call(number, "", code=1)
    server.call(7, code=3)
    assert update(site) == 212
    assert "the server was not restarted: it cannot be told whether a run of server-job goes: " in capfd.readouterr().err


def test_a_dry_run_says_what_cannot_be_told(site, server, dialog, capfd):  # noqa: F811
    server.call(2, "", code=1)
    assert update(site, dry_run=True) == 0
    assert told("it cannot be told what is on the card (card status there ended with exit 1): a restart would cut it off") in capfd.readouterr().out


def test_what_can_no_longer_be_told_before_the_restart_keeps_the_server_up(site, server, capfd):
    """Nobody has said yes to that."""
    server.call(6, "", code=1)
    assert update(site) == 212
    assert capfd.readouterr().err == told("upgraded, and the hold is on, but the server was not restarted: it cannot be told what is on the card (card status there ended with exit 1): "
                                          "restart it yourself once that has ended, then run server-setup check")


def test_a_server_that_has_no_card_yet_is_updated(site, server, dialog):  # noqa: F811
    """As a fresh one is: the look for card's state says that none has ever worked there."""
    for number in (1, 2, 3):
        server.call(number, (BEFORE, "", "")[number - 1], code=(0, 127, 1)[number - 1], err=("", "", "ls: cannot access '/data/card-queue/state.json': No such file or directory\n")[number - 1])
    server.call(4, "system.slice/server-job-film-render.service\n")
    assert update(site) == 212
    assert "server-job-" in site.ssh_calls()[3][-1]


def test_a_server_whose_settings_have_no_card_line_is_asked_for_its_runs_alone(site, server, dialog, capfd):  # noqa: F811
    settings = servers.read_settings(site.settings, "server-setup")
    gex = {**servers.check_server(settings, "gex", "server-setup"), "card": None}
    server.call(2, "system.slice/server-job-film-render.service\n")
    assert serverupdate.update(settings, gex, "gex") == 212
    assert len(site.ssh_calls()) == 2


def test_with_nothing_to_update_nobody_is_asked(site, server):
    from test_server_update import read_answer
    server.call(1, read_answer(sim=(), kernel_now="7.0.0-1021-aws"))
    assert update(site) == 0 and len(site.ssh_calls()) == 1
    assert serverupdate.serverwork
