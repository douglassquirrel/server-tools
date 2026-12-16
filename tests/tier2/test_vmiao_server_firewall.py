"""Tier 2: vmiao-server firewall: whether the server's firewall lets this Mac in on its ssh port. Reads only."""
import json

import pytest
from conftest import STUBS

from servertools import awsserver

PERMISSIONS = json.dumps([{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                           "IpRanges": [{"CidrIp": "198.51.100.0/24", "Description": "home"},
                                        {"CidrIp": "203.0.113.5/32", "Description": "hotel wifi"}]}])


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def set_up(site, mac="198.51.100.4", permissions=PERMISSIONS):
    (site.test_dir / "answers" / "curl.out").write_text(mac + "\n")
    site.answer("describe-instances", 1, out='["sg-0123456789abcdef0", "sg-0fedcba9876543210"]\n')
    site.answer("describe-security-groups", 1, out=permissions + "\n")


def test_says_the_firewall_lets_this_mac_in_and_lists_the_ssh_rules(aws_site, clock, capfd):
    # the lookup asks over IPv4 only (-4): ssh to the server's address goes out over IPv4, and on a mobile network IPv4 and
    # IPv6 can leave by different addresses (14 December 2026: .46 over IPv4, .47 by default), so a rule for the
    # default one let nothing in
    set_up(aws_site)
    assert aws_server(clock, "firewall") == 0
    assert capfd.readouterr().out == (
        "the Mac's address now: 198.51.100.4\n"
        "aws: the firewall lets this Mac in on ssh (port 22), by 198.51.100.0/24 (home)\n"
        "rules for ssh (port 22):\n"
        "  198.51.100.0/24  home\n"
        "  203.0.113.5/32  hotel wifi\n")
    assert (aws_site.test_dir / "calls" / "curl").read_bytes().split(b"\0")[:-1] == [
        b"-4", b"-sS", b"-m", b"20", b"https://checkip.amazonaws.com"]
    [describe, groups] = aws_site.calls("aws")
    assert describe[-2:] == ["--query", "Reservations[0].Instances[0].SecurityGroups[].GroupId"]
    assert groups == ["ec2", "describe-security-groups", "--region", "eu-north-1", "--group-ids",
                      "sg-0123456789abcdef0", "sg-0fedcba9876543210", "--output", "json", "--no-cli-pager",
                      "--query", "SecurityGroups[].IpPermissions[]"]
    assert not aws_site.log.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_the_firewall_keeps_this_mac_out_and_what_to_add(aws_site, clock, capfd):
    set_up(aws_site, mac="192.0.2.9")
    assert aws_server(clock, "firewall") == 182
    assert capfd.readouterr().out.startswith(
        "the Mac's address now: 192.0.2.9\n"
        "aws: the firewall keeps this Mac out on ssh (port 22): run  vmiao-server let-me-in  (with an OK), or add "
        "192.0.2.9/32 in AWS's console\n")


def test_says_when_there_is_no_rule_for_ssh(aws_site, clock, capfd):
    set_up(aws_site, permissions="[]")
    assert aws_server(clock, "firewall") == 182
    assert capfd.readouterr().out.endswith("rules for ssh (port 22): none\n")


def test_a_rule_without_a_description_is_said_so(aws_site, clock, capfd):
    set_up(aws_site, permissions=json.dumps([{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                                              "IpRanges": [{"CidrIp": "198.51.100.0/24"}]}]))
    assert aws_server(clock, "firewall") == 0
    assert capfd.readouterr().out.endswith("  198.51.100.0/24  (no description)\n")


def test_gives_it_as_json(aws_site, clock, capfd):
    set_up(aws_site)
    assert aws_server(clock, "firewall", "--json") == 0
    assert json.loads(capfd.readouterr().out) == {
        "server": "aws", "mac_address": "198.51.100.4", "port": 22, "let_in": True, "by": "198.51.100.0/24",
        "rules": [{"range": "198.51.100.0/24", "description": "home"},
                  {"range": "203.0.113.5/32", "description": "hotel wifi"}]}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_when_the_key_may_not_read_the_firewall(aws_site, clock, capfd):
    set_up(aws_site)
    aws_site.aws_fails("describe-security-groups", 1, "UnauthorizedOperation",
                       "You are not authorized to perform this operation.")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to read the server's firewall (UnauthorizedOperation): You are not authorized to "
        "perform this operation. The key may not read security groups until its owner allows "
        "ec2:DescribeSecurityGroups.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_says_when_the_macs_address_cannot_be_found(aws_site, clock, capfd):
    set_up(aws_site)
    (aws_site.test_dir / "answers" / "curl.exit").write_text("6")
    (aws_site.test_dir / "answers" / "curl.out").write_text("")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: the Mac's public address could not be found (curl exit 6, from https://checkip.amazonaws.com): "
        "check the network\n")
    assert aws_site.calls("aws") == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_answer_that_is_not_an_address_is_refused(aws_site, clock, capfd):
    set_up(aws_site, mac="<html>")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err.startswith("vmiao-server: the Mac's public address could not be found (")


def test_uses_the_servers_own_ssh_port(aws_site, clock, capfd):
    aws_site.settings.write_text(aws_site.settings.read_text().replace("user = root\n", "user = root\nport = 2222\n"))
    aws_site.known_hosts.write_text("[203.0.113.7]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKnownServerKey\n")
    set_up(aws_site)
    assert aws_server(clock, "firewall") == 182
    assert "keeps this Mac out on ssh (port 2222)" in capfd.readouterr().out
    assert STUBS.exists()
