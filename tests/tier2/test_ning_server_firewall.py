"""Tier 2: ning-server firewall and let-me-in, on the security groups of Ning's network card (PLAN.md "ning-server",
item 7). A rule is named, not described, and cannot be changed: let-me-in adds one of its own and deletes its own older
ones, never another."""
import json

import pytest
from conftest import (
    DEFAULT_GROUP,
    GROUP,
    INSTANCE,
    OUT_RULE,
    SSH_RULE,
    nebius_instance,
    nebius_rule,
)

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
HOME = nebius_rule("vpcsecurityrule-e00home", "home", cidrs=("198.51.100.0/24",))
HOTEL = nebius_rule("vpcsecurityrule-e00hotel", "hotel", cidrs=("203.0.113.5/32",))
OLD = nebius_rule("vpcsecurityrule-e00old", "ning-server-let-me-in-20270114t1930z", cidrs=("203.0.113.77/32",))
NAME_NOW = "ning-server-let-me-in-20270115t0800z"
ALLOW = "button returned:Allow, gave up:false\n"


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


def group(group_id, default=False):
    status = {"state": "READY", "default": True} if default else {"state": "READY"}
    return json.dumps({"metadata": {"id": group_id, "parent_id": "project-e00testproject01", "name": "a group"},
                       "spec": {"network_id": "vpcnetwork-e00test"}, "status": status}) + "\n"


def set_up(site, mac="198.51.100.4", rules=(HOME, HOTEL, OUT_RULE), groups=((GROUP, False),)):
    site.answer("compute-instance-get", 1, out=nebius_instance("RUNNING", groups=[g for g, _ in groups]))
    for number, (group_id, default) in enumerate(groups, 1):
        site.answer("vpc-security-group-get", number, out=group(group_id, default))
    site.rules(*rules)
    (site.test_dir / "answers" / "curl.out").write_text(mac + "\n", encoding="utf-8")


def dialog_words(site):
    [call] = site.calls("osascript")
    return call[call.index("--") + 1:]


# firewall

@XFAIL
def test_says_the_firewall_lets_this_mac_in_and_lists_the_ssh_rules(ning_site, clock, capfd):
    set_up(ning_site)
    assert ning(clock, "firewall") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 198.51.100.4\n"
        "ning: the firewall lets this Mac in on ssh (port 22), by 198.51.100.0/24 (rule home)\n"
        "rules for ssh (port 22):\n"
        "  198.51.100.0/24  home\n"
        "  203.0.113.5/32  hotel\n")
    assert (ning_site.test_dir / "calls" / "curl").read_bytes().split(b"\0")[:-1] == [
        b"-4", b"-sS", b"-m", b"20", b"https://checkip.amazonaws.com"]
    calls = ning_site.calls("nebius")
    assert ning_site.commands() == ["profile-create", "compute-instance-get", "vpc-security-group-get",
                                    "vpc-security-rule-list"]
    assert calls[1][4:] == ["compute", "instance", "get", "--id", INSTANCE, "--format", "json"]
    assert calls[2][4:] == ["vpc", "security-group", "get", "--id", GROUP, "--format", "json"]
    assert calls[3][4:] == ["vpc", "security-rule", "list", "--parent-id", GROUP, "--all", "--format", "json"]
    assert not ning_site.log.exists()


@XFAIL
def test_says_the_firewall_keeps_this_mac_out_and_what_to_do(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9")
    assert ning(clock, "firewall") == 182
    assert capfd.readouterr().out.startswith(
        "the Mac's address now: 192.0.2.9\n"
        "ning: the firewall keeps this Mac out on ssh (port 22): run  ning-server let-me-in  (with an OK), or add "
        "192.0.2.9/32 in Nebius's console\n")


@XFAIL
def test_rules_for_other_ports_and_outgoing_rules_are_not_listed(ning_site, clock, capfd):
    web = nebius_rule("vpcsecurityrule-e00web", "web", cidrs=("0.0.0.0/0",), ports=(443,))
    set_up(ning_site, rules=(HOME, web, OUT_RULE))
    assert ning(clock, "firewall") == 0
    assert capfd.readouterr().out.endswith("rules for ssh (port 22):\n  198.51.100.0/24  home\n")


@XFAIL
def test_a_rule_for_any_port_or_any_protocol_counts(ning_site, clock, capfd):
    anyport = nebius_rule("vpcsecurityrule-e00any", "any port", cidrs=("198.51.100.0/24",), ports=())
    set_up(ning_site, rules=(anyport,))
    assert ning(clock, "firewall") == 0
    assert "lets this Mac in on ssh (port 22), by 198.51.100.0/24 (rule any port)" in capfd.readouterr().out


@XFAIL
def test_a_deny_rule_lets_nobody_in(ning_site, clock, capfd):
    deny = nebius_rule("vpcsecurityrule-e00deny", "deny", cidrs=("198.51.100.0/24",), access="DENY")
    set_up(ning_site, rules=(deny,))
    assert ning(clock, "firewall") == 182


@XFAIL
def test_the_networks_default_group_is_said_to_let_everything_in(ning_site, clock, capfd):
    set_up(ning_site, groups=((DEFAULT_GROUP, True),))
    assert ning(clock, "firewall") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 198.51.100.4\n"
        f"ning: the network's default security group ({DEFAULT_GROUP}) is on the machine: it lets everything in\n")
    assert "vpc-security-rule-list" not in ning_site.commands()


@XFAIL
def test_gives_it_as_json(ning_site, clock, capfd):
    set_up(ning_site)
    assert ning(clock, "firewall", "--json") == 0
    assert json.loads(capfd.readouterr().out) == {
        "server": "ning", "mac_address": "198.51.100.4", "port": 22, "let_in": True, "by": "198.51.100.0/24",
        "rules": [{"range": "198.51.100.0/24", "name": "home"}, {"range": "203.0.113.5/32", "name": "hotel"}]}


@XFAIL
def test_says_when_the_key_may_not_read_the_firewall(ning_site, clock, capfd):
    set_up(ning_site)
    ning_site.fails("vpc-security-rule-list", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "firewall") == 174
    assert capfd.readouterr().err.endswith(
        f"ning-server: Nebius refused to list the rules of {GROUP}: permission denied; the firewall needs a key whose "
        "service account may see and change that group's rules (Nebius's editor role on it)\n")


# let-me-in

@XFAIL
def test_nothing_to_do_when_the_mac_is_let_in_and_no_old_rule_of_its_own(ning_site, clock, capfd):
    set_up(ning_site)
    assert ning(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 198.51.100.4\n"
        "ning: this Mac (198.51.100.4) is let in on ssh (port 22), by 198.51.100.0/24: nothing to do\n")
    assert ning_site.calls("osascript") == []


@XFAIL
def test_adds_a_rule_of_its_own_for_the_macs_address_on_the_dialogs_allow(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9")
    ning_site.dialog(out=ALLOW)
    ning_site.answer("vpc-security-rule-create", 1, out=json.dumps(nebius_rule("vpcsecurityrule-e00new", NAME_NOW)))
    assert ning(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 192.0.2.9\n"
        f"to add: 192.0.2.9/32 to {GROUP}, for ssh (port 22)\n"
        f"added 192.0.2.9/32 to {GROUP}\n"
        "ning: this Mac (192.0.2.9) is let in on ssh (port 22)\n")
    assert dialog_words(ning_site) == ["Let this Mac (192.0.2.9) in to Ning ning on ssh (port 22)?", "Allow"]
    create = ning_site.calls("nebius")[-1]
    assert create[4:] == ["vpc", "security-rule", "create", "--parent-id", GROUP, "--name", NAME_NOW, "--access",
                          "allow", "--protocol", "tcp", "--ingress-source-cidrs", "192.0.2.9/32",
                          "--ingress-destination-ports", "22", "--format", "json"]
    log = ning_site.log_text()
    for line in (f"ning let-me-in: to add 192.0.2.9/32 to {GROUP}\n", "ning let-me-in: the dialog's answer: Allow\n",
                 f"ning let-me-in: added 192.0.2.9/32 to {GROUP} as {NAME_NOW}\n"):
        assert line in log


@XFAIL
def test_cancel_changes_nothing(ning_site, clock):
    set_up(ning_site, mac="192.0.2.9")
    ning_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert ning(clock, "let-me-in") == 173
    assert not any(command.startswith("vpc-security-rule-") and command != "vpc-security-rule-list"
                   for command in ning_site.commands())


@XFAIL
def test_takes_off_its_own_old_rule_after_adding_the_new_one_and_never_another(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", rules=(SSH_RULE, HOME, OLD, OUT_RULE))
    ning_site.dialog(out=ALLOW)
    ning_site.answer("vpc-security-rule-create", 1, out=json.dumps(nebius_rule("vpcsecurityrule-e00new", NAME_NOW)))
    ning_site.answer("vpc-security-rule-delete", 1, out="{}\n")
    assert ning(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 192.0.2.9\n"
        f"to add: 192.0.2.9/32 to {GROUP}, for ssh (port 22)\n"
        f"to remove: 203.0.113.77/32 from {GROUP} (ning-server let-me-in 2027-01-14T19:30Z)\n"
        f"added 192.0.2.9/32 to {GROUP}\n"
        f"removed 203.0.113.77/32 from {GROUP}\n"
        "ning: this Mac (192.0.2.9) is let in on ssh (port 22)\n")
    assert dialog_words(ning_site) == [
        ("Let this Mac (192.0.2.9) in to Ning ning on ssh (port 22), and remove 1 old firewall rule: 203.0.113.77, "
         "added yesterday at 19:30 UTC?"), "Allow"]
    assert ning_site.commands()[-2:] == ["vpc-security-rule-create", "vpc-security-rule-delete"]
    assert ning_site.calls("nebius")[-1][4:] == ["vpc", "security-rule", "delete", "--id", "vpcsecurityrule-e00old",
                                                 "--format", "json"]


@XFAIL
def test_keeps_its_own_old_rule_for_a_range_given_with_keep(ning_site, clock):
    set_up(ning_site, mac="192.0.2.9", rules=(OLD,))
    ning_site.dialog(out=ALLOW)
    ning_site.answer("vpc-security-rule-create", 1, out=json.dumps(nebius_rule("vpcsecurityrule-e00new", NAME_NOW)))
    assert ning(clock, "let-me-in", "--keep", "203.0.113.77/32") == 0
    assert "vpc-security-rule-delete" not in ning_site.commands()


@XFAIL
def test_a_dry_run_asks_no_ok_and_changes_nothing(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", rules=(OLD,))
    assert ning(clock, "let-me-in", "--dry-run") == 0
    out = capfd.readouterr().out
    assert f"to add: 192.0.2.9/32 to {GROUP}, for ssh (port 22)\n" in out
    assert out.endswith("dry run: nothing was added or removed\n")
    assert ning_site.calls("osascript") == []
    assert ning_site.commands()[-1] == "vpc-security-rule-list"


@XFAIL
def test_refuses_when_only_the_networks_default_group_is_on_the_machine(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", groups=((DEFAULT_GROUP, True),))
    assert ning(clock, "let-me-in") == 170
    assert capfd.readouterr().err == (
        f"ning-server: only the network's default security group ({DEFAULT_GROUP}) is on ning, and it cannot be "
        "changed: put the machine in a group of its own first (see the README)\n")
    assert ning_site.calls("osascript") == []


@XFAIL
@pytest.mark.parametrize("mac", ["10.0.0.5", "192.168.1.20", "2001:db8::1"])
def test_refuses_an_address_that_is_not_one_public_ipv4_address(ning_site, clock, capfd, mac):
    set_up(ning_site, mac=mac)
    assert ning(clock, "let-me-in") == 183
    assert capfd.readouterr().err == (
        f"ning-server: the Mac's address now, {mac}, is not one public IPv4 address, so no rule is added for it: "
        "nothing was done\n")
    assert "vpc-security-rule-create" not in ning_site.commands()


@XFAIL
@pytest.mark.parametrize("keep", ["home", "203.0.113.5/33", "1.2.3.4; rm -rf /"])
def test_refuses_a_keep_that_is_not_an_address_range(ning_site, clock, keep):
    set_up(ning_site)
    assert ning(clock, "let-me-in", "--keep", keep) == 2
    assert ning_site.calls("nebius") == []


@XFAIL
def test_a_refused_add_takes_nothing_off(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", rules=(OLD,))
    ning_site.dialog(out=ALLOW)
    ning_site.fails("vpc-security-rule-create", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "let-me-in") == 174
    assert "vpc-security-rule-delete" not in ning_site.commands()
