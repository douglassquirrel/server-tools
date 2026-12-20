"""Tier 2: server-setup first-boot turns multicast DNS off (Settled 171; Squirrel, 20 December 2026, "do b"): systemd-resolved listens for it on 5353/udp
on every address, which `network status` and `accept` say is NOT OK on every Ubuntu 26.04 box. The step writes our drop-in and restarts resolved; it is
wanted when resolved runs and our file is not there; it comes last, after the firewall; a read that says nothing of it (an older answer) adds no step.
The answers are as test_server_first_boot.py makes them; the two new lines go before @@end@@."""

import pytest
from test_server_driver import Dialog
from test_server_first_boot import done, facts, first_boot
from test_server_first_boot_ufw import NET, with_ufw
from test_server_log import Answers, said

WAIT = "waiting for the code"


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    found = Dialog(folder)
    found.answer("button returned:Set up, gave up:false\n")
    return found


def with_mdns(text, mdns="no", resolved="active"):
    """The answer with what the read says of multicast DNS."""
    return text.replace("@@end@@\n", f"@@mdns@@ {mdns}\n@@resolved@@ {resolved}\n@@end@@\n")


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_the_read_asks_for_the_two_facts_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, with_mdns(done()))
    first_boot("--dry-run")
    script = answers.sent(1)
    assert ("@@mdns@@" in script, "@@resolved@@" in script, "is-active systemd-resolved" in script) == (True, True, True)
    assert "systemctl restart" not in script and "MulticastDNS" not in script.replace("server-tools-no-mdns", "")


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_dry_run_says_the_step_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, with_mdns(done()))
    assert first_boot("--dry-run") == 0
    assert capfd.readouterr() == (said(
        "first-boot: Ubuntu 26.04.1 LTS",
        "first-boot: would turn multicast DNS off: our file /etc/systemd/resolved.conf.d/server-tools-no-mdns.conf (MulticastDNS=no), and "
        "restart systemd-resolved: nothing listens for it then",
        "--dry-run: nothing was changed"), "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_the_dialog_names_it_among_the_other_steps(site, answers, dialog, capfd):
    answers.call(1, with_mdns(with_ufw(done())))
    answers.call(2)
    answers.call(3, with_mdns(with_ufw(done(), status="Status: active"), mdns="yes"))
    assert first_boot() == 0
    assert dialog.calls()[0][-2] == f"Set up gex for use? It turns the firewall on, ssh allowed from {NET} and turns multicast DNS off. It does not reboot."


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_the_change_writes_our_file_and_restarts_resolved_after_the_firewall(site, answers, dialog, capfd):
    answers.call(1, with_mdns(with_ufw(done())))
    answers.call(2)
    answers.call(3, with_mdns(with_ufw(done(), status="Status: active"), mdns="yes"))
    first_boot()
    script = answers.sent(2)
    places = [script.index(words) for words in ("ufw --force enable", "@@did@@ ufw", "mkdir -p /etc/systemd/resolved.conf.d",
                                                "systemctl restart systemd-resolved", "@@did@@ mdns")]
    assert places == sorted(places)
    assert "MulticastDNS=no" in script and "/etc/systemd/resolved.conf.d/server-tools-no-mdns.conf" in script


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_it_is_done_when_our_file_is_there_afterwards(site, answers, dialog, capfd):
    answers.call(1, with_mdns(done()))
    answers.call(2)
    answers.call(3, with_mdns(done(), mdns="yes"))
    assert first_boot() == 0
    assert capfd.readouterr().out.endswith(said("first-boot: done: upgraded, automatic updates off, snapd kept out, multicast DNS off"))


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_step_that_is_not_as_asked_afterwards_is_said(site, answers, dialog, capfd):
    answers.call(1, with_mdns(done()))
    answers.call(2)
    answers.call(3, with_mdns(done()))
    assert first_boot() == 232
    assert capfd.readouterr().err == said("first-boot: not as asked afterwards: multicast DNS is still on")


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_failed_step_is_named_and_what_was_done_before_it(site, answers, dialog, capfd):
    answers.call(1, with_mdns(done(updates_file="no")))
    answers.call(2, "@@did@@ updates\n", code=1, err="Failed to restart systemd-resolved.service\n")
    assert first_boot() == 232
    assert capfd.readouterr().err == said(
        "first-boot: turning multicast DNS off failed on the server (exit 1): Failed to restart systemd-resolved.service; "
        "done before it: updates; run first-boot again to go on")


@pytest.mark.parametrize("answer", [
    done(), with_mdns(done(), mdns="yes"), with_mdns(done(), resolved="inactive"), with_mdns(done(), resolved="failed")])
def test_nothing_is_done_when_it_is_off_already_or_resolved_does_not_run_or_the_read_says_nothing(site, answers, dialog, capfd, answer):
    answers.call(1, answer)
    assert first_boot() == 0
    out = capfd.readouterr().out
    assert "nothing to do" in out and "multicast" not in out.replace("multicast DNS off", "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_the_older_tests_read_the_facts_as_before(site, answers, dialog, capfd):
    answers.call(1, facts())
    assert first_boot("--dry-run") == 0
    assert "multicast" not in capfd.readouterr().out
