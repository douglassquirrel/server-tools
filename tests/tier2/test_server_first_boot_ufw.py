"""Tier 2: server-setup first-boot turns the firewall on (Settled 162 and 164; qiang's adjustments of 19 December 2026): ufw, with everything in denied
and ssh allowed from the home network, the network of the interface the default route leaves by, never from the Mac's one address; left off, with a
note, when no home network can be read or when the ssh session comes from outside it (it would be shut out). A read that says nothing of the firewall
(the older answers) adds no step. The answers are as test_server_first_boot.py makes them; the four new sections go before @@end@@."""
import os

import pytest
from test_server_driver import Dialog
from test_server_first_boot import done, facts, first_boot
from test_server_log import Answers, said

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

NET = "192.168.1.0/24"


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


def with_ufw(text, status="Status: inactive", package="ii ", net=NET, ssh_from="192.168.1.50"):
    """The answer with what the read says of the firewall."""
    part = f"@@ufw@@ {status}\n@@ufwpkg@@ {package}\n@@homenet@@ {net}\n@@sshfrom@@ {ssh_from}\n"
    return text.replace("@@end@@\n", part + "@@end@@\n")


def test_the_read_asks_what_it_needs_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    first_boot("--dry-run")
    script = answers.sent(1)
    for word in ("@@ufw@@", "ufw status", "@@ufwpkg@@", "ufw", "@@homenet@@", "ip -4", "default", "@@sshfrom@@", "SSH_CLIENT"):
        assert word in script
    for word in ("ufw enable", "ufw allow", "ufw default", "apt-get install"):
        assert word not in script


def test_dry_run_says_the_firewall_step_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    assert first_boot("--dry-run") == 0
    assert capfd.readouterr() == (said(
        "first-boot: Ubuntu 26.04.1 LTS",
        f"first-boot: would turn the firewall on: ssh in from {NET} only, all other connections in denied",
        "--dry-run: nothing was changed"), "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_dry_run_says_when_ufw_is_installed_first(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done(), package=""))
    assert first_boot("--dry-run") == 0
    assert (f"first-boot: would turn the firewall on: ssh in from {NET} only, all other connections in denied (ufw is installed first)\n"
            in capfd.readouterr().out)


def test_the_dialog_names_the_network(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    answers.call(2)
    answers.call(3, with_ufw(done(), status="Status: active"))
    assert first_boot() == 0
    assert dialog.calls()[0][-2] == f"Set up gex for use? It turns the firewall on, ssh allowed from {NET}. It does not reboot."


def test_the_change_allows_ssh_before_it_turns_the_firewall_on(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    answers.call(2)
    answers.call(3, with_ufw(done(), status="Status: active"))
    first_boot()
    script = answers.sent(2)
    places = [script.index(words) for words in ("ufw default deny incoming", "ufw default allow outgoing",
                                                f"ufw allow from {NET} to any port 22 proto tcp", "ufw --force enable", "@@did@@ ufw")]
    assert places == sorted(places)
    assert script.startswith("set -eu\n")
    assert ("apt-get install -y ufw" in script, "apt-get update" in script) == (False, False)


def test_ufw_is_installed_in_the_change_when_it_is_not_there(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done(), package=""))
    answers.call(2)
    answers.call(3, with_ufw(done(), status="Status: active"))
    first_boot()
    script = answers.sent(2)
    assert script.index("apt-get update") < script.index("apt-get install -y ufw") < script.index("ufw default deny incoming")


def test_the_firewall_is_the_last_step_after_the_packages(site, answers, dialog, capfd):
    answers.call(1, with_ufw(facts(wanted=("libgl1 ",))))
    answers.call(2)
    answers.call(3, with_ufw(done(wanted=("libgl1 ii ",)), status="Status: active"))
    first_boot("--package", "libgl1")
    script = answers.sent(2)
    assert script.index('apt-get install -y "$@"') < script.index("ufw default deny incoming")


def test_it_is_done_when_the_firewall_is_on_afterwards(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    answers.call(2)
    answers.call(3, with_ufw(done(), status="Status: active"))
    assert first_boot() == 0
    assert capfd.readouterr().out.endswith(said("first-boot: done: upgraded, automatic updates off, snapd kept out, firewall on"))


def test_a_firewall_that_is_not_on_afterwards_is_said(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done()))
    answers.call(2)
    answers.call(3, with_ufw(done()))
    assert first_boot() == 232
    assert capfd.readouterr().err == said("first-boot: not as asked afterwards: the firewall is not on")


def test_a_firewall_that_is_on_already_is_nothing_to_do(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done(), status="Status: active"))
    assert first_boot() == 0
    assert capfd.readouterr().out.endswith(said("first-boot: nothing to do: upgraded, automatic updates off, snapd kept out, firewall on"))
    assert len(site.ssh_calls()) == 1


@pytest.mark.parametrize("net, ssh_from, why", [
    ("", "192.168.1.50", "no home network could be read: the machine has no default route"),
    ("192.168.1.0/24; reboot", "192.168.1.50", "no home network could be read: the machine has no default route"),
    ("not-a-network", "", "no home network could be read: the machine has no default route"),
    (NET, "10.9.9.9", f"this ssh session comes from 10.9.9.9, outside {NET}: turning it on would shut it out"),
    (NET, "fe80::1", f"this ssh session comes from fe80::1, outside {NET}: turning it on would shut it out")])
def test_the_firewall_is_left_off_with_a_note_when_it_would_shut_the_session_out_or_the_network_is_unknown(
        site, answers, dialog, capfd, net, ssh_from, why):
    answers.call(1, with_ufw(done(), net=net, ssh_from=ssh_from))
    assert first_boot() == 0
    assert capfd.readouterr().out == said(
        "first-boot: Ubuntu 26.04.1 LTS", f"first-boot: note: the firewall is left off, since {why}",
        "first-boot: nothing to do: upgraded, automatic updates off, snapd kept out")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_at_the_keyboard_there_is_no_ssh_session_to_shut_out(site, answers, dialog, capfd):
    answers.call(1, with_ufw(done(), ssh_from=""))
    assert first_boot("--dry-run") == 0
    assert f"first-boot: would turn the firewall on: ssh in from {NET} only, all other connections in denied\n" in capfd.readouterr().out


def test_a_read_that_says_nothing_of_the_firewall_adds_no_step(site, answers, dialog, capfd):
    answers.call(1, done())
    assert first_boot() == 0
    assert capfd.readouterr().out.endswith(said("first-boot: nothing to do: upgraded, automatic updates off, snapd kept out"))
