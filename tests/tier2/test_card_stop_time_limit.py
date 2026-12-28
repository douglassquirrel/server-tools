"""Tier 2: for how long SHUTDOWN and SHUTDOWN_CANCEL of card.conf may run at most, as they run under card's lock (gardener's I2 of 25 December 2026; PLAN.md, Settled 278). Whom they run as: test_card_becomes_the_owner.py."""
import errno
import os
import time

import pytest
from conftest import START, other_job, read_state, write_state
from test_card_stop_told import card, planned, shutdown  # noqa: F401  (shutdown is a fixture)

from servertools import cardstate


def stop_command():
    from servertools import cardstopcommand
    return cardstopcommand


def new_conf(folder, *lines):
    (folder / "card.conf").write_text("\n".join(("OWNER=ana", "GRACE=5s", *lines)) + "\n", encoding="utf-8")


NOT_KNOWN = "so it is not known whether the server stops: it counts as asked"


def test_a_shutdown_that_does_not_end_is_ended_and_counts_as_asked(clock, folder, stand_in_process, tmp_path, capsys, monkeypatch):
    """It may have worked: asked again each minute, each `shutdown -h +10` would put the one before it off, and the server would go down under whoever came after the plan's end."""
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    new_conf(folder, f"SHUTDOWN=/bin/sh -c 'echo asked >> \"{tmp_path}/asked\"; exec sleep 20'")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    card(clock, folder, "release")
    assert time.monotonic() - before < 10
    plan = read_state(folder)["stop_after"]
    assert plan["shutdown_at"] == START and "failed" not in plan
    assert f"card: the server is being stopped, as planned after job 5: SHUTDOWN did not end within 0.3 seconds, {NOT_KNOWN}\n" in capsys.readouterr().err
    clock.sleep(60)
    card(clock, folder, "release")
    assert (tmp_path / "asked").read_text(encoding="utf-8") == "asked\n"


@pytest.fixture
def roots_sudo(monkeypatch):
    """What an account may not end: a sudo is root's."""
    def refused(_group, _signal):
        raise PermissionError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    monkeypatch.setattr(stop_command(), "ENDS_WITHIN", 0.2)
    monkeypatch.setattr(os, "killpg", refused)


def test_a_shutdown_that_cannot_be_ended_is_left_and_the_change_is_noted(clock, folder, stand_in_process, capsys, roots_sudo):
    new_conf(folder, "SHUTDOWN=/bin/sleep 4")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    assert card(clock, folder, "release") == 0
    assert time.monotonic() - before < 3
    assert read_state(folder)["stop_after"]["shutdown_at"] == START and read_state(folder)["jobs"] == []
    assert f"SHUTDOWN did not end within 0.3 seconds, and could not be ended, {NOT_KNOWN}\n" in capsys.readouterr().err


def test_a_shutdown_cancel_that_cannot_be_ended_is_said(clock, folder, stand_in_process, capsys, roots_sudo):
    new_conf(folder, "SHUTDOWN=/usr/bin/true", "SHUTDOWN_CANCEL=/bin/sleep 4")
    planned(clock, folder, stand_in_process)
    card(clock, folder, "release")
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err.startswith("card: SHUTDOWN_CANCEL failed (did not end within 0.3 seconds, and could not be ended): the server may still stop, and the plan stays")


# The helper lives in the unit of whatever it was started from, unless it gets a scope of its own

@pytest.mark.parametrize(("cgroup", "unit"), [
    ("0::/system.slice/server-job-lab-plans.service\n", "server-job-lab-plans.service"),
    ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/server-job-lab-plans.service\n", "server-job-lab-plans.service"),
    ("0::/user.slice/user-0.slice/session-3.scope\n", None), ("", None)])
def test_the_unit_that_card_was_started_from_is_known(tmp_path, cgroup, unit):
    from servertools import cardstopafter
    (tmp_path / "cgroup").write_text(cgroup, encoding="utf-8")
    assert cardstopafter.ends_with_unit(tmp_path / "cgroup") == unit
    assert cardstopafter.ends_with_unit(tmp_path / "none") is None


def test_a_stop_planned_from_inside_a_service_says_that_its_helper_ends_with_it(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):  # noqa: F811
    from servertools import cardstopafter
    monkeypatch.setattr(cardstopafter, "ends_with_unit", lambda: "lab-page.service", raising=False)
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert card(clock, folder, "stop-after", "5", "--who", "lab") == 0
    assert capsys.readouterr().out.splitlines()[1] == (
        "card: The helper that looks for the stop ends with lab-page.service, from which this was typed: after that the stop comes only when somebody uses card. Plan it from outside "
        "that job, or put SCOPE=user in card.conf.")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_a_stop_planned_from_inside_a_run_of_server_job_is_refused_as_it_might_never_come(clock, folder, shutdown, stand_in_process, capsys, monkeypatch, more):  # noqa: F811
    """The stop waits for the run's end, and the run takes the helper that looks for the stop with it."""
    from servertools import cardstopafter
    monkeypatch.setattr(cardstopafter, "ends_with_unit", lambda: "server-job-lab-plans.service")
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert card(clock, folder, "stop-after", "5", "--who", "lab", *more) == 121
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", (
        "card: no stop is planned from inside a run of server-job (server-job-lab-plans.service): it would wait for the run's end, and the helper that looks for it ends with the run. Plan it from outside that run, "
        "or put SCOPE=user in card.conf\n"))
    assert not read_state(folder).get("stop_after")


def test_a_helper_with_a_scope_of_its_own_ends_with_no_job(clock, folder, shutdown, stand_in_process, capsys, monkeypatch):  # noqa: F811
    from servertools import cardstopafter
    monkeypatch.setattr(cardstopafter, "ends_with_unit", lambda: "server-job-lab-plans.service", raising=False)
    monkeypatch.setattr(cardstopafter, "own_scope", lambda conf: ["systemd-run", "--scope"])
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    card(clock, folder, "stop-after", "5", "--who", "lab")
    assert len(capsys.readouterr().out.splitlines()) == 1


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
