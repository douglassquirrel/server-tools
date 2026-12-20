"""Tier 2: first-boot's lock-out guard sees the address the ssh session comes from, also through sudo. Found 20 December 2026 on a Lima clone: the
read ran as `sudo -n sh -s`, and sudo drops SSH_CLIENT, so @@sshfrom@@ was always empty for an account that is not root and the guard (the firewall left
off when the session comes from outside the home network) could never fire. The read is now `sudo -n env "SSH_CLIENT=$SSH_CLIENT" sh -s --`: the
server's own shell fills in the address before sudo runs `env`; the change, which needs no address, stays `sudo -n sh -s --`."""

import pytest
from test_server_driver import Dialog
from test_server_first_boot import done, first_boot
from test_server_first_boot_ufw import with_ufw
from test_server_log import Answers, as_user, said

READ_AS_USER = 'sudo -n env "SSH_CLIENT=$SSH_CLIENT" sh -s --'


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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_user_who_is_not_root_reads_with_the_sessions_address_kept(site, answers, dialog, capfd):
    as_user(site, "ana")
    answers.call(1, with_ufw(done()))
    assert first_boot("--dry-run") == 0
    assert site.ssh_calls()[0][-1] == READ_AS_USER


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_guard_leaves_the_firewall_off_for_a_session_from_outside_the_home_network(site, answers, dialog, capfd):
    as_user(site, "ana")
    answers.call(1, with_ufw(done(), ssh_from="203.0.113.9"))
    assert first_boot("--dry-run") == 0
    out = capfd.readouterr().out
    assert said("first-boot: note: the firewall is left off, since this ssh session comes from 203.0.113.9, outside 192.168.1.0/24: "
                "turning it on would shut it out") in out
    assert [call[-1] for call in site.ssh_calls()] == [READ_AS_USER]


def test_the_change_does_not_carry_the_address_and_root_needs_no_sudo(site, answers, dialog, capfd):
    as_user(site, "ana")
    answers.call(1, with_ufw(done()))
    answers.call(2)
    answers.call(3, with_ufw(done(), status="Status: active"))
    assert first_boot() == 0
    assert site.ssh_calls()[1][-1] == "sudo -n sh -s --"
