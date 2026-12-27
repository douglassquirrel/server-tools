"""Tier 1: what a box shows to the network (qiang's adjustments, Settled 160 and 162): ssh's settings and the logins with a key, what listens, and
the firewall, read from one answer and judged. Passwords still on are a fault only after a login with a key has been shown to work; a listener
other than ssh on an address other than the machine's own is a fault; the rest is noted."""

import pytest

from servertools import serverexposure
from servertools.serverreport import Check

SSH4 = 'tcp   LISTEN 0      128          0.0.0.0:22        0.0.0.0:*    users:(("sshd",pid=812,fd=3))'
SSH6 = 'tcp   LISTEN 0      128             [::]:22           [::]:*    users:(("sshd",pid=812,fd=4))'
DHCP = 'udp   UNCONN 0      0   192.168.1.20%eth0:68        0.0.0.0:*    users:(("systemd-network",pid=410,fd=18))'
RESOLVE = 'tcp   LISTEN 0      4096    127.0.0.53%lo:53        0.0.0.0:*    users:(("systemd-resolve",pid=500,fd=14))'
NGINX = 'tcp   LISTEN 0      511          0.0.0.0:80        0.0.0.0:*    users:(("nginx",pid=77,fd=5))'
AVAHI = 'udp   UNCONN 0      0               [::]:5353          [::]:*    users:(("avahi-daemon",pid=90,fd=12))'
LOCAL6 = 'tcp   LISTEN 0      128             [::1]:631            [::]:*'
PASSWORD = "passwordauthentication"
ROOT = "permitrootlogin"


def answer(sshd=("passwordauthentication no", "kbdinteractiveauthentication no", "usepam yes", "permitrootlogin prohibit-password"), keylogins="3", listening=(SSH4, SSH6),
           firewall="Status: active", end=True):
    """An answer to serverexposure.READ, inside the longer text of another command's, with its markers."""
    lines = ["@@cpu@@ some cpu", "@@sshd@@", *sshd, "@@keylogins@@", keylogins, "@@listening@@", *listening, "@@firewall@@", firewall]
    if end:
        lines.append("@@exposure_end@@")
    return "\n".join(lines) + "\n@@other@@\nsomething else\n"


def facts(**given):
    return serverexposure.read_exposure(answer(**given))


def checks(**given):
    return serverexposure.exposure_checks(facts(**given))


def check(looked, **given):
    [found] = [c for c in checks(**given) if c.looked == looked]
    return found


def test_the_read_asks_for_the_four_things_and_ends_with_its_own_marker():
    for word in ("@@sshd@@", "sshd -T", "@@keylogins@@", "Accepted publickey", "@@listening@@", "ss -H -ltnup", "@@firewall@@", "ufw status",
                 "@@exposure_end@@"):
        assert word in serverexposure.READ


def test_the_answer_is_read_into_facts():
    assert facts(listening=(SSH4, SSH6, DHCP, RESOLVE, AVAHI, LOCAL6)) == {
        "sshd": {"passwordauthentication": "no", "kbdinteractiveauthentication": "no", "usepam": "yes", "permitrootlogin": "prohibit-password"}, "keylogins": 3, "firewall": "Status: active",
        "listening": [("tcp", "0.0.0.0", "22", "sshd"), ("tcp", "::", "22", "sshd"), ("udp", "192.168.1.20", "68", "systemd-network"),
                      ("tcp", "127.0.0.53", "53", "systemd-resolve"), ("udp", "::", "5353", "avahi-daemon"), ("tcp", "::1", "631", "")]}


def test_an_answer_cut_short_is_no_facts():
    assert facts(end=False) is None
    assert serverexposure.read_exposure("") is None


def test_nothing_read_is_facts_that_know_nothing():
    got = facts(sshd=(), keylogins="", listening=(), firewall="")
    assert got == {"sshd": {}, "keylogins": 0, "listening": [], "firewall": ""}


def test_passwords_off_is_ok():
    assert check("ssh logins with a password") == Check("ssh logins with a password", "off", "off", "ok")


def test_passwords_on_with_no_login_by_key_shown_is_noted_and_left_on_for_now():
    assert check("ssh logins with a password", sshd=(f"{PASSWORD} yes", f"{ROOT} no"), keylogins="0") == Check(
        "ssh logins with a password", "off", "on; no login with a key is shown yet, so it stays on for now", "to note")


def test_passwords_on_after_logins_by_key_are_shown_is_not_ok_and_says_how_many():
    assert check("ssh logins with a password", sshd=(f"{PASSWORD} yes", f"{ROOT} no"), keylogins="2") == Check(
        "ssh logins with a password", "off",
        "on, and 2 logins with a key are shown: turn it off (PasswordAuthentication no in sshd's settings)", "not ok")


def test_one_login_by_key_is_said_in_the_singular():
    got = check("ssh logins with a password", sshd=(f"{PASSWORD} yes", f"{ROOT} no"), keylogins="1")
    assert got.found == "on, and 1 login with a key is shown: turn it off (PasswordAuthentication no in sshd's settings)"


def test_sshds_settings_that_cannot_be_read_are_noted_not_judged():
    assert check("ssh logins with a password", sshd=()) == Check(
        "ssh logins with a password", "off", "not known: sshd's settings could not be read", "to note")
    assert check("ssh login as root", sshd=()) == Check(
        "ssh login as root", "off or by key only", "not known: sshd's settings could not be read", "to note")


@pytest.mark.parametrize("setting, words, verdict", [("no", "off", "ok"), ("prohibit-password", "by key only", "ok"),
                                                      ("without-password", "by key only", "ok"),
                                                      ("forced-commands-only", "only for a forced command", "ok"),
                                                      ("yes", "on, with a password too", "not ok")])
def test_root_login_is_judged_by_its_setting(setting, words, verdict):
    assert check("ssh login as root", sshd=(f"{PASSWORD} no", f"{ROOT} {setting}")) == Check(
        "ssh login as root", "off or by key only", words, verdict)


def test_ssh_alone_on_every_address_is_ok_and_loopback_is_not_counted():
    got = check("what listens on the network", listening=(SSH4, SSH6, RESOLVE, LOCAL6))
    assert got == Check("what listens on the network", "ssh only", "ssh only", "ok")


def test_the_dhcp_client_beside_ssh_is_ok_and_is_said():
    got = check("what listens on the network", listening=(SSH4, SSH6, DHCP))
    assert got == Check("what listens on the network", "ssh only", "ssh only, and the DHCP client (68/udp)", "ok")


def test_other_listeners_are_not_ok_and_each_is_named_once_by_port():
    got = check("what listens on the network", listening=(SSH4, SSH6, NGINX, AVAHI, DHCP,
                                                           'tcp   LISTEN 0 511 [::]:80 [::]:* users:(("nginx",pid=77,fd=6))'))
    assert got == Check("what listens on the network", "ssh only", "2 besides ssh: 80/tcp nginx; 5353/udp avahi-daemon", "not ok")


def test_a_listener_with_no_program_named_is_named_by_its_port_alone():
    odd = 'tcp   LISTEN 0 5 10.0.0.2:8080 0.0.0.0:*'
    assert check("what listens on the network", listening=(SSH4, odd)).found == "1 besides ssh: 8080/tcp"


def test_no_ssh_listening_is_noted_when_nothing_else_is_wrong():
    assert check("what listens on the network", listening=(RESOLVE,)) == Check(
        "what listens on the network", "ssh only", "nothing listens on 22/tcp: ssh is not running", "to note")


def test_what_listens_on_the_machine_only_is_listed_to_note():
    got = check("what listens on this machine only", listening=(SSH4, RESOLVE, LOCAL6))
    assert got == Check("what listens on this machine only", "", "tcp 127.0.0.53:53 systemd-resolve; tcp ::1:631", "to note")


def test_nothing_on_the_machine_only_is_said_so():
    assert check("what listens on this machine only", listening=(SSH4,)).found == "nothing"


@pytest.mark.parametrize("line, found, verdict", [("Status: active", "on", "ok"), ("Status: inactive", "off", "to note"),
                                                   ("", "not known: ufw is not installed or could not be read", "to note")])
def test_the_firewall_is_ok_on_and_noted_off(line, found, verdict):
    assert check("the firewall (ufw)", firewall=line) == Check("the firewall (ufw)", "on", found, verdict)


def test_there_are_five_checks_in_this_order():
    assert [c.looked for c in checks()] == ["ssh logins with a password", "ssh login as root", "what listens on the network",
                                            "what listens on this machine only", "the firewall (ufw)"]


# A password comes in by keyboard-interactive too, where PAM asks for it (gardener's Request 108, 4)

KEYBOARD, PAM = "kbdinteractiveauthentication", "usepam"
WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.mark.parametrize("sshd, found, verdict", [
    pytest.param((f"{PASSWORD} no", f"{KEYBOARD} yes", f"{PAM} yes"), "on, and 3 logins with a key are shown: turn it off (KbdInteractiveAuthentication no in sshd's settings)", "not ok", marks=WAITS),
    pytest.param((f"{PASSWORD} yes", f"{KEYBOARD} yes", f"{PAM} yes"), "on, and 3 logins with a key are shown: turn it off (PasswordAuthentication no and KbdInteractiveAuthentication no in sshd's settings)", "not ok", marks=WAITS),
    ((f"{PASSWORD} no", f"{KEYBOARD} yes", f"{PAM} no"), "off", "ok"),
    ((f"{PASSWORD} no", f"{KEYBOARD} no", f"{PAM} yes"), "off", "ok"),
    pytest.param((f"{PASSWORD} no", f"{KEYBOARD} yes"), "not known: sshd's settings could not be read whole", "to note", marks=WAITS),
    pytest.param((f"{PASSWORD} no", f"{PAM} yes"), "not known: sshd's settings could not be read whole", "to note", marks=WAITS),
])
def test_a_password_that_pam_asks_for_counts(sshd, found, verdict):
    got = check("ssh logins with a password", sshd=(*sshd, f"{ROOT} no"))
    assert (got.found, got.verdict) == (found, verdict)


@WAITS
def test_the_read_asks_sshd_for_all_three_settings():
    for name in (PASSWORD, KEYBOARD, PAM):
        assert name in serverexposure.READ
