"""Tier 2: vmiao-server let-me-in: a rule for the Mac's address now on the server's ssh port, and the command's own old
rules taken off, with Squirrel's OK (Settled 63; PLAN.md, "vmiao-server let-me-in"). AWS, curl and the dialog are
stand-ins; no test reaches anything."""
import json

import pytest
from conftest import RFC_SEED, START

from servertools import awsserver

FIRST, SECOND = "sg-0123456789abcdef0", "sg-0fedcba9876543210"
HOME = {"CidrIp": "198.51.100.0/24", "Description": "home"}
OLD = {"CidrIp": "203.0.113.5/32", "Description": "aws-server let-me-in 2027-01-14T19:30Z"}
OLDER = {"CidrIp": "203.0.113.77/32", "Description": "aws-server let-me-in 2027-01-13T09:00Z"}
MARK = "vmiao-server let-me-in 2027-01-15T08:00Z"
ALLOW = "button returned:Allow, gave up:false\n"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def ssh_rules(*ranges, port=22):
    return [{"IpProtocol": "tcp", "FromPort": port, "ToPort": port, "IpRanges": list(ranges)}] if ranges else []


def set_up(site, mac="192.0.2.9", first=(HOME,), second=(), other=None):
    """The Mac's address; the server's two groups, the first holding `first`'s ssh rules, the second `second`'s."""
    (site.test_dir / "answers" / "curl.out").write_text(mac + "\n")
    site.answer("describe-instances", 1, out=json.dumps([FIRST, SECOND]) + "\n")
    groups = [{"GroupId": FIRST, "IpPermissions": ssh_rules(*first) + (other or [])},
              {"GroupId": SECOND, "IpPermissions": ssh_rules(*second)}]
    site.answer("describe-security-groups", 1, out=json.dumps(groups) + "\n")
    site.answer("authorize-security-group-ingress", 1, out='{"Return": true}\n')
    site.answer("revoke-security-group-ingress", 1, out='{"Return": true}\n')


def permissions(call):
    return json.loads(call[call.index("--ip-permissions") + 1])


def dialog_words(site):
    [call] = site.calls("osascript")
    return call[call.index("--") + 1:]


def test_nothing_to_do_when_the_mac_is_let_in_and_no_old_rule_of_its_own(aws_site, clock, capfd):
    set_up(aws_site, mac="198.51.100.4")
    assert aws_server(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 198.51.100.4\n"
        "aws: the firewall lets this Mac in on ssh (port 22), by 198.51.100.0/24 (home): nothing to do\n")
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups"]
    assert aws_site.calls("aws")[1][-2:] == ["--query", "SecurityGroups[].{GroupId:GroupId,IpPermissions:IpPermissions}"]
    assert aws_site.calls("osascript") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_adds_a_rule_for_the_macs_address_on_the_dialogs_allow(aws_site, clock, capfd):
    set_up(aws_site)
    aws_site.dialog(out=ALLOW)
    settings = aws_site.settings.read_bytes()
    assert aws_server(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 192.0.2.9\n"
        f"to add: 192.0.2.9/32 to {FIRST}, for ssh (port 22)\n"
        f"added 192.0.2.9/32 to {FIRST}\n"
        "aws: this Mac (192.0.2.9) is let in on ssh (port 22)\n")
    assert dialog_words(aws_site) == ["Let this Mac (192.0.2.9) in to virtual Miao aws on ssh (port 22)?", "Allow"]
    add = aws_site.calls("aws")[2]
    assert add[:6] == ["ec2", "authorize-security-group-ingress", "--region", "eu-north-1", "--group-id", FIRST]
    assert permissions(add) == [{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                                 "IpRanges": [{"CidrIp": "192.0.2.9/32", "Description": MARK}]}]
    assert add[-3:] == ["--output", "json", "--no-cli-pager"]
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups", "authorize-security-group-ingress"]
    assert aws_site.settings.read_bytes() == settings
    log = aws_site.log_text()
    for line in (f"aws let-me-in: to add 192.0.2.9/32 to {FIRST}\n", "aws let-me-in: the dialog's answer: Allow\n",
                 f"aws let-me-in: added 192.0.2.9/32 to {FIRST}\n"):
        assert line in log


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cancel_changes_nothing(aws_site, clock, capfd):
    set_up(aws_site, second=(OLD,))
    aws_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert aws_server(clock, "let-me-in") == 173
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups"]
    assert capfd.readouterr().err == "vmiao-server: not approved: the dialog was cancelled; nothing was done\n"


def test_adds_on_the_phones_code_without_a_dialog(aws_site, clock):
    set_up(aws_site)
    code = awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)
    assert aws_server(clock, "let-me-in", "--code", code) == 0
    assert aws_site.calls("osascript") == []
    assert "authorize-security-group-ingress" in aws_site.aws_verbs()


def test_a_wrong_code_changes_nothing(aws_site, clock):
    set_up(aws_site)
    assert aws_server(clock, "let-me-in", "--code", "000000") == 173
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_takes_off_its_own_old_rules_after_adding_the_new_one(aws_site, clock, capfd):
    set_up(aws_site, first=(HOME, OLDER), second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 192.0.2.9\n"
        f"to add: 192.0.2.9/32 to {FIRST}, for ssh (port 22)\n"
        f"to remove: 203.0.113.77/32 from {FIRST} (aws-server let-me-in 2027-01-13T09:00Z)\n"
        f"to remove: 203.0.113.5/32 from {SECOND} (aws-server let-me-in 2027-01-14T19:30Z)\n"
        f"added 192.0.2.9/32 to {FIRST}\n"
        f"removed 203.0.113.77/32 from {FIRST}\n"
        f"removed 203.0.113.5/32 from {SECOND}\n"
        "aws: this Mac (192.0.2.9) is let in on ssh (port 22)\n")
    assert dialog_words(aws_site) == [
        ("Let this Mac (192.0.2.9) in to virtual Miao aws on ssh (port 22), and remove 2 old firewall rules: "
         "203.0.113.77, added 13 January at 09:00 UTC, and 203.0.113.5, added yesterday at 19:30 UTC?"), "Allow"]
    assert aws_site.aws_verbs()[2:] == ["authorize-security-group-ingress", "revoke-security-group-ingress",
                                        "revoke-security-group-ingress"]
    first, second = aws_site.calls("aws")[3:]
    assert first[:6] == ["ec2", "revoke-security-group-ingress", "--region", "eu-north-1", "--group-id", FIRST]
    assert permissions(first) == [{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                                   "IpRanges": [{"CidrIp": "203.0.113.77/32"}]}]
    assert second[5] == SECOND
    assert permissions(second)[0]["IpRanges"] == [{"CidrIp": "203.0.113.5/32"}]
    assert f"aws let-me-in: removed 203.0.113.5/32 from {SECOND}\n" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_takes_off_a_rule_the_command_made_under_its_new_name_too(aws_site, clock, capfd):
    renamed = {"CidrIp": "203.0.113.77/32", "Description": "vmiao-server let-me-in 2027-01-13T09:00Z"}
    set_up(aws_site, first=(HOME, renamed), second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    out = capfd.readouterr().out
    assert "to remove: 203.0.113.77/32 from " + FIRST + " (vmiao-server let-me-in 2027-01-13T09:00Z)\n" in out
    assert "to remove: 203.0.113.5/32 from " + SECOND + " (aws-server let-me-in 2027-01-14T19:30Z)\n" in out
    assert aws_site.aws_verbs()[2:] == ["authorize-security-group-ingress", "revoke-security-group-ingress",
                                        "revoke-security-group-ingress"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_when_let_in_it_still_offers_to_remove_old_rules(aws_site, clock, capfd):
    set_up(aws_site, mac="198.51.100.4", second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    assert dialog_words(aws_site) == [
        ("Remove the firewall rule on virtual Miao aws that lets in 203.0.113.5, added by let-me-in yesterday at "
        "19:30 UTC?"), "Allow"]
    assert aws_site.aws_verbs()[2:] == ["revoke-security-group-ingress"]
    assert capfd.readouterr().out.endswith(
        f"removed 203.0.113.5/32 from {SECOND}\naws: this Mac (198.51.100.4) is let in on ssh (port 22)\n")


# The clock stands at 2027-01-15T08:00Z.
@pytest.mark.parametrize("words, said", [
    ("aws-server let-me-in 2027-01-15T07:10Z", "203.0.113.5, added by let-me-in today at 07:10 UTC"),
    ("aws-server let-me-in 2027-01-14T00:00Z", "203.0.113.5, added by let-me-in yesterday at 00:00 UTC"),
    ("aws-server let-me-in 2027-01-08T23:59Z", "203.0.113.5, added by let-me-in 8 January at 23:59 UTC"),
    ("aws-server let-me-in 2026-12-31T09:05Z", "203.0.113.5, added by let-me-in 31 December 2026 at 09:05 UTC"),
    ("aws-server let-me-in by hand", "203.0.113.5, added by let-me-in, when not known"),
    ("aws-server let-me-in 2027-02-30T09:00Z", "203.0.113.5, added by let-me-in, when not known"),
    ("aws-server let-me-in ", "203.0.113.5, added by let-me-in, when not known"),
    ("vmiao-server let-me-in 2027-01-14T00:00Z", "203.0.113.5, added by let-me-in yesterday at 00:00 UTC"),
    ("vmiao-server let-me-in by hand", "203.0.113.5, added by let-me-in, when not known"),
])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_dialog_says_when_the_old_rule_was_added(aws_site, clock, words, said):
    set_up(aws_site, mac="198.51.100.4", second=({"CidrIp": "203.0.113.5/32", "Description": words},))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    assert dialog_words(aws_site)[0] == f"Remove the firewall rule on virtual Miao aws that lets in {said}?"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_removing_several_old_rules_names_each_and_when(aws_site, clock):
    wide = {"CidrIp": "203.0.113.0/28", "Description": "aws-server let-me-in 2027-01-15T06:00Z"}
    set_up(aws_site, mac="198.51.100.4", first=(HOME, OLDER, wide), second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    assert dialog_words(aws_site)[0] == (
        "Remove 3 old firewall rules on virtual Miao aws: 203.0.113.77, added 13 January at 09:00 UTC, "
        "203.0.113.0/28, added today at 06:00 UTC, and 203.0.113.5, added yesterday at 19:30 UTC?")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_letting_in_and_removing_one_old_rule(aws_site, clock):
    set_up(aws_site, second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in") == 0
    assert dialog_words(aws_site)[0] == (
        "Let this Mac (192.0.2.9) in to virtual Miao aws on ssh (port 22), and remove the old firewall rule that "
        "lets in 203.0.113.5, added yesterday at 19:30 UTC?")


def test_keeps_its_own_rule_for_the_address_now_and_ranges_given_with_keep(aws_site, clock):
    here = {"CidrIp": "192.0.2.9/32", "Description": "aws-server let-me-in 2027-01-15T07:10Z"}
    set_up(aws_site, first=(here, OLDER), second=(OLD,))
    aws_site.dialog(out=ALLOW)
    assert aws_server(clock, "let-me-in", "--keep", "203.0.113.5/32") == 0
    assert aws_site.aws_verbs()[2:] == ["revoke-security-group-ingress"]
    assert permissions(aws_site.calls("aws")[2])[0]["IpRanges"] == [{"CidrIp": "203.0.113.77/32"}]


def test_never_touches_a_rule_it_did_not_add(aws_site, clock, capfd):
    odd = {"CidrIp": "203.0.113.9/32", "Description": "cafe \"$HOME\" \\ </script> café aws-server let-me-in"}
    set_up(aws_site, mac="198.51.100.4", first=(HOME, odd))
    assert aws_server(clock, "let-me-in") == 0
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups"]
    assert capfd.readouterr().out.endswith(": nothing to do\n")


def test_rules_for_other_ports_are_left_alone(aws_site, clock):
    web = ssh_rules({"CidrIp": "203.0.113.5/32", "Description": "aws-server let-me-in 2027-01-14T19:30Z"}, port=443)
    set_up(aws_site, mac="198.51.100.4", other=web)
    assert aws_server(clock, "let-me-in") == 0
    assert aws_site.aws_verbs() == ["describe-instances", "describe-security-groups"]


def test_a_dry_run_asks_no_ok_and_changes_nothing(aws_site, clock, capfd):
    set_up(aws_site, second=(OLD,))
    aws_site.aws_fails("authorize-security-group-ingress", 1, "DryRunOperation",
                       "Request would have succeeded, but DryRun flag is set.")
    aws_site.aws_fails("revoke-security-group-ingress", 1, "DryRunOperation",
                       "Request would have succeeded, but DryRun flag is set.")
    assert aws_server(clock, "let-me-in", "--dry-run") == 0
    out = capfd.readouterr().out
    assert out.endswith(
        f"to remove: 203.0.113.5/32 from {SECOND} (aws-server let-me-in 2027-01-14T19:30Z)\n"
        "dry run: AWS says it would add 192.0.2.9/32 and remove 203.0.113.5/32; nothing was changed\n")
    assert aws_site.calls("osascript") == []
    add, take = aws_site.calls("aws")[2:]
    assert "--dry-run" in add and "--dry-run" in take


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_says_what_aws_refused(aws_site, clock, capfd):
    set_up(aws_site)
    aws_site.aws_fails("authorize-security-group-ingress", 1, "UnauthorizedOperation",
                       "You are not authorized to perform this operation.")
    assert aws_server(clock, "let-me-in", "--dry-run") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to add the rule (UnauthorizedOperation): You are not authorized to perform this "
        "operation. The key may not change security groups until its owner allows "
        "ec2:AuthorizeSecurityGroupIngress.\n")


@pytest.mark.parametrize("mac", ["10.1.2.3", "192.168.0.7", "2001:db8::5", "100.64.0.1"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_address_that_is_not_one_public_ipv4_address(aws_site, clock, capfd, mac):
    set_up(aws_site, mac=mac)
    assert aws_server(clock, "let-me-in") == 183
    assert capfd.readouterr().err == (
        f"vmiao-server: the Mac's address now, {mac}, is not one public IPv4 address, so no rule is added for it: "
        "nothing was done\n")
    assert "authorize-security-group-ingress" not in aws_site.aws_verbs()


@pytest.mark.parametrize("keep", ["home", "203.0.113.5/33", "1.2.3.4; rm -rf /"])
def test_refuses_a_keep_that_is_not_an_address_range(aws_site, clock, capfd, keep):
    set_up(aws_site)
    assert aws_server(clock, "let-me-in", "--keep", keep) == 2
    assert "--keep" in capfd.readouterr().err
    assert aws_site.calls("aws") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_refused_add_takes_nothing_off(aws_site, clock, capfd):
    set_up(aws_site, second=(OLD,))
    aws_site.dialog(out=ALLOW)
    aws_site.aws_fails("authorize-security-group-ingress", 1, "UnauthorizedOperation",
                       "You are not authorized to perform this operation.")
    assert aws_server(clock, "let-me-in") == 174
    assert "revoke-security-group-ingress" not in aws_site.aws_verbs()
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to add the rule (UnauthorizedOperation): You are not authorized to perform this "
        "operation. The key may not change security groups until its owner allows "
        "ec2:AuthorizeSecurityGroupIngress.\n")
    assert "aws let-me-in: AWS refused to add 192.0.2.9/32 (UnauthorizedOperation)" in aws_site.log_text()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_refused_removal_after_the_add_says_the_rule_was_left(aws_site, clock, capfd):
    set_up(aws_site, second=(OLD,))
    aws_site.dialog(out=ALLOW)
    aws_site.aws_fails("revoke-security-group-ingress", 1, "UnauthorizedOperation",
                       "You are not authorized to perform this operation.")
    assert aws_server(clock, "let-me-in") == 174
    captured = capfd.readouterr()
    assert f"added 192.0.2.9/32 to {FIRST}\n" in captured.out
    assert captured.err == (
        "vmiao-server: AWS refused to remove 203.0.113.5/32 (UnauthorizedOperation): You are not authorized to "
        "perform this operation. The key may not change security groups until its owner allows "
        "ec2:RevokeSecurityGroupIngress. This Mac is let in; the old rule is left.\n")


def test_says_when_the_key_may_not_read_the_firewall(aws_site, clock, capfd):
    set_up(aws_site)
    aws_site.aws_fails("describe-security-groups", 1, "UnauthorizedOperation",
                       "You are not authorized to perform this operation.")
    assert aws_server(clock, "let-me-in") == 174
    assert capfd.readouterr().err.endswith("until its owner allows ec2:DescribeSecurityGroups.\n")


@pytest.mark.parametrize("answer", ['[{"GroupId": 7}]', '[{"GroupId": 7, "IpPermissions": []}]', '{"a": 1}'])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_answer_about_the_groups_it_does_not_know(aws_site, clock, capfd, answer):
    set_up(aws_site)
    aws_site.answer("describe-security-groups", 1, out=answer + "\n")
    assert aws_server(clock, "let-me-in") == 174
    assert capfd.readouterr().err.startswith(
        "vmiao-server: AWS's answer about the firewall is not in the form vmiao-server knows: ")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_that_aws_does_not_answer_as_a_dry_run_is_refused(aws_site, clock, capfd):
    set_up(aws_site)
    assert aws_server(clock, "let-me-in", "--dry-run") == 174
    assert capfd.readouterr().err == "vmiao-server: AWS refused to add the rule: (no DryRunOperation)\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_names_let_me_in_and_its_exit_code(clock, capfd):
    assert aws_server(clock, "--help") == 0
    out = capfd.readouterr().out
    assert "vmiao-server [--settings FILE] [--server NAME] let-me-in [--keep RANGE]... [--code CODE] [--dry-run]" in out
    assert "183  let-me-in: the Mac's address is not one public IPv4 address" in out
    assert "and remove the rules let-me-in added before" in " ".join(out.split())


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_firewall_names_let_me_in_for_a_mac_kept_out(aws_site, clock, capfd):
    (aws_site.test_dir / "answers" / "curl.out").write_text("192.0.2.9\n")
    aws_site.answer("describe-instances", 1, out=json.dumps([FIRST]) + "\n")
    aws_site.answer("describe-security-groups", 1, out=json.dumps(ssh_rules(HOME)) + "\n")
    assert aws_server(clock, "firewall") == 182
    assert ("aws: the firewall keeps this Mac out on ssh (port 22): run  vmiao-server let-me-in  (with an OK), or add "
            "192.0.2.9/32 in AWS's console\n") in capfd.readouterr().out
