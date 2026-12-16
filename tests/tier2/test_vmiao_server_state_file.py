"""Tier 2: vmiao-server keeps its last known state in a file anyone may read (bernstein-tools' Request 01; PLAN.md,
"vmiao-server: the last known state")."""
import json
import os
import stat

import pytest
from conftest import OLD_ADDRESS

from servertools import awsserver


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def kept(site):
    return json.loads((site.project / "aws-server-state-aws.json").read_text(encoding="utf-8"))


def test_state_keeps_a_running_servers_state_beside_the_settings(aws_site, clock):
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert kept(aws_site) == {"server": "aws", "state": "running", "since": "2027-01-15T06:00:00Z", "minutes": 120,
                              "cost": 13.88, "currency": "EUR", "read": "2027-01-15T08:00:00Z"}


def test_state_json_keeps_a_stopped_servers_state(aws_site, clock):
    aws_site.describe("stopped")
    assert aws_server(clock, "state", "--json") == 0
    assert kept(aws_site) == {"server": "aws", "state": "stopped", "since": None, "minutes": None, "cost": None,
                              "currency": "EUR", "read": "2027-01-15T08:00:00Z"}


def test_stop_keeps_the_state_it_saw_last(aws_site, clock):
    aws_site.describe(("running", OLD_ADDRESS), "stopping", "stopped")
    aws_site.answer("stop-instances", 1, out='{"StoppingInstances": []}\n')
    aws_site.dialog("button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    assert kept(aws_site)["state"] == "stopped"


def test_start_of_a_running_server_keeps_it_running(aws_site, clock):
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "start") == 0
    assert kept(aws_site)["state"] == "running"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_state_file_that_cannot_be_written_is_said_and_the_command_goes_on(aws_site, clock, capfd):
    path = aws_site.project / "aws-server-state-aws.json"
    path.mkdir()
    aws_site.describe("stopped")
    assert aws_server(clock, "state") == 0
    out, err = capfd.readouterr()
    assert out == "aws: stopped\n"
    assert err == f"vmiao-server: the state file {path} cannot be written (Is a directory): going on without it\n"


def test_a_dry_run_keeps_no_state(aws_site, clock):
    aws_site.describe("stopped")
    aws_site.aws_fails("start-instances", 1, "DryRunOperation", "Request would have succeeded, but DryRun flag is set.")
    assert aws_server(clock, "start", "--dry-run") == 0
    assert not (aws_site.project / "aws-server-state-aws.json").exists()


def test_anyone_may_read_the_state_file_whatever_the_umask(aws_site, clock):
    aws_site.describe("stopped")
    old = os.umask(0o077)
    try:
        assert aws_server(clock, "state") == 0
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(aws_site.project / "aws-server-state-aws.json").st_mode) == 0o644


def test_a_state_file_that_cannot_be_written_is_said_once_through_a_wait(aws_site, clock, capfd):
    (aws_site.project / "aws-server-state-aws.json").mkdir()
    aws_site.describe(("running", OLD_ADDRESS), ("stopping", None), ("stopping", None), "stopped")
    aws_site.answer("stop-instances", 1, out='{"StoppingInstances": []}\n')
    aws_site.dialog("button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    assert capfd.readouterr().err.count("cannot be written") == 1
