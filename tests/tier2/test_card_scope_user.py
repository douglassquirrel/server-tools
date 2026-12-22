"""Tier 2: card.conf's SCOPE=user: each service's START runs in a scope of the user manager of the account card runs as (22 December 2026; qiang's mail
of 06:59Z, Squirrel: "Do both").

Why: a service started by a card job inside a `server-job` unit stays in that unit's control group and is killed with it when the unit ends: q27-fp8-shared
died at 02:02:50Z with the film that had started it. SCOPE=yes would give it a scope of its own, but only root may start one, and card runs as miao. Tried on
a Lima machine (kept-scripts/try-user-scope-survives-unit.sh): `systemd-run --user --scope` as a lingering miao puts the process under user@UID.service,
and it outlives the unit that started it. Nothing else changes: SCOPE=yes, no, or no line are as they were (test_card_service_scope.py).

card runs `systemd-run --user --scope --quiet --collect --unit=card-service-NAME -- START...` with XDG_RUNTIME_DIR=/run/user/UID in its environment (the
folder is found by cardload.user_runtime_dir(uid), so that tests can name one). When that folder is not there (linger is off, or the machine has just
restarted) the job is refused plainly, before anything is started. systemd-run is a stand-in (tests/stubs/userscope): it records the environment variable and its
arguments, and runs what follows its `--`."""
# ruff: noqa: F811  (fixtures imported from other test files are used as arguments)
import json
import os

import pytest
from conftest import STUBS
from test_card_service_scope import calls, marks, memory, on_record, set_scope  # noqa: F401  (fixtures and helpers)
from test_card_start_needs_sum import install, start_used, started

from servertools import card, cardload

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def scope_log(tmp_path, monkeypatch):
    log = tmp_path / "systemd-run calls"
    monkeypatch.setenv("CARD_TEST_SYSTEMD_RUN_LOG", str(log))
    monkeypatch.setenv("PATH", f"{STUBS / 'userscope'}:{os.environ['PATH']}")
    return log


@pytest.fixture
def manager(tmp_path, monkeypatch):
    """The user manager's runtime folder exists: where card is told to look for it."""
    path = tmp_path / "run user 1001"
    path.mkdir()
    monkeypatch.setattr(cardload, "user_runtime_dir", lambda uid: str(path), raising=False)
    return path


def as_user(monkeypatch, uid=1001, name="miao"):
    monkeypatch.setattr(cardload, "running_user", lambda: (uid, name))


# card.conf's SCOPE

@WAITING
def test_scope_user_is_read():
    assert card.parse_conf("OWNER=ana\nSCOPE=user\n")["SCOPE"] == "user"


def test_scope_yes_and_no_are_read_as_before():
    assert card.parse_conf("OWNER=ana\nSCOPE=yes\n")["SCOPE"] is True
    assert card.parse_conf("OWNER=ana\nSCOPE=no\n")["SCOPE"] is False


# START in a scope of the user manager

@WAITING
def test_each_start_runs_in_a_user_scope_with_the_managers_runtime_folder(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert started(marks) == ["alpha"]
    [call] = calls(scope_log)
    assert call[0] == f"XDG_RUNTIME_DIR={manager}"
    assert call[1:7] == ["--user", "--scope", "--quiet", "--collect", "--unit=card-service-alpha", "--"]
    assert call[7:9] == ["sh", "-c"]


@WAITING
def test_card_as_root_with_scope_user_uses_the_user_manager_too(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch, 0, "root")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    [call] = calls(scope_log)
    assert call[1:3] == ["--user", "--scope"]


@WAITING
def test_the_runtime_folder_is_asked_for_by_the_uid_card_runs_as(clock, folder, marks, memory, scope_log, tmp_path, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch, 4242, "miao")
    asked = []
    path = tmp_path / "somewhere"
    path.mkdir()

    def runtime(uid):
        asked.append(uid)
        return str(path)
    monkeypatch.setattr(cardload, "user_runtime_dir", runtime, raising=False)
    start_used(clock, folder, ["alpha"])
    assert asked and set(asked) == {4242}
    assert calls(scope_log)[0][0] == f"XDG_RUNTIME_DIR={path}"


@WAITING
def test_card_as_a_user_who_is_not_root_is_not_refused_with_scope_user(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]


@WAITING
def test_linger_is_not_turned_on_by_card_with_scope_user(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch)
    asked = []
    monkeypatch.setattr(cardload, "_ensure_linger", lambda job_id: asked.append(job_id))
    start_used(clock, folder, ["alpha"])
    assert asked == []


# When the user manager is not there

NO_MANAGER = ("card: job 5: SCOPE=user in card.conf cannot start alpha: miao's user manager is not running ({path} is missing): "
              "turn linger on for miao as root (loginctl enable-linger miao), or take SCOPE out of card.conf: the job is not run.")


@WAITING
def test_with_no_user_manager_the_job_is_refused_plainly_before_anything_is_started(clock, folder, marks, memory, scope_log, tmp_path, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch)
    missing = tmp_path / "no such run user"
    monkeypatch.setattr(cardload, "user_runtime_dir", lambda uid: str(missing), raising=False)
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert (caught.value.code, caught.value.message) == (130, NO_MANAGER.format(path=missing))
    assert started(marks) == [] and calls(scope_log) == []
    assert "alpha" not in json.loads((folder / "state.json").read_text(encoding="utf-8")).get("loaded", {})


@WAITING
def test_the_refusal_names_the_account_card_runs_as(clock, folder, marks, memory, scope_log, tmp_path, monkeypatch):
    install(folder, marks, {"beta": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch, 501, "claude-test")
    missing = tmp_path / "gone"
    monkeypatch.setattr(cardload, "user_runtime_dir", lambda uid: str(missing), raising=False)
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["beta"])
    assert caught.value.message == NO_MANAGER.format(path=missing).replace("alpha", "beta").replace("miao", "claude-test")


@WAITING
def test_a_service_that_already_answers_needs_no_user_manager(clock, folder, marks, memory, scope_log, tmp_path, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    (marks / "alpha.up").touch()
    set_scope(folder, "user")
    as_user(monkeypatch)
    monkeypatch.setattr(cardload, "user_runtime_dir", lambda uid: str(tmp_path / "gone"), raising=False)
    assert start_used(clock, folder, ["alpha"]) == []
    assert calls(scope_log) == []


# What does not change

def test_with_scope_no_or_no_line_nothing_goes_through_the_user_manager(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G", "beta": "38G"})
    as_user(monkeypatch)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    set_scope(folder, "no")
    (marks / "alpha.up").unlink()
    assert start_used(clock, folder, ["beta"]) == ["beta"]
    assert calls(scope_log) == []


@WAITING
def test_a_stop_is_not_run_in_a_scope(clock, folder, marks, memory, scope_log, manager, monkeypatch):
    install(folder, marks, {"alpha": "38G", "beta": "38G"})
    set_scope(folder, "user")
    as_user(monkeypatch)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    on_record(folder, "alpha")
    job = {"id": 6, "who": "model-manager-tools", "uses": ["beta"], "keeps": []}
    assert cardload.stop_unused(card.Folder(str(folder)), job, clock) == ["alpha"]
    assert not (marks / "alpha.up").exists()
    assert len(calls(scope_log)) == 1               # the start only
