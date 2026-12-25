"""Tier 2: vmiao-server says what is on the card, in state and in the stop dialog (Settled 56)."""
import json

import pytest
from conftest import NEW_ADDRESS, OLD_ADDRESS, RFC_SEED, START, no_line, remove_setting, with_card

from servertools import awsserver

BUSY = json.dumps({"reservation": {"who": "ana", "until": START + 3600},
                   "running": {"id": 7, "who": "film-director", "state": "running"},
                   "waiting": [{"id": 8, "who": "model-bench"}, {"id": 9, "who": "film"}],
                   "ended": [], "reservations_waiting": [], "memory": None})
IDLE = json.dumps({"reservation": None, "running": None, "waiting": [], "reservations_waiting": [], "memory": None,
                   "ended": [{"id": 6, "who": "film", "ended": START - 1500}]})
STATE = "aws: running at 203.0.113.7 since 2027-01-15T06:00Z (2 h 0 min, about 13.88 EUR at 6.94 EUR an hour)\n"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def test_state_says_what_runs_waits_and_holds_the_card(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == STATE + (
        "card: job 7 running for film-director; 2 waiting; reserved for ana until 09:00Z\n")
    assert (aws_site.test_dir / "calls" / "card").read_bytes().split(b"\0")[:-1] == [
        b"--dir", b"/srv/card queue", b"status", b"--json"]
    [call] = [c.split(b"\0") for c in aws_site.ssh_log.read_bytes().split(b"\036")[:-1]]
    assert b"root@203.0.113.7" in call and b"StrictHostKeyChecking=yes" in call


def test_state_says_since_when_the_card_has_been_idle(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == STATE + "card: idle since 2027-01-15T07:35Z (25 min)\n"


def test_state_json_gives_the_card(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out)["card"] == {
        "running": None, "waiting": 0, "reserved": None, "idle_since": "2027-01-15T07:35:00Z", "idle_minutes": 25}


def test_state_refuses_a_server_without_a_card_line(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "card")
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state", "--json") == 170
    assert capfd.readouterr().err == no_line("vmiao-server", aws_site.settings, "card", server="aws")
    assert aws_site.calls("aws") == []


def test_a_card_that_cannot_be_reached_is_said_and_state_still_succeeds(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    fails = aws_site.root / "ssh fails"
    fails.write_text("1")
    monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(fails))
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == STATE + "card: could not be asked (cannot reach the server: ssh exit 255)\n"


def test_a_card_that_fails_or_answers_oddly_is_said(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, "card: no such folder\n", exit=120, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith("card: could not be asked (card status exit 120)\n")
    (aws_site.test_dir / "answers" / "card.exit").write_text("0")
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith(
        "card: could not be asked (card's answer is not in the form vmiao-server knows)\n")


def test_card_is_not_asked_at_an_address_the_settings_do_not_have(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    aws_site.describe(("running", NEW_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith(
        "card: could not be asked (the settings do not have the server's address yet: vmiao-server start brings them "
        "up to it)\n")
    assert not aws_site.ssh_log.exists()


def test_card_is_not_asked_when_the_server_is_not_running(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    aws_site.describe("stopped")
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == "aws: stopped\n"
    assert not aws_site.ssh_log.exists()


def test_the_stop_dialog_says_what_a_stop_would_cut_off(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1] == (
        "Stop virtual Miao aws? It has been running 2 h 0 min, about 13.88 EUR so far. On the card: job 7 running "
        "for film-director; 2 waiting; reserved for ana until 09:00Z. A stop cuts that off.")
    assert capfd.readouterr().out == (
        "card: job 7 running for film-director; 2 waiting; reserved for ana until 09:00Z\n"
        "asked AWS to stop aws\naws: stopped\n")
    assert "aws stop: card: job 7 running for film-director; 2 waiting; reserved for ana until 09:00Z\n" in (
        aws_site.log_text())


def test_the_stop_dialog_says_the_card_is_idle(aws_site, clock, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1].endswith(" The card has been idle since 07:35Z (25 min).")


def test_a_card_that_cannot_be_asked_does_not_stop_a_stop(aws_site, clock, monkeypatch):
    with_card(aws_site, "", exit=1, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1].endswith(" What is on the card could not be asked.")
    assert "stop-instances" in aws_site.aws_verbs()


def test_a_stop_by_code_prints_the_card_line_first(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    code = awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)
    assert aws_server(clock, "stop", "--code", code) == 0
    assert capfd.readouterr().out.startswith("card: job 7 running for film-director; 2 waiting; ")


# Several jobs at once on the card, by consent (gardener's Request 41)

SHARED = json.dumps({"reservation": None, "running": {"id": 7, "who": "film-director"}, "running_beside": [{"id": 8, "who": "bench"}, {"id": 9, "who": "film"}],
                     "waiting": [], "ended": [], "reservations_waiting": [], "memory": None})
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
def test_state_and_the_stop_dialog_name_every_job_that_runs(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, SHARED, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    jobs = "job 7 running for film-director; job 8 running for bench; job 9 running for film"
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1].endswith(f" On the card: {jobs}. A stop cuts that off.")
    assert capfd.readouterr().out.startswith(f"card: {jobs}\n")


@WAITING
def test_state_json_gives_the_others_only_when_several_run(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, SHARED, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state", "--json") == 0
    card = json.loads(capfd.readouterr().out)["card"]
    assert (card["running"], card["running_beside"]) == ({"id": 7, "who": "film-director"}, [{"id": 8, "who": "bench"}, {"id": 9, "who": "film"}])
