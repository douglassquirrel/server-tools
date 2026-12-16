"""Tier 2: vmiao-server start, and the OK it needs for that one start (a dialog, or a code from the phone)."""
import os
import stat

import pytest
from conftest import KNOWN_KEY, NEW_ADDRESS, OLD_ADDRESS, RFC_SEED, START

from servertools import awsserver

KEYSCAN = f"# {NEW_ADDRESS}:22 SSH-2.0-OpenSSH_9.6\n{NEW_ADDRESS} {' '.join(KNOWN_KEY)}\n"
DIALOG_TEXT = "Start virtual Miao aws? It costs about 6.94 EUR an hour while it runs."


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def code_now(offset_steps=0):
    return awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30 + offset_steps)


def stopped_then_started(site):
    site.describe("stopped", "pending", ("running", NEW_ADDRESS))
    site.answer("start-instances", 1, out='{"StartingInstances": []}\n')
    site.keyscan(KEYSCAN)


def unchanged(site, settings, known_hosts):
    return site.settings.read_bytes() == settings and site.known_hosts.read_bytes() == known_hosts


# The OK by dialog

def test_starts_a_stopped_server_on_the_dialogs_start_and_writes_its_new_address(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.dialog()
    settings_before = aws_site.settings.read_text()
    assert aws_server(clock, "start") == 0
    out = capfd.readouterr().out
    assert out.startswith(
        "asked AWS to start aws\n"
        f"aws is running at {NEW_ADDRESS}\n"
        f"the host key at {NEW_ADDRESS} is the one known for aws\n"
        f"added the host key line for {NEW_ADDRESS} to {aws_site.known_hosts}\n"
        f"wrote the address {NEW_ADDRESS} into {aws_site.settings}\n"
        f"aws: running at {NEW_ADDRESS} since ")
    assert aws_site.aws_verbs() == ["describe-instances", "start-instances", "describe-instances",
                                    "describe-instances"]
    assert aws_site.calls("aws")[1] == ["ec2", "start-instances", "--region", "eu-north-1", "--instance-ids",
                                        "i-0123456789abcdef0", "--output", "json", "--no-cli-pager"]
    assert aws_site.settings.read_text() == settings_before.replace(f"address = {OLD_ADDRESS}",
                                                                    f"address = {NEW_ADDRESS}")
    assert aws_site.known_hosts.read_text() == (f"{OLD_ADDRESS} {' '.join(KNOWN_KEY)}\n"
                                                f"{NEW_ADDRESS} {' '.join(KNOWN_KEY)}\n")
    assert aws_site.calls("ssh-keyscan") == [["-T", "8", "-p", "22", NEW_ADDRESS]]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_names_the_action_and_the_cost_and_passes_its_words_as_data(aws_site, clock):
    stopped_then_started(aws_site)
    aws_site.dialog()
    aws_server(clock, "start")
    [call] = aws_site.calls("osascript")
    script, given = call[:call.index("--")], call[call.index("--") + 1:]
    assert given == [DIALOG_TEXT, "Start"]
    assert script[0::2] == ["-e"] * (len(script) // 2)
    assert not any("aws" in part or "EUR" in part for part in script)
    assert 'default button "Cancel"' in " ".join(script) and "giving up after 300" in " ".join(script)


def test_records_the_asking_the_answer_and_each_aws_call(aws_site, clock):
    stopped_then_started(aws_site)
    aws_site.dialog()
    aws_server(clock, "start")
    log = aws_site.log_text()
    assert (aws_site.log / "aws-server-2027-01-15.log").exists()
    assert log.startswith(f"2027-01-15T08:00:00Z aws start: run from {aws_site.project}\n")
    for line in ("aws start: the server is stopped\n",
                 "aws start: asked for the OK in a dialog\n",
                 "aws start: the dialog's answer: Start\n",
                 "aws start: asked AWS to start it: done\n",
                 f"aws start: running at {NEW_ADDRESS}\n",
                 f"aws start: the host key at {NEW_ADDRESS} is the one known\n",
                 f"aws start: added the host key line for {NEW_ADDRESS} to {aws_site.known_hosts}\n",
                 f"aws start: wrote the address {NEW_ADDRESS} into {aws_site.settings}\n"):
        assert line in log
    assert "AKIDEXAMPLE" not in log and "not-a-real-secret" not in log


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cancel_starts_nothing_and_is_recorded(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.dialog(out="", exit=1, err="0:12: execution error: User cancelled. (-128)\n")
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start") == 173
    assert capfd.readouterr().err == "vmiao-server: not approved: the dialog was cancelled; nothing was done\n"
    assert aws_site.aws_verbs() == ["describe-instances"]
    assert unchanged(aws_site, settings, known)
    assert "aws start: the dialog's answer: Cancel\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dialog_that_gives_up_starts_nothing(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.dialog(out="button returned:, gave up:true\n")
    assert aws_server(clock, "start") == 173
    assert capfd.readouterr().err == (
        "vmiao-server: not approved: nobody answered the dialog in 5 minutes; nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]
    assert "aws start: the dialog's answer: none (it gave up)\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dialog_that_cannot_be_shown_starts_nothing_and_says_to_give_a_code(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.dialog(out="", exit=1, err="execution error: No user interaction allowed. (-1713)\n")
    assert aws_server(clock, "start") == 173
    assert capfd.readouterr().err == (
        "vmiao-server: not approved: the dialog could not be shown (execution error: No user interaction allowed. "
        "(-1713)): give --code with the code the phone shows; nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


@pytest.mark.parametrize("out", ["button returned:Cancel, gave up:false\n", "something else\n", ""])
def test_any_answer_but_start_starts_nothing(aws_site, clock, out):
    stopped_then_started(aws_site)
    aws_site.dialog(out=out)
    assert aws_server(clock, "start") == 173
    assert aws_site.aws_verbs() == ["describe-instances"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_asks_nothing_when_the_record_cannot_be_written(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.dialog()
    aws_site.log.write_text("a file where the log folder should be\n")
    assert aws_server(clock, "start") == 179
    assert capfd.readouterr().err.startswith(f"vmiao-server: the record {aws_site.log / 'aws-server-2027-01-15.log'} "
                                             "cannot be written (")
    assert aws_site.calls("osascript") == []
    assert aws_site.aws_verbs() == []


# The OK by a code from the phone

def test_starts_on_the_phones_current_code_without_a_dialog(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    assert aws_server(clock, "start", "--code", code_now()) == 0
    assert aws_site.calls("osascript") == []
    assert "start-instances" in aws_site.aws_verbs()
    assert (aws_site.log / "aws-server-last-code").read_text() == f"{int(START) // 30}\n"
    log = aws_site.log_text()
    assert "aws start: asked for the OK by a code from the phone\n" in log
    assert "aws start: the code was taken\n" in log
    assert code_now() not in log


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_never_takes_a_code_twice(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    code = code_now()
    assert aws_server(clock, "start", "--code", code) == 0
    aws_site.describe("stopped")
    assert aws_server(clock, "start", "--code", code) == 173
    assert capfd.readouterr().err.endswith(
        "vmiao-server: that code has been taken already: send the next one the phone shows; nothing was done\n")
    assert aws_site.aws_verbs().count("start-instances") == 1
    assert "aws start: the code was refused: taken already\n" in aws_site.log_text()


def test_a_wrong_code_starts_nothing(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    assert aws_server(clock, "start", "--code", code_now(5)) == 173
    assert "is not the phone's current one" in capfd.readouterr().err
    assert aws_site.aws_verbs() == ["describe-instances"]
    assert not (aws_site.log / "aws-server-last-code").exists()
    assert "aws start: the code was refused: not the current one\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_code_needs_the_seed_in_the_environment(aws_site, clock, capfd, monkeypatch):
    stopped_then_started(aws_site)
    monkeypatch.delenv("TOTP_SEED")
    assert aws_server(clock, "start", "--code", code_now()) == 172
    assert capfd.readouterr().err == (
        "vmiao-server: TOTP_SEED is not set: run vmiao-server through its secret set, as  "
        "secrets run aws-example -- vmiao-server start\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_code_file_that_cannot_be_read_takes_no_code(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.log.mkdir()
    (aws_site.log / "aws-server-last-code").write_text("garbled\n")
    assert aws_server(clock, "start", "--code", code_now()) == 179
    assert capfd.readouterr().err == (
        f"vmiao-server: {aws_site.log / 'aws-server-last-code'} does not hold a step number: look at it, and remove it "
        "only if no code has been taken in the last two minutes; nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


# What a start does after the OK

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_host_key_that_is_not_the_known_one_and_writes_nothing(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.keyscan(f"{NEW_ADDRESS} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAnImpostor\n")
    aws_site.dialog()
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start") == 177
    assert capfd.readouterr().err == (
        f"vmiao-server: THE HOST KEY AT {NEW_ADDRESS} IS NOT THE ONE KNOWN FOR aws: do not connect to it, and tell "
        "Squirrel. The server is running (it costs money); nothing was written.\n")
    assert unchanged(aws_site, settings, known)
    assert f"aws start: THE HOST KEY AT {NEW_ADDRESS} IS NOT THE ONE KNOWN\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_when_the_started_server_does_not_answer_on_ssh(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.keyscan("")
    aws_site.dialog()
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start") == 178
    assert capfd.readouterr().err == (
        f"vmiao-server: aws is running at {NEW_ADDRESS} but does not answer on its ssh port after 20 tries: try "
        "vmiao-server start again in a few minutes (it asks no OK for a running server). It costs money while it "
        "runs; nothing was written.\n")
    assert len(aws_site.calls("ssh-keyscan")) == 20
    assert unchanged(aws_site, settings, known)


def test_waits_for_ssh_to_answer(aws_site, clock, capfd):
    stopped_then_started(aws_site)
    aws_site.keyscan("", "# only a comment\n", KEYSCAN)
    aws_site.dialog()
    assert aws_server(clock, "start") == 0
    assert len(aws_site.calls("ssh-keyscan")) == 3


def test_keeps_the_settings_files_mode_and_other_lines(aws_site, clock):
    stopped_then_started(aws_site)
    aws_site.dialog()
    os.chmod(aws_site.settings, 0o640)
    aws_server(clock, "start")
    assert stat.S_IMODE(os.stat(aws_site.settings).st_mode) == 0o640
    assert sorted(path.name for path in aws_site.project.iterdir()) == [
        "aws-server-state-aws.json", "keys", "known_hosts", "server log", "servers.conf"]


def test_writes_through_a_linked_settings_file_to_the_real_one(aws_site, clock):
    stopped_then_started(aws_site)
    aws_site.dialog()
    real = aws_site.root / "shared" / "servers.conf"
    real.parent.mkdir()
    os.replace(aws_site.settings, real)
    aws_site.settings.symlink_to(real)   # its relative paths are read from the link's folder, the project's
    assert aws_server(clock, "start") == 0
    assert aws_site.settings.is_symlink()
    assert f"address = {NEW_ADDRESS}\n" in real.read_text()


def test_waits_for_aws_to_say_running_with_an_address(aws_site, clock, capfd):
    aws_site.describe("stopped", "pending", "pending", ("running", None), ("running", NEW_ADDRESS))
    aws_site.answer("start-instances", 1)
    aws_site.keyscan(KEYSCAN)
    aws_site.dialog()
    assert aws_server(clock, "start") == 0
    assert aws_site.aws_verbs().count("describe-instances") == 5
    assert clock.now() >= START + 24


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_gives_up_waiting_after_ten_minutes(aws_site, clock, capfd):
    aws_site.describe("stopped", "pending")
    aws_site.answer("start-instances", 1)
    aws_site.dialog()
    assert aws_server(clock, "start") == 176
    assert capfd.readouterr().err == (
        "vmiao-server: aws is still pending (starting) after 10 minutes: look with  vmiao-server state; it may cost "
        "money once it runs\n")
    assert START + 600 <= clock.now() < START + 620


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_that_goes_to_terminated_while_waiting_is_reported(aws_site, clock, capfd):
    aws_site.describe("stopped", "shutting-down")
    aws_site.answer("start-instances", 1)
    aws_site.dialog()
    assert aws_server(clock, "start") == 176
    assert capfd.readouterr().err == (
        "vmiao-server: aws is shutting-down, which was not expected: nothing further was done; tell Squirrel\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_refused_start_is_reported_in_aws_s_words(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "UnauthorizedOperation", "You are not authorized.")
    aws_site.dialog()
    assert aws_server(clock, "start") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to start the server (UnauthorizedOperation): You are not authorized.\n")
    assert "aws start: asked AWS to start it: refused (UnauthorizedOperation): You are not authorized.\n" in (
        aws_site.log_text())


# Capacity

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_without_capacity_and_no_retry_it_says_so(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "InsufficientInstanceCapacity", "Not enough m5.large capacity.")
    aws_site.dialog()
    assert aws_server(clock, "start") == 175
    assert capfd.readouterr().err == (
        "vmiao-server: AWS has no capacity for aws now (Not enough m5.large capacity.): try again later, or give "
        "--retry-minutes N to keep asking every 3 minutes\n")
    assert aws_site.aws_verbs().count("start-instances") == 1


def test_retries_every_three_minutes_while_aws_has_no_capacity_with_one_ok(aws_site, clock, capfd):
    aws_site.describe("stopped", ("running", NEW_ADDRESS))
    for number in (1, 2):
        aws_site.aws_fails("start-instances", number, "InsufficientInstanceCapacity", "Not enough capacity.")
    aws_site.answer("start-instances", 3)
    aws_site.keyscan(KEYSCAN)
    aws_site.dialog()
    assert aws_server(clock, "start", "--retry-minutes", "10") == 0
    assert aws_site.aws_verbs().count("start-instances") == 3
    assert len(aws_site.calls("osascript")) == 1
    assert clock.now() >= START + 360
    assert capfd.readouterr().out.startswith(
        "08:00Z AWS has no capacity for aws yet: asking again in 3 minutes\n"
        "08:03Z AWS has no capacity for aws yet: asking again in 3 minutes\n"
        "asked AWS to start aws\n")


def test_retries_too_when_aws_says_how_often_it_retried(aws_site, clock, capfd):
    aws_site.describe("stopped", ("running", NEW_ADDRESS))
    aws_site.answer("start-instances", 1, exit=254, err=(
        "\naws: [ERROR]: An error occurred (InsufficientInstanceCapacity) when calling the StartInstances operation "
        "(reached max retries: 2): Insufficient capacity.\n"))
    aws_site.answer("start-instances", 2)
    aws_site.keyscan(KEYSCAN)
    aws_site.dialog()
    assert aws_server(clock, "start", "--retry-minutes", "10") == 0
    assert aws_site.aws_verbs().count("start-instances") == 2
    assert capfd.readouterr().out.startswith("08:00Z AWS has no capacity for aws yet: asking again in 3 minutes\n")


def test_stops_retrying_when_the_minutes_are_up(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "InsufficientInstanceCapacity", "Not enough capacity.")
    aws_site.dialog()
    assert aws_server(clock, "start", "--retry-minutes", "7") == 175
    assert aws_site.aws_verbs().count("start-instances") == 3   # at 0, 3 and 6 minutes
    assert "AWS has no capacity for aws now" in capfd.readouterr().err


# Other states

def test_a_running_server_needs_no_ok_and_its_settings_catch_up(aws_site, clock, capfd):
    aws_site.describe(("running", NEW_ADDRESS))
    aws_site.keyscan(KEYSCAN)
    assert aws_server(clock, "start") == 0
    assert aws_site.calls("osascript") == []
    assert "start-instances" not in aws_site.aws_verbs()
    assert f"address = {NEW_ADDRESS}\n" in aws_site.settings.read_text()
    assert capfd.readouterr().out.startswith(f"aws is running at {NEW_ADDRESS}\n")


def test_a_running_server_at_the_known_address_changes_nothing(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start") == 0
    assert aws_site.calls("ssh-keyscan") == [] and aws_site.calls("osascript") == []
    assert unchanged(aws_site, settings, known)
    assert capfd.readouterr().out == (
        f"aws is running at {OLD_ADDRESS}\nthe settings already have that address\n"
        f"aws: running at {OLD_ADDRESS} since 2027-01-15T06:00Z (2 h 0 min, about 13.88 EUR at 6.94 EUR an hour)\n")


def test_a_pending_server_is_waited_for_without_an_ok(aws_site, clock):
    aws_site.describe("pending", ("running", NEW_ADDRESS))
    aws_site.keyscan(KEYSCAN)
    assert aws_server(clock, "start") == 0
    assert aws_site.calls("osascript") == []
    assert "start-instances" not in aws_site.aws_verbs()


@pytest.mark.parametrize("state", ["stopping", "terminated", "shutting-down"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_to_start_a_server_that_is_stopping_or_gone(aws_site, clock, capfd, state):
    aws_site.describe(state)
    assert aws_server(clock, "start") == 176
    assert capfd.readouterr().err == (
        f"vmiao-server: aws is {state}: it cannot be started now"
        + (": start it once it has stopped\n" if state == "stopping" else "; tell Squirrel\n"))
    assert aws_site.calls("osascript") == [] and aws_site.aws_verbs() == ["describe-instances"]


# --dry-run

def test_a_dry_run_asks_aws_whether_it_would_and_starts_nothing(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "DryRunOperation",
                       "Request would have succeeded, but DryRun flag is set.")
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "dry run: no dialog opened (a real start asks for the OK)\n"
        "dry run: AWS says it would start aws; nothing was started\n")
    assert aws_site.calls("aws")[1][-1] == "--dry-run"
    assert aws_site.calls("osascript") == []
    assert unchanged(aws_site, settings, known)
    assert "aws start: dry run: AWS says it would start it\n" in aws_site.log_text()


def test_a_dry_run_checks_and_takes_a_code(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "DryRunOperation", "Request would have succeeded.")
    assert aws_server(clock, "start", "--dry-run", "--code", code_now()) == 0
    assert capfd.readouterr().out == (
        "dry run: the code is the phone's current one\n"
        "dry run: AWS says it would start aws; nothing was started\n")
    assert (aws_site.log / "aws-server-last-code").read_text() == f"{int(START) // 30}\n"


def test_a_dry_run_with_a_wrong_code_is_refused(aws_site, clock):
    aws_site.describe("stopped")
    assert aws_server(clock, "start", "--dry-run", "--code", "000000") == 173
    assert aws_site.aws_verbs() == ["describe-instances"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_that_aws_would_refuse_says_so(aws_site, clock, capfd):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "UnauthorizedOperation", "You are not authorized.")
    assert aws_server(clock, "start", "--dry-run") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to start the server (UnauthorizedOperation): You are not authorized.\n")


def test_a_dry_run_of_a_running_server_writes_nothing(aws_site, clock, capfd):
    aws_site.describe(("running", NEW_ADDRESS))
    settings, known = aws_site.settings.read_bytes(), aws_site.known_hosts.read_bytes()
    assert aws_server(clock, "start", "--dry-run") == 0
    assert capfd.readouterr().out == (
        f"aws is running at {NEW_ADDRESS}\n"
        f"dry run: the settings would be brought up to the address {NEW_ADDRESS}, after checking its host key\n")
    assert unchanged(aws_site, settings, known)
    assert aws_site.calls("ssh-keyscan") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_seed_that_is_not_base32_is_refused_naming_the_settings_secret_set(aws_site, clock, capfd, monkeypatch):
    stopped_then_started(aws_site)
    monkeypatch.setenv("TOTP_SEED", "not a seed")
    assert aws_server(clock, "start", "--code", code_now()) == 172
    assert capfd.readouterr().err == (
        "vmiao-server: TOTP_SEED in the environment is not a base32 seed: put the seed shown when it was made into the "
        "secret set again with  secrets set aws-example TOTP_SEED\n")
    assert aws_site.aws_verbs() == ["describe-instances"]
