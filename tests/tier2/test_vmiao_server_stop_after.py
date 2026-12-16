"""Tier 2: vmiao-server stop-after JOB: the OK asked on the Mac, then card on the server told to plan the stop."""

import pytest
from conftest import NEW_ADDRESS, OLD_ADDRESS, RFC_SEED, START, no_line, remove_setting, with_card

from servertools import awsserver

PLANNED = "card: the server will stop after job 257 (film) ends and the card is empty, until 20:00Z.\n"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def card_args(site):
    path = site.test_dir / "calls" / "card"
    return path.read_bytes().decode("utf-8").split("\0")[:-1] if path.exists() else None


def ready(site, monkeypatch, out=PLANNED, exit=0):
    with_card(site, out, exit=exit, monkeypatch=monkeypatch)
    site.describe(("running", OLD_ADDRESS))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cards_refusal_is_passed_on(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch, out="card: job 257 has already ended: name a job that waits or runs\n", exit=121)
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 180
    captured = capfd.readouterr()
    assert captured.out == "card: job 257 has already ended: name a job that waits or runs\n"
    assert captured.err == "vmiao-server: card on the server refused the stop-after (exit 121): nothing is planned\n"
    assert "aws stop-after: card refused the stop-after (exit 121)\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_that_cannot_be_reached_plans_nothing(aws_site, clock, capfd, monkeypatch):
    ready(aws_site, monkeypatch)
    fails = aws_site.root / "ssh fails"
    fails.write_text("1")
    monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(fails))
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "stop-after", "257") == 180
    assert capfd.readouterr().err.endswith(
        "vmiao-server: card on the server could not be asked (cannot reach the server: ssh exit 255): nothing is "
        "planned\n")


@pytest.mark.parametrize("state", ["stopped", "pending", "stopping"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_needs_a_running_server(aws_site, clock, capfd, monkeypatch, state):
    with_card(aws_site, PLANNED, monkeypatch=monkeypatch)
    aws_site.describe(state)
    assert aws_server(clock, "stop-after", "257") == 176
    assert capfd.readouterr().err.startswith(f"vmiao-server: aws is {state}")
    assert aws_site.calls("osascript") == [] and card_args(aws_site) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_needs_the_settings_to_have_the_servers_address(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, PLANNED, monkeypatch=monkeypatch)
    aws_site.describe(("running", NEW_ADDRESS))
    assert aws_server(clock, "stop-after", "257") == 176
    assert capfd.readouterr().err == (
        "vmiao-server: the settings do not have the server's address yet: vmiao-server start brings them up to it\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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
