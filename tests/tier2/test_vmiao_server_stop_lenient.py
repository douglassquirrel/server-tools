"""Tier 2: vmiao-server stop takes a server that lacks a line some other step needs, says each such line and stops it
(task 52a, written here as vmiao-server is: Settled 54; film-director-tools' Request 08; Settled 88; PLAN.md "The whole
settings file checked at every start", (C)). Every other verb still refuses the server; stop still refuses one not in
known_hosts (L1)."""

import pytest
from conftest import OLD_ADDRESS, no_line, remove_setting

from servertools import awsserver


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def running_then_stopped(site):
    site.describe(("running", OLD_ADDRESS), ("stopping", None), "stopped")
    site.answer("stop-instances", 1, out='{"StoppingInstances": []}\n')
    site.dialog(out="button returned:Stop, gave up:false\n")


def not_needed(site, key):
    return (f"vmiao-server: {site.settings}: [server aws] has no {key} line (not needed to stop the server): add "
            "one\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_with_no_projects_line_says_so_and_stops_the_server(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "projects")
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop") == 0
    out, err = capfd.readouterr()
    assert err == not_needed(aws_site, "projects")
    assert out == "card: idle since 2027-01-15T06:00Z (2 h 0 min)\nasked AWS to stop aws\naws: stopped\n"
    assert "stop-instances" in aws_site.aws_verbs()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_with_no_card_line_says_so_and_stops_the_server(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "card")
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop") == 0
    out, err = capfd.readouterr()
    assert err == not_needed(aws_site, "card")
    assert out.endswith("asked AWS to stop aws\naws: stopped\n")
    assert "stop-instances" in aws_site.aws_verbs()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_with_neither_says_each_card_first(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "card")
    remove_setting(aws_site.settings, "projects")
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop") == 0
    assert capfd.readouterr().err == not_needed(aws_site, "card") + not_needed(aws_site, "projects")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_of_stop_says_so_too(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "projects")
    aws_site.describe(("running", OLD_ADDRESS))
    aws_site.aws_fails("stop-instances", 1, "DryRunOperation", "Request would have succeeded.")
    assert aws_server(clock, "stop", "--dry-run") == 0
    assert capfd.readouterr().err == not_needed(aws_site, "projects")


def test_a_whole_server_is_stopped_with_nothing_said_on_stderr(aws_site, clock, capfd):
    running_then_stopped(aws_site)
    assert aws_server(clock, "stop") == 0
    assert capfd.readouterr().err == ""


def test_stop_still_refuses_a_server_not_in_known_hosts(aws_site, clock, capfd):
    remove_setting(aws_site.settings, "projects")
    aws_site.known_hosts.write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert aws_server(clock, "stop") == 171
    assert "has no line in" in capfd.readouterr().err
    assert aws_site.calls("aws") == []


@pytest.mark.parametrize("verb", ["start", "state"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_every_other_verb_still_refuses_a_server_with_no_projects_line(aws_site, clock, capfd, verb):
    remove_setting(aws_site.settings, "projects")
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, verb) == 170
    assert capfd.readouterr().err == no_line("vmiao-server", aws_site.settings, "projects", server="aws")
    assert aws_site.calls("aws") == []
