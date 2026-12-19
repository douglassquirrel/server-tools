"""Tier 2: where server-setup's box verbs run their scripts (Settled 135, 147; PLAN.md "server-setup at the box"): on a server over ssh, or on
this machine itself (--here), with the same script and the same answer. The stand-in ssh, sh and sudo each answer from a folder and
keep what they were sent."""
import os

import pytest
from test_server_job_here import Here
from test_server_log import Answers, as_user

from servertools import servers

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def here(site, tmp_path, monkeypatch):
    return Here(tmp_path, monkeypatch)


def over_ssh(site):
    from servertools import serverplace
    settings = servers.read_settings(site.settings, "server-setup")
    return serverplace.Place("gex", settings, servers.check_server(settings, "gex", "server-setup"))


def at_the_box():
    from servertools import serverplace
    return serverplace.Place("here")


def test_over_ssh_the_script_goes_to_sh_with_its_words_quoted(site, answers):
    answers.call(1, "found\n", "a warning\n", 3)
    place = over_ssh(site)
    assert place.ask("echo found\n", ["it's", "a b", "$HOME"]) == (3, "found\n", "a warning\n")
    assert site.ssh_calls()[0][-1] == "sh -s -- 'it'\"'\"'s' 'a b' '$HOME'"
    assert (answers.sent(1), place.here) == ("echo found\n", False)


def test_over_ssh_a_user_goes_through_sudo(site, answers):
    as_user(site, "ana")
    answers.call(1)
    over_ssh(site).ask("true\n")
    assert site.ssh_calls()[0][-1] == "sudo -n sh -s --"


def test_at_the_box_the_script_goes_to_its_own_sh_and_never_to_ssh(site, here, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    here.answers.call(1, "found\n", "a warning\n", 3)
    place = at_the_box()
    assert place.ask("echo found\n", ["it's", "a b", "$HOME"]) == (3, "found\n", "a warning\n")
    assert (here.sh_calls(), here.sudo_calls(), site.ssh_calls()) == ([["-s", "--", "it's", "a b", "$HOME"]], [], [])
    assert (here.answers.sent(1), place.here) == ("echo found\n", True)


def test_at_the_box_a_user_goes_through_sudo(site, here, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    here.answers.call(1)
    assert at_the_box().ask("true\n")[0] == 0
    assert here.sudo_calls() == [["-n", "sh", "-s", "--"]]


@pytest.mark.parametrize("box", [False, True])
def test_past_its_limit_there_is_no_exit_code(site, answers, here, box):
    (here.answers if box else answers).call(1, hang=True)
    place = at_the_box() if box else over_ssh(site)
    assert place.ask("true\n", limit=0.2) == (None, "", "")


@pytest.mark.parametrize("box, code, err, words, gives", [
    (False, 255, "", ("server-setup: gex is not answering over ssh: it may be stopped, starting, or unreachable from here; nothing was "
                      "read.\n"), 203),
    (False, None, "", "server-setup: gex did not answer within 120 seconds: nothing was read.\n", 203),
    (True, None, "", "server-setup: here did not answer within 120 seconds: nothing was read.\n", 203),
    (True, 1, "sudo: a password is required\n", "server-setup: here: accept: this needs root: run it with sudo in front\n", 234),
    (True, 1, "one\ntwo\n\n", "server-setup: here: accept: the read failed (exit 1): two\n", 234),
    (False, 2, "", "server-setup: gex: accept: the read failed (exit 2): it said nothing\n", 234)])
def test_a_read_that_failed_is_said(site, capfd, box, code, err, words, gives):
    place = at_the_box() if box else over_ssh(site)
    assert place.read_failed("accept", code, err, 234) == gives
    assert capfd.readouterr() == ("", words)


def test_what_it_says_names_the_place(site, capfd):
    at_the_box().say("accept: all well")
    assert (at_the_box().fail("accept: not well", 234), capfd.readouterr()) == (
        234, ("server-setup: here: accept: all well\n", "server-setup: here: accept: not well\n"))
