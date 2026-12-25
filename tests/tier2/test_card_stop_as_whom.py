"""Tier 2: whom SHUTDOWN and SHUTDOWN_CANCEL of card.conf run as, and for how long at most (gardener's M4 and I2 of 25 December 2026; PLAN.md, Settled 278). Root runs no line of a file that an account may write, as root: it runs it as that account."""
import os
import pwd
import subprocess
import time

import pytest
from conftest import START, end, other_job, read_state, write_state
from test_card_stop_told import calls, card, planned, shutdown  # noqa: F401  (shutdown is a fixture)

from servertools import cardstate

ME = pwd.getpwuid(os.getuid())


def stop_command():
    from servertools import cardstopcommand
    return cardstopcommand


def new_conf(folder, *lines):
    (folder / "card.conf").write_text("\n".join(("OWNER=ana", "GRACE=5s", *lines)) + "\n", encoding="utf-8")


@pytest.fixture
def as_root(monkeypatch):
    """This process is root to card; card's folder is the test user's, as it is an account's on a server. What SHUTDOWN would have been started as is kept, and it is started as the test user."""
    started, start = [], subprocess.Popen

    def popen(words, **more):
        started.append({key: more.pop(key) for key in ("user", "group", "extra_groups", "cwd", "env") if key in more})
        return start(words, **more)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    return started


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_root_runs_an_accounts_shutdown_as_that_account(clock, folder, shutdown, stand_in_process, capsys, as_root):  # noqa: F811
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    as_root.clear()
    assert card(clock, folder, "stop-after", "5", "--who", "lab") == 0
    assert capsys.readouterr().out.splitlines()[1] == (
        f"card: SHUTDOWN will run as {ME.pw_name}, whose card.conf this is, not as root: that account must be allowed to stop the server (such as SHUTDOWN=sudo -n shutdown -h +10, and a "
        "sudo rule for it).")
    end(stand_in_process)
    card(clock, folder, "release")
    card(clock, folder, "cancel-stop")
    assert calls(shutdown) == ["stop shutdown -h +10", "stop cancel"]
    for given in as_root:
        assert (given["user"], given["group"], given["cwd"]) == (ME.pw_uid, ME.pw_gid, "/")
        assert set(given["extra_groups"]) == set(os.getgrouplist(ME.pw_name, ME.pw_gid))
        assert (given["env"]["HOME"], given["env"]["USER"], given["env"]["LOGNAME"]) == (ME.pw_dir, ME.pw_name, ME.pw_name)
    assert len(as_root) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_by_root_says_whom_it_would_run_as(clock, folder, shutdown, stand_in_process, capsys, as_root):  # noqa: F811
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert card(clock, folder, "stop-after", "5", "--who", "lab", "--dry-run") == 0
    assert f"card: SHUTDOWN will run as {ME.pw_name}, whose card.conf this is, not as root" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_root_runs_its_own_shutdown_as_itself(clock, folder, shutdown, stand_in_process, capsys, as_root, monkeypatch):  # noqa: F811
    monkeypatch.setattr(stop_command(), "not_roots", lambda paths: None)
    planned(clock, folder, stand_in_process)
    assert "SHUTDOWN will run as" not in capsys.readouterr().out
    as_root.clear()
    card(clock, folder, "release")
    assert calls(shutdown) == ["stop shutdown -h +10"] and as_root == [{}]


def test_an_account_runs_its_own_shutdown_as_itself(clock, folder, shutdown, stand_in_process, capsys, as_root, monkeypatch):  # noqa: F811
    monkeypatch.setattr(os, "geteuid", os.getuid)
    planned(clock, folder, stand_in_process)
    assert "SHUTDOWN will run as" not in capsys.readouterr().out
    as_root.clear()
    card(clock, folder, "release")
    assert calls(shutdown) == ["stop shutdown -h +10"] and as_root == [{}]


@pytest.fixture
def roots_file_in_an_accounts_folder(monkeypatch):
    """card.conf is root's, and the folder that it lies in an account's, who could put another in its place: nobody can say whose SHUTDOWN it is."""
    monkeypatch.setattr(stop_command(), "owner_of", lambda path: 0)


WHY = ("card.conf is root's, but another account could change it or put another in its place ({says}), so SHUTDOWN is not run from it: give the file to the account that the queue is "
       "of, or make the file and its folder root's alone")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_after_refuses_a_file_of_roots_that_another_could_change(clock, folder, shutdown, stand_in_process, capsys, as_root, roots_file_in_an_accounts_folder):  # noqa: F811
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    for more in ([], ["--dry-run"]):
        assert card(clock, folder, "stop-after", "5", "--who", "lab", *more) == 134
        err = capsys.readouterr().err
        assert err.startswith(f"card: {WHY.split('{')[0]}{folder}: {ME.pw_name} ") and err.endswith(f"{WHY.split('}')[1]}. No stop is planned.\n")
    assert read_state(folder).get("stop_after") is None and calls(shutdown) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_is_due_is_not_asked_from_a_file_of_roots_that_another_could_change(clock, folder, shutdown, stand_in_process, capsys, as_root, monkeypatch):  # noqa: F811
    planned(clock, folder, stand_in_process)
    monkeypatch.setattr(stop_command(), "owner_of", lambda path: 0)   # changed since the plan was made
    card(clock, folder, "release")
    assert calls(shutdown) == [] and "another account could change it" in read_state(folder)["stop_after"]["failed"]["why"]


# for how long at most: it runs under card's lock

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_shutdown_that_does_not_end_is_ended_and_has_failed(clock, folder, stand_in_process, capsys, monkeypatch):
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    new_conf(folder, "SHUTDOWN=/bin/sleep 20")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    card(clock, folder, "release")
    assert time.monotonic() - before < 10
    assert read_state(folder)["stop_after"]["failed"]["why"] == "SHUTDOWN did not end within 0.3 seconds, so it is not known whether the server stops"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_shutdown_that_leaves_a_program_behind_does_not_hold_card(clock, folder, stand_in_process, capsys):
    new_conf(folder, "SHUTDOWN=/bin/sh -c 'sleep 8 & echo on its way'")
    planned(clock, folder, stand_in_process)
    before = time.monotonic()
    card(clock, folder, "release")
    assert time.monotonic() - before < 6
    assert "as planned after job 5: on its way\n" in capsys.readouterr().err and read_state(folder)["stop_after"]["shutdown_at"] == START


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_words_of_shutdown_that_are_no_text_do_not_end_the_helper(clock, folder, stand_in_process, capsys):
    new_conf(folder, "SHUTDOWN=/usr/bin/printf 'caf\\351\\n'")
    planned(clock, folder, stand_in_process)
    assert card(clock, folder, "look-for-stop", "--until", str(START + 3600)) == 0
    assert read_state(folder)["stop_after"]["shutdown_at"] == START + 60
    assert "caf\ufffd" in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_shutdown_cancel_that_does_not_end_keeps_the_plan(clock, folder, stand_in_process, capsys, monkeypatch):
    monkeypatch.setattr(stop_command(), "LIMIT", 0.3)
    new_conf(folder, "SHUTDOWN=/usr/bin/true", "SHUTDOWN_CANCEL=/bin/sleep 20")
    planned(clock, folder, stand_in_process)
    with cardstate.Folder(folder).changing(clock.now()):
        pass
    capsys.readouterr()
    assert card(clock, folder, "cancel-stop") == 126
    assert capsys.readouterr().err.startswith("card: SHUTDOWN_CANCEL failed (did not end within 0.3 seconds): the server may still stop, and the plan stays")
