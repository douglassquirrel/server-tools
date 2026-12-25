"""Tier 2: vmiao-server stop-after JOB: the OK asked on the Mac, then card on the server told to plan the stop; and what the Mac tells of a plan (gardener's M3 and I1 of 25 December 2026; PLAN.md, Settled 278)."""
import json
import subprocess

import pytest
from conftest import NEW_ADDRESS, OLD_ADDRESS, RFC_SEED, START, no_line, remove_setting, with_card

from servertools import awsserver

PLANNED = "card: the server will stop after job 257 (film) ends and the card is empty, until 20:00Z.\n"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def card_args(site):
    path = site.test_dir / "calls" / "card"
    return path.read_bytes().decode("utf-8").split("\0")[:-1] if path.exists() else None


def with_status(site, **more):
    """What card status --json says before the OK is asked: job 257 runs, and nothing else, but for what is given; a None takes a key away."""
    answer = {"reservation": None, "running": {"id": 257, "who": "film"}, "waiting": [], "ended": [], "reservations_waiting": [], "memory": None, "holds": [], "stop_after": None,
              "stop_over": None, "stop_line": None, **more}
    (site.test_dir / "answers" / "card-status.out").write_text(json.dumps({key: value for key, value in answer.items() if value != "gone"}), encoding="utf-8")


def ready(site, monkeypatch, out=PLANNED, exit=0):
    with_card(site, out, exit=exit, monkeypatch=monkeypatch)
    with_status(site)
    site.describe(("running", OLD_ADDRESS))


def question(site):
    [call] = site.calls("osascript")
    return call[call.index("--") + 1]


HOLD = {"id": 1, "who": "film", "what": "the third film", "since": START, "until": START + 24 * 3600}
ASKED = "Let virtual Miao aws stop itself after job 257 ends and the card is empty, until 20:00Z?"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_names_a_hold_that_outlasts_the_plan_before_the_ok(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, holds=[HOLD])
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 0
    assert question(aws_site) == (f"{ASKED} It waits for the end of hold 1 (film, until 08:00Z on 16 January) too. Hold 1 ends after this plan's time: the server will not stop unless film "
                                  "ends it sooner.")
    assert "aws stop-after: said with the question: It waits for the end of hold 1 (film" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_names_a_reservation(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, reservation={"who": "ana", "until": START + 3600})
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 0
    assert question(aws_site) == f"{ASKED} It waits for the end of ana's reservation (until 09:00Z) too."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_says_that_an_older_card_forgets_a_stop_that_fails(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, stop_over="gone", stop_line="gone")
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 0
    assert question(aws_site) == f"{ASKED} The card there is of an older release: it does not try a stop again that fails, nor tell of it: look afterwards that the server has stopped."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_card_that_cannot_say_what_stands_is_named_in_the_dialog(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    (aws_site.test_dir / "answers" / "card-status.out").write_text("no JSON\n", encoding="utf-8")
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 0
    assert question(aws_site) == f"{ASKED} What it may have to wait for is not known: card's answer is not in the form vmiao-server knows."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("code", [1, 120, 127])
def test_an_end_that_is_none_of_cards_refusals_says_that_it_is_not_known(aws_site, clock, capfd, monkeypatch, code):
    """A fault after the plan was written ends so too: the plan stands."""
    ready(aws_site, monkeypatch, out="", exit=code)
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 180
    assert capfd.readouterr().err == (f"vmiao-server: card on the server ended with exit {code}, which is no refusal of the plan: it is not known whether the stop is planned: look with "
                                      "server-card status; server-card cancel-stop calls it off\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_c_while_card_plans_says_that_it_is_not_known(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    real = subprocess.run

    def ended_by_hand(argv, *args, **more):
        if argv[0] == "ssh" and " stop-after " in argv[-1]:
            raise KeyboardInterrupt
        return real(argv, *args, **more)
    monkeypatch.setattr(subprocess, "run", ended_by_hand)
    try:
        code = aws_server(clock, "stop-after", "257")
    except KeyboardInterrupt:            # it would end the whole run of the tests
        pytest.fail("Ctrl-C ends in a fault of its own")
    assert code == 180
    assert "did not answer (ended by Ctrl-C here): it is not known whether the stop is planned" in capfd.readouterr().err


# state and the dialog of stop: the Mac hears of a plan too, and of one that failed or did not come

FAILED = "Server stop: FAILED at 23:01Z (SHUTDOWN exit 1), after job 5 (lab): the server is still running. It is tried again until 06:43Z."


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_state_says_cards_own_line_about_a_planned_stop(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, stop_line=FAILED)
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.splitlines()[1:] == ["card: job 257 running for film", FAILED]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_state_as_json_has_the_line_too(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, stop_line=FAILED)
    assert aws_server(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out)["card"]["stop_line"] == FAILED


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_of_a_stop_by_hand_tells_of_the_plan(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    with_status(aws_site, stop_line=FAILED)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    assert question(aws_site).endswith(f"On the card: job 257 running for film. A stop cuts that off. {FAILED}")
    assert f"aws stop: {FAILED}\n" in aws_site.log_text()


def test_asks_the_ok_then_has_card_plan_the_stop(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 0
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        "Let virtual Miao aws stop itself after job 257 ends and the card is empty, until 20:00Z?", "Allow"]
    assert card_args(aws_site) == ["--dir", "/srv/card queue", "stop-after", "257", "--within", "720m", "--who",
                                   "project folder"]
    assert capfd.readouterr().out == PLANNED
    log = aws_site.log_text()
    assert "aws stop-after: the dialog's answer: Allow\n" in log
    assert "aws stop-after: card planned the stop after job 257, until 2027-01-15T20:00Z\n" in log
    assert "stop-instances" not in aws_site.aws_verbs()


def test_takes_the_window_and_the_phones_code(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    code = awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)
    assert aws_server(clock, "stop-after", "257", "--within", "90m", "--code", code) == 0
    assert aws_site.calls("osascript") == []
    assert card_args(aws_site)[4:6] == ["--within", "90m"]


def test_cancelled_tells_card_nothing(aws_site, clock, monkeypatch):
    ready(aws_site, monkeypatch)
    aws_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert aws_server(clock, "stop-after", "257") == 173
    assert card_args(aws_site) is None


def test_cards_refusal_is_passed_on(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch, out="card: job 257 has already ended: name a job that waits or runs\n", exit=121)
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 180
    captured = capfd.readouterr()
    assert captured.out == "card: job 257 has already ended: name a job that waits or runs\n"
    assert captured.err == "vmiao-server: card on the server refused the stop-after (exit 121): nothing is planned\n"
    assert "aws stop-after: card refused the stop-after (exit 121)\n" in aws_site.log_text()


def test_a_connection_that_failed_or_was_lost_says_that_it_is_not_known(aws_site, clock, capfd, monkeypatch):
    """ssh's 255 does not tell whether card was asked before the connection went."""
    ready(aws_site, monkeypatch)
    fails = aws_site.root / "ssh fails"
    fails.write_text("1")
    monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(fails))
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", " stop-after ")
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 180
    assert capfd.readouterr().err.endswith(
        "vmiao-server: card on the server did not answer (cannot reach the server: ssh exit 255): it is not known whether the stop is planned: look with server-card status; "
        "server-card cancel-stop calls it off\n")


@pytest.mark.parametrize("state", ["stopped", "pending", "stopping"])
def test_needs_a_running_server(aws_site, clock, capfd, monkeypatch, state):
    with_card(aws_site, PLANNED, monkeypatch=monkeypatch)
    aws_site.describe(state)
    assert aws_server(clock, "stop-after", "257") == 176
    assert capfd.readouterr().err.startswith(f"vmiao-server: aws is {state}")
    assert aws_site.calls("osascript") == [] and card_args(aws_site) is None


def test_needs_the_settings_to_have_the_servers_address(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, PLANNED, monkeypatch=monkeypatch)
    aws_site.describe(("running", NEW_ADDRESS))
    assert aws_server(clock, "stop-after", "257") == 176
    assert capfd.readouterr().err == (
        "vmiao-server: the settings do not have the server's address yet: vmiao-server start brings them up to it\n")


def test_needs_a_card_line(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "card")
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop-after", "257") == 170
    assert capfd.readouterr().err == no_line("vmiao-server", aws_site.settings, "card", server="aws")


def test_a_dry_run_asks_no_ok_and_has_card_say_what_it_would_do(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch, out="card: would stop the server after job 257 (film) ends and the card is empty, "
                                     "until 20:00Z, with: shutdown -h +10\n")
    assert aws_server(clock, "stop-after", "257", "--dry-run") == 0
    assert aws_site.calls("osascript") == []
    assert card_args(aws_site)[-1] == "--dry-run"
    assert capfd.readouterr().out == (
        "dry run: no dialog opened (a real stop-after asks for the OK)\n"
        "card: would stop the server after job 257 (film) ends and the card is empty, until 20:00Z, with: "
        "shutdown -h +10\n")


@pytest.mark.parametrize("args", [["stop-after"], ["stop-after", "x"], ["stop-after", "257", "--within", "25h"],
                                  ["stop-after", "257", "--unattended"]])
def test_refuses_bad_arguments(aws_site, clock, args):
    assert aws_server(clock, *args) == 2
