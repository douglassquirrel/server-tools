"""Tier 2: vmiao-server stop, with the OK for that one stop; never terminate."""
import pytest
from conftest import OLD_ADDRESS, RFC_SEED, START

from servertools import awsserver


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def running_then_stopped(site):
    site.describe(("running", OLD_ADDRESS), ("stopping", None), "stopped")
    site.answer("stop-instances", 1, out='{"StoppingInstances": []}\n')


def test_stops_a_running_server_on_the_dialogs_stop(aws_site, clock, capfd):
    running_then_stopped(aws_site)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "stop") == 0
    assert capfd.readouterr().out == "card: idle since 2027-01-15T06:00Z (2 h 0 min)\nasked AWS to stop aws\naws: stopped\n"
    assert aws_site.aws_verbs() == ["describe-instances", "stop-instances", "describe-instances", "describe-instances"]
    assert aws_site.calls("aws")[1] == ["ec2", "stop-instances", "--region", "eu-north-1", "--instance-ids",
                                        "i-0123456789abcdef0", "--output", "json", "--no-cli-pager"]
    assert (aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()) == (settings, known)
    log = aws_site.log_text()
    for line in ("aws stop: the server is running\n", "aws stop: the dialog's answer: Stop\n",
                 "aws stop: asked AWS to stop it: done\n", "aws stop: stopped\n"):
        assert line in log


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_stop_dialog_says_how_long_it_has_run_and_what_it_has_cost(aws_site, clock):
    running_then_stopped(aws_site)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    aws_server(clock, "stop")
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        ("Stop virtual Miao aws? It has been running 2 h 0 min, about 13.88 EUR so far. The card has been idle since "
         "06:00Z (2 h 0 min)."), "Stop"]


def test_cancel_stops_nothing(aws_site, clock, capfd):
    running_then_stopped(aws_site)
    aws_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert aws_server(clock, "stop") == 173
    assert aws_site.aws_verbs() == ["describe-instances"]


def test_a_start_answer_does_not_stop(aws_site, clock):
    running_then_stopped(aws_site)
    aws_site.dialog(out="button returned:Start, gave up:false\n")
    assert aws_server(clock, "stop") == 173
    assert "stop-instances" not in aws_site.aws_verbs()


def test_stops_on_the_phones_code(aws_site, clock):
    running_then_stopped(aws_site)
    code = awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)
    assert aws_server(clock, "stop", "--code", code) == 0
    assert aws_site.calls("osascript") == []
    assert "stop-instances" in aws_site.aws_verbs()


def test_a_stopped_server_needs_nothing(aws_site, clock, capfd):
    aws_site.describe("stopped")
    assert aws_server(clock, "stop") == 0
    assert capfd.readouterr().out == "aws: stopped (nothing to do)\n"
    assert aws_site.calls("osascript") == [] and aws_site.aws_verbs() == ["describe-instances"]


def test_a_stopping_server_is_waited_for_without_an_ok(aws_site, clock, capfd):
    aws_site.describe("stopping", "stopping", "stopped")
    assert aws_server(clock, "stop") == 0
    assert aws_site.calls("osascript") == []
    assert "stop-instances" not in aws_site.aws_verbs()
    assert capfd.readouterr().out == "aws: stopped\n"


@pytest.mark.parametrize("state, words", [
    ("pending", "vmiao-server: aws is pending (starting): it cannot be stopped now: stop it once it runs\n"),
    ("terminated", "vmiao-server: aws is terminated: it cannot be stopped now; tell Squirrel\n"),
    ("shutting-down", "vmiao-server: aws is shutting-down: it cannot be stopped now; tell Squirrel\n"),
])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_to_stop_a_server_that_is_starting_or_gone(aws_site, clock, capfd, state, words):
    aws_site.describe(state)
    assert aws_server(clock, "stop") == 176
    assert capfd.readouterr().err == words
    assert aws_site.calls("osascript") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_when_it_has_not_stopped_in_ten_minutes(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS), "stopping")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 176
    assert capfd.readouterr().err == (
        "vmiao-server: aws is still stopping after 10 minutes: look with  vmiao-server state; it costs money until it "
        "has stopped\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_refused_stop_is_reported(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    aws_site.aws_fails("stop-instances", 1, "UnauthorizedOperation", "You are not authorized.")
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to stop the server (UnauthorizedOperation): You are not authorized.\n")


def test_a_dry_run_asks_aws_whether_it_would_and_stops_nothing(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    aws_site.aws_fails("stop-instances", 1, "DryRunOperation", "Request would have succeeded.")
    assert aws_server(clock, "stop", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "card: idle since 2027-01-15T06:00Z (2 h 0 min)\n"
        "dry run: no dialog opened (a real stop asks for the OK)\n"
        "dry run: AWS says it would stop aws; nothing was stopped\n")
    assert aws_site.calls("aws")[1][:2] == ["ec2", "stop-instances"] and aws_site.calls("aws")[1][-1] == "--dry-run"
    assert aws_site.calls("osascript") == []
