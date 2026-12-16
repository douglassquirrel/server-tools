"""Tier 2: vmiao-server state, and what every verb refuses before it asks AWS anything."""
import json

import pytest
from conftest import OLD_ADDRESS, STUBS

from servertools import awsserver

QUERY = "Reservations[0].Instances[0].{State:State.Name,PublicIpAddress:PublicIpAddress,LaunchTime:LaunchTime}"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def test_says_the_state_address_running_time_and_cost(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == (
        "aws: running at 203.0.113.7 since 2027-01-15T06:00Z (2 h 0 min, about 13.88 EUR at 6.94 EUR an hour)\n"
        "card: idle since 2027-01-15T06:00Z (2 h 0 min)\n")
    assert aws_site.calls("aws") == [[
        "ec2", "describe-instances", "--region", "eu-north-1", "--instance-ids", "i-0123456789abcdef0",
        "--output", "json", "--no-cli-pager", "--query", QUERY]]


def test_runs_aws_with_its_pager_off(aws_site, clock):
    aws_site.describe("stopped")
    aws_server(clock, "state")
    assert (aws_site.test_dir / "calls" / "aws.1.env").read_text() == "AWS_PAGER=\n"


def test_says_the_state_as_json(aws_site, clock, capfd):
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out) == {
        "server": "aws", "state": "running", "address": OLD_ADDRESS, "since": "2027-01-15T06:00:00Z", "minutes": 120,
        "cost": 13.88, "currency": "EUR", "card": {"running": None, "waiting": 0, "reserved": None,
                                                     "idle_since": "2027-01-15T06:00:00Z", "idle_minutes": 120}}


def test_says_a_stopped_server_is_stopped_and_writes_nothing_but_its_state_file(aws_site, clock, capfd):
    aws_site.describe("stopped")
    before = aws_site.settings.read_bytes()
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out == "aws: stopped\n"
    assert aws_site.settings.read_bytes() == before
    assert not aws_site.log.exists()


def test_names_the_server_from_the_only_one_or_from_server(aws_site, clock, capfd):
    aws_site.describe("stopped")
    assert aws_server(clock, "--server", "aws", "state") == 0
    assert aws_server(clock, "--settings", str(aws_site.settings), "state") == 0
    assert capfd.readouterr().out == "aws: stopped\naws: stopped\n"


@pytest.mark.parametrize("name", ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"])
@pytest.mark.parametrize("verb", ["state", "start", "stop"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_without_the_aws_key_in_the_environment_and_asks_nothing(aws_site, clock, capfd, monkeypatch, name,
                                                                          verb):
    monkeypatch.setenv(name, "")
    assert aws_server(clock, verb) == 172
    assert capfd.readouterr().err == (
        f"vmiao-server: {name} is not set: run vmiao-server through its secret set, as  "
        f"secrets run aws-example -- vmiao-server {verb}\n")
    assert aws_site.calls("aws") == [] and aws_site.calls("osascript") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_when_aws_is_not_installed(aws_site, clock, capfd, monkeypatch, tmp_path):
    (tmp_path / "empty").mkdir()
    monkeypatch.setenv("PATH", f"{tmp_path / 'empty'}:/bin")
    assert aws_server(clock, "state") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: the AWS command-line tool, aws, is not installed: install it with  brew install awscli\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_passes_on_aws_s_refusal_in_its_own_words(aws_site, clock, capfd):
    aws_site.aws_fails("describe-instances", 1, "UnauthorizedOperation", "You are not authorized to perform this "
                                                                         "operation.")
    assert aws_server(clock, "state") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to describe the server (UnauthorizedOperation): You are not authorized to perform "
        "this operation.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_when_aws_cannot_reach_aws(aws_site, clock, capfd):
    aws_site.answer("describe-instances", 1, exit=255, err="\nCould not connect to the endpoint URL: "
                                                           "\"https://ec2.eu-north-1.amazonaws.com/\"\n")
    assert aws_server(clock, "state") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to describe the server: Could not connect to the endpoint URL: "
        "\"https://ec2.eu-north-1.amazonaws.com/\"\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_answer_it_cannot_read(aws_site, clock, capfd):
    aws_site.answer("describe-instances", 1, out="<html>\n")
    assert aws_server(clock, "state") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS's answer about the server is not in the form vmiao-server knows: '<html>'\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_with_no_settings_file(aws_site, clock, capfd):
    aws_site.settings.unlink()
    assert aws_server(clock, "state") == 170
    assert capfd.readouterr().err.startswith(f"vmiao-server: there is no settings file {aws_site.settings}: ")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_server_with_no_aws_keys(aws_site, clock, capfd):
    text = aws_site.settings.read_text()
    aws_site.settings.write_text(text.replace("aws_instance = i-0123456789abcdef0\n", ""))
    assert aws_server(clock, "state") == 170
    assert capfd.readouterr().err == (
        f"vmiao-server: {aws_site.settings}: [server aws] has aws_region but no aws_instance: a server on AWS needs "
        "aws_instance, aws_region, aws_secret and hourly_cost\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_server_not_in_the_settings(aws_site, clock, capfd):
    assert aws_server(clock, "--server", "gex", "state") == 171
    assert capfd.readouterr().err == "vmiao-server: there is no server 'gex' in the settings file: it has aws\n"
    assert aws_site.calls("aws") == []


def test_refuses_a_server_not_in_known_hosts(aws_site, clock, capfd):
    aws_site.known_hosts.write_text("# nothing\n")
    assert aws_server(clock, "state") == 171
    assert "has no line in" in capfd.readouterr().err
    assert aws_site.calls("aws") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_asks_which_server_when_the_settings_name_several(aws_site, clock, capfd):
    with aws_site.settings.open("a") as settings:
        settings.write("\n[server desk]\naddress = 192.0.2.1\nuser = ana\nkey = keys/id_example\n")
    assert aws_server(clock, "state") == 170
    assert capfd.readouterr().err == (
        "vmiao-server: the settings file has more than one server: name one with --server (aws, desk)\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_names_every_verb_and_exit_code(capfd):
    assert awsserver.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert out.startswith("usage: vmiao-server ")
    for word in ("state", "start", "stop", "--code", "--dry-run", "--retry-minutes", "--json"):
        assert word in out
    for code in range(170, 180):
        assert f"  {code}  " in out


@pytest.mark.parametrize("args", [[], ["restart"], ["state", "--code", "123456"], ["start", "--json"],
                                  ["start", "--retry-minutes", "-1"], ["start", "--retry-minutes", "x"]])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_bad_arguments_with_exit_2(aws_site, clock, capfd, args):
    assert aws_server(clock, *args) == 2
    assert capfd.readouterr().err.startswith("usage: vmiao-server ")
    assert aws_site.calls("aws") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_runs_as_a_program(aws_site, monkeypatch):
    import subprocess
    monkeypatch.setenv("PATH", f"{STUBS}:/bin:/usr/bin")   # /usr/bin for python3; state opens no dialog
    aws_site.describe("stopped")
    done = subprocess.run([str(STUBS.parent.parent / "vmiao-server"), "state"], capture_output=True, text=True,
                          check=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, "aws: stopped\n", "")
