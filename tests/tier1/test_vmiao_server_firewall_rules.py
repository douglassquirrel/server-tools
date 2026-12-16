"""Tier 1: vmiao-server's reading of the server's firewall rules for its ssh port, and whether they let an address in."""
import json

import pytest

from servertools import awsserver

PERMISSIONS = json.dumps([
    {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
     "IpRanges": [{"CidrIp": "198.51.100.0/24", "Description": "home"}, {"CidrIp": "203.0.113.5/32"}],
     "Ipv6Ranges": [{"CidrIpv6": "2001:db8::/32", "Description": "home v6"}]},
    {"IpProtocol": "tcp", "FromPort": 8000, "ToPort": 8100, "IpRanges": [{"CidrIp": "192.0.2.0/24"}],
     "Ipv6Ranges": []},
    {"IpProtocol": "udp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": "192.0.2.7/32"}]},
    {"IpProtocol": "-1", "IpRanges": [{"CidrIp": "10.0.0.0/8", "Description": "inside"}]},
])


def test_lists_the_rules_that_cover_the_ssh_port():
    assert awsserver.firewall_rules(PERMISSIONS, 22) == [
        ("198.51.100.0/24", "home"), ("203.0.113.5/32", ""), ("2001:db8::/32", "home v6"), ("10.0.0.0/8", "inside")]


def test_a_rule_over_a_range_of_ports_covers_a_port_inside_it():
    assert awsserver.firewall_rules(PERMISSIONS, 8080) == [("192.0.2.0/24", ""), ("10.0.0.0/8", "inside")]


@pytest.mark.parametrize("address, rule", [("198.51.100.77", "198.51.100.0/24"), ("203.0.113.5", "203.0.113.5/32"),
                                           ("2001:db8::1", "2001:db8::/32"), ("203.0.113.6", None),
                                           ("192.0.2.7", None)])
def test_finds_the_rule_that_lets_an_address_in(address, rule):
    assert awsserver.letting_in(awsserver.firewall_rules(PERMISSIONS, 22), address) == rule


@pytest.mark.parametrize("text", ["", "null", "{}", '[{"IpProtocol": "tcp"}]', "not json"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_answer_not_in_awss_form(text):
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.firewall_rules(text, 22)
    assert caught.value.code == 174
    assert caught.value.message.startswith("vmiao-server: AWS's answer about the firewall is not in the form vmiao-server "
                                           "knows: ")
