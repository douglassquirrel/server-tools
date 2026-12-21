"""Tier 2: card's services in systemd scopes of their own, and the NEEDS sum counting only services that answer (Miao
tasks 85a and 85b; model-manager-tools' Request 05, Settled 123; PLAN.md "card: services in scopes of their own").

On 14 December 2026 two shared services died with the unit of the program whose `card run` had started them, and card's
record still listed one of them as loaded. With `SCOPE=yes` in card.conf, card runs each service's START as
`systemd-run --scope --quiet --collect --unit=card-service-NAME -- START...`, so nothing but its STOP ends it; and the
NEEDS sum counts another service only when its HEALTH answers, not because it is on card's record.

The services are those of test_card_start_needs_sum.py. systemd-run is a stand-in (tests/stubs/scope, on PATH only here):
it records its arguments and runs what follows its `--`."""
import json
import os
import shlex
import shutil

import pytest
from conftest import START, STUBS
from test_card_start_needs_sum import install, loaded, start_used, started

from servertools import card, cardload


@pytest.fixture
def scope_log(tmp_path, monkeypatch):
    log = tmp_path / "systemd-run calls"
    monkeypatch.setenv("CARD_TEST_SYSTEMD_RUN_LOG", str(log))
    monkeypatch.setenv("PATH", f"{STUBS / 'scope'}:{os.environ['PATH']}")
    return log


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def memory(tmp_path, folder):
    path = tmp_path / "memory now"
    path.write_text("1000 MiB, 97887 MiB\n", encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=cat {shlex.quote(str(path))}\n")
    return path


def calls(log):
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


def set_scope(folder, value):
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SCOPE={value}\n")


def on_record(folder, *names):
    """card's record says these services are loaded (since an hour ago, by job 1)."""
    path = folder / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state["loaded"] = {name: {"since": START - 3600, "job": 1} for name in names}
    path.write_text(json.dumps(state), encoding="utf-8")


# card.conf's SCOPE

def test_scope_yes_and_no_are_read():
    assert card.parse_conf("OWNER=ana\nSCOPE=yes\n")["SCOPE"] is True
    assert card.parse_conf("OWNER=ana\nSCOPE=no\n")["SCOPE"] is False


def test_with_no_scope_line_there_is_no_scope_setting():
    assert "SCOPE" not in card.parse_conf("OWNER=ana\n")


def test_any_other_scope_is_refused_naming_its_line():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("OWNER=ana\nSCOPE=maybe\n")
    assert caught.value.message == "card: card.conf line 2: SCOPE: 'maybe' is not yes or no"


# START in a scope of its own

def test_with_scope_yes_each_start_runs_in_a_scope_of_its_own(clock, folder, marks, memory, scope_log):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert started(marks) == ["alpha"]
    [call] = calls(scope_log)
    assert call[:5] == ["--scope", "--quiet", "--collect", "--unit=card-service-alpha", "--"]
    assert call[5:7] == ["sh", "-c"]


def test_without_a_scope_line_start_runs_as_before(clock, folder, marks, memory, scope_log):
    install(folder, marks, {"alpha": "38G"})
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert started(marks) == ["alpha"]
    assert calls(scope_log) == []


def test_with_scope_no_start_runs_as_before(clock, folder, marks, memory, scope_log):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "no")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(scope_log) == []


def test_a_scope_that_cannot_be_made_is_a_start_that_failed(clock, folder, marks, memory, tmp_path, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    # Only the programs the invented services use, linked in one folder, so systemd-run is found nowhere: on Ubuntu
    # /bin is /usr/bin and holds the real one (found by the check on aws, 14 December 2026).
    programs = tmp_path / "some programs"
    programs.mkdir()
    for program in ("sh", "cat", "test", "touch", "rm"):
        (programs / program).symlink_to(shutil.which(program))
    monkeypatch.setenv("PATH", str(programs))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert caught.value.code == 130
    assert "alpha's START could not be started" in caught.value.message
    assert started(marks) == []


# The NEEDS sum counts what answers

def test_a_service_on_the_record_whose_health_does_not_answer_is_not_counted(clock, folder, marks, memory, scope_log):
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    on_record(folder, "alpha")            # on the record, but not answering: it died unseen
    assert start_used(clock, folder, ["beta"]) == ["beta"]
    assert started(marks) == ["beta"]


def test_a_service_that_answers_is_counted_whether_on_the_record_or_not(clock, folder, marks, memory, scope_log):
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    loaded(marks, "alpha")                # answering, though card's record does not list it
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["beta"], keeps=["alpha"])
    assert caught.value.code == 130
    assert started(marks) == []


# A card that is not root (qiang's Request 22, the survey; Settled 191): systemd lets only root start a scope (polkit refuses it), so with SCOPE=yes a service's
# START failed with only "START failed (exit 1)", after card had also turned linger on. It is now refused plainly, before anything is done. Waiting for Miao (task 164).

waiting_for_miao = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")
NOT_ROOT = ("card: job 5: SCOPE=yes in card.conf cannot start alpha: card runs as miao, not root, and systemd lets only root start a scope: "
            "take SCOPE out of card.conf: the job is not run.")


@waiting_for_miao
def test_scope_yes_with_a_card_that_is_not_root_is_refused_plainly(clock, folder, marks, memory, scope_log, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert (caught.value.code, caught.value.message) == (130, NOT_ROOT)
    assert started(marks) == [] and calls(scope_log) == []
    assert "alpha" not in json.loads((folder / "state.json").read_text(encoding="utf-8")).get("loaded", {})


@waiting_for_miao
def test_the_refusal_names_the_user_and_the_service(clock, folder, marks, memory, scope_log, monkeypatch):
    install(folder, marks, {"beta": "38G"})
    set_scope(folder, "yes")
    monkeypatch.setattr(cardload, "running_user", lambda: (501, "claude-test"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["beta"])
    assert caught.value.message == NOT_ROOT.replace("alpha", "beta").replace("runs as miao", "runs as claude-test")


@waiting_for_miao
def test_linger_is_not_turned_on_for_a_start_that_is_refused(clock, folder, marks, memory, scope_log, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    asked = []
    monkeypatch.setattr(cardload, "_ensure_linger", lambda job_id: asked.append(job_id))
    with pytest.raises(card.CardError):
        start_used(clock, folder, ["alpha"])
    assert asked == []


@waiting_for_miao
def test_scope_yes_with_root_starts_in_a_scope_as_before(clock, folder, marks, memory, scope_log, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    monkeypatch.setattr(cardload, "running_user", lambda: (0, "root"))
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert len(calls(scope_log)) == 1


@waiting_for_miao
def test_no_scope_line_and_a_card_that_is_not_root_starts_as_before(clock, folder, marks, memory, scope_log, monkeypatch):
    install(folder, marks, {"alpha": "38G"})
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(scope_log) == []
