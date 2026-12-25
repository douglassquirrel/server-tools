"""Tier 2: vmiao-server allow-stop (an OK given ahead for one stop) and stop --unattended, which uses it up."""
import json

import pytest
from conftest import OLD_ADDRESS, RFC_SEED, START, with_card

from servertools import awsserver

IDLE = json.dumps({"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [],
                   "memory": None})
BUSY = json.dumps({"reservation": None, "running": {"id": 7, "who": "film"}, "waiting": [], "ended": [],
                   "reservations_waiting": [], "memory": None})


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def code_now():
    return awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)


def ok_file(site):
    return site.log / "aws-server-stop-allowed.json"


def allow(site, clock, *args):
    site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "allow-stop", *args) == 0


# allow-stop

def test_allow_stop_asks_in_a_dialog_and_keeps_a_signed_ok(aws_site, clock, capfd):
    allow(aws_site, clock, "--reason", "night queue")
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        "Allow virtual Miao aws to be stopped once, without asking, until 20:00Z? (night queue)", "Allow"]
    kept = json.loads(ok_file(aws_site).read_text())
    assert {key: kept[key] for key in ("server", "given", "until", "reason", "how")} == {
        "server": "aws", "given": START, "until": START + 12 * 3600, "reason": "night queue", "how": "dialog"}
    assert awsserver.check_allowance(ok_file(aws_site).read_text(), awsserver.read_seed(RFC_SEED), "aws", START)
    assert capfd.readouterr().out == "aws: one stop allowed without asking, until 2027-01-15T20:00Z\n"
    assert aws_site.aws_verbs() == []
    log = aws_site.log_text()
    assert "aws allow-stop: the dialog's answer: Allow\n" in log
    assert "aws allow-stop: one stop allowed without asking, until 2027-01-15T20:00Z (night queue)\n" in log


def test_allow_stop_by_the_phones_code_opens_no_dialog(aws_site, clock, capfd):
    assert aws_server(clock, "allow-stop", "--within", "90m", "--code", code_now()) == 0
    assert aws_site.calls("osascript") == []
    assert json.loads(ok_file(aws_site).read_text())["how"] == "code"
    assert capfd.readouterr().out == "aws: one stop allowed without asking, until 2027-01-15T09:30Z\n"


def test_allow_stop_cancelled_keeps_no_ok(aws_site, clock):
    aws_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert aws_server(clock, "allow-stop") == 173
    assert not ok_file(aws_site).exists()


def test_allow_stop_needs_the_seed_before_it_asks(aws_site, clock, capfd, monkeypatch):
    monkeypatch.delenv("TOTP_SEED")
    aws_site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "allow-stop") == 172
    assert "TOTP_SEED is not set" in capfd.readouterr().err
    assert aws_site.calls("osascript") == []


@pytest.mark.parametrize("window", ["25h", "0m", "1d"])
def test_allow_stop_refuses_a_window_over_a_day(aws_site, clock, capfd, window):
    assert aws_server(clock, "allow-stop", "--within", window) == 2
    assert "is not a time up to 24 hours" in capfd.readouterr().err


def test_a_new_ok_replaces_one_not_used_and_says_so(aws_site, clock, capfd):
    allow(aws_site, clock, "--within", "1h")
    clock.sleep(60)
    allow(aws_site, clock, "--within", "2h")
    assert json.loads(ok_file(aws_site).read_text())["until"] == START + 60 + 7200
    assert "aws allow-stop: replaced the OK given ahead until 2027-01-15T09:00Z, not used\n" in aws_site.log_text()


# stop --unattended

def running_then_stopped(site):
    site.describe(("running", OLD_ADDRESS), "stopped")
    site.answer("stop-instances", 1)


def test_an_unattended_stop_uses_the_ok_given_ahead(aws_site, clock, capfd):
    allow(aws_site, clock, "--reason", "night queue")
    clock.sleep(3600)
    running_then_stopped(aws_site)
    capfd.readouterr()
    assert aws_server(clock, "stop", "--unattended") == 0
    assert capfd.readouterr().out == (
        "card: idle since 2027-01-15T06:00Z (3 h 0 min)\n"
        "using the OK given ahead (dialog, until 2027-01-15T20:00Z: night queue)\nasked AWS to stop aws\n"
        "aws: stopped\n")
    assert len(aws_site.calls("osascript")) == 1   # only allow-stop's
    assert "stop-instances" in aws_site.aws_verbs()
    assert not ok_file(aws_site).exists()
    assert (aws_site.log / "aws-server-stop-allowed.json.used").exists()
    assert "aws stop: used the OK given ahead (dialog, until 2027-01-15T20:00Z: night queue)\n" in aws_site.log_text()


def test_one_ok_never_covers_two_stops(aws_site, clock, capfd):
    allow(aws_site, clock)
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop", "--unattended") == 0
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 173
    assert capfd.readouterr().err.endswith(
        "vmiao-server: not approved: no OK has been given ahead for an unattended stop of aws (vmiao-server allow-stop "
        "gives one); nothing was done\n")
    assert aws_site.aws_verbs().count("stop-instances") == 1


def test_an_unattended_stop_without_an_ok_is_refused(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 173
    assert "no OK has been given ahead" in capfd.readouterr().err
    assert aws_site.calls("osascript") == [] and "stop-instances" not in aws_site.aws_verbs()


def test_an_ok_past_its_time_is_refused_and_recorded(aws_site, clock, capfd):
    allow(aws_site, clock, "--within", "1h")
    clock.sleep(3600)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 173
    assert capfd.readouterr().err.endswith(
        "vmiao-server: not approved: the OK given ahead cannot be used: past its time, 2027-01-15T09:00Z; nothing was "
        "done\n")
    assert "aws stop: the OK given ahead was refused: past its time, 2027-01-15T09:00Z\n" in aws_site.log_text()
    assert "stop-instances" not in aws_site.aws_verbs()


def test_an_ok_edited_by_hand_is_refused(aws_site, clock, capfd):
    allow(aws_site, clock, "--within", "1h")
    kept = json.loads(ok_file(aws_site).read_text())
    kept["until"] += 86400
    ok_file(aws_site).write_text(json.dumps(kept))
    clock.sleep(7200)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 173
    assert "cannot be used: not signed by vmiao-server" in capfd.readouterr().err


def test_an_unattended_stop_needs_the_seed(aws_site, clock, capfd, monkeypatch):
    allow(aws_site, clock)
    monkeypatch.delenv("TOTP_SEED")
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 172
    assert ok_file(aws_site).exists()


def test_an_unattended_stop_refuses_while_card_has_work_and_keeps_the_ok(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY, monkeypatch=monkeypatch)
    allow(aws_site, clock)
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop", "--unattended") == 181
    assert capfd.readouterr().err.endswith(
        "vmiao-server: an unattended stop would cut off work on the card (job 7 running for film): not stopped; the OK "
        "given ahead is kept\n")
    assert ok_file(aws_site).exists() and "stop-instances" not in aws_site.aws_verbs()


def test_an_unattended_stop_refuses_when_card_cannot_be_asked(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, "", exit=1, monkeypatch=monkeypatch)
    allow(aws_site, clock)
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop", "--unattended") == 181
    assert "cannot tell what is on the card (card status exit 1)" in capfd.readouterr().err
    assert ok_file(aws_site).exists()


def test_an_unattended_stop_goes_ahead_on_an_idle_card(aws_site, clock, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    allow(aws_site, clock)
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop", "--unattended") == 0
    assert "stop-instances" in aws_site.aws_verbs()


def test_an_unattended_stop_of_a_stopped_server_keeps_the_ok(aws_site, clock, capfd):
    allow(aws_site, clock)
    aws_site.describe("stopped")
    assert aws_server(clock, "stop", "--unattended") == 0
    assert capfd.readouterr().out.endswith("aws: stopped (nothing to do)\n")
    assert ok_file(aws_site).exists()


def test_an_unattended_dry_run_checks_the_ok_without_using_it(aws_site, clock, capfd):
    allow(aws_site, clock)
    aws_site.describe(("running", OLD_ADDRESS))
    aws_site.aws_fails("stop-instances", 1, "DryRunOperation", "Request would have succeeded.")
    capfd.readouterr()
    assert aws_server(clock, "stop", "--unattended", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "card: idle since 2027-01-15T06:00Z (2 h 0 min)\n"
        "dry run: the OK given ahead would be used (dialog, until 2027-01-15T20:00Z)\n"
        "dry run: AWS says it would stop aws; nothing was stopped\n")
    assert ok_file(aws_site).exists()


def test_unattended_and_a_code_together_are_bad_arguments(aws_site, clock):
    assert aws_server(clock, "stop", "--unattended", "--code", "123456") == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unattended_stop_with_no_card_line_in_the_settings_is_refused_and_keeps_the_ok(aws_site, clock, capfd):
    text = aws_site.settings.read_text(encoding="utf-8")
    allow(aws_site, clock)
    aws_site.settings.write_text("".join(line for line in text.splitlines(True) if not line.startswith("card = ")), encoding="utf-8")
    running_then_stopped(aws_site)
    capfd.readouterr()
    assert aws_server(clock, "stop", "--unattended") == 181
    assert capfd.readouterr().err == ("vmiao-server: an unattended stop cannot tell what is on the card (the settings have no card line for aws): not stopped; the OK given ahead is kept\n")
    assert ok_file(aws_site).exists() and "stop-instances" not in aws_site.aws_verbs()
