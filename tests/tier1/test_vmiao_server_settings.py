"""Tier 1: the server's AWS keys in the shared settings file, read by servers.py and checked by vmiao-server."""
from decimal import Decimal
from pathlib import Path

import pytest

from servertools import awsserver, servers

AWS = """\
[project]
log = server log
known_hosts = known_hosts

[server aws]
address = 203.0.113.7
user = root
key = keys/id_example
aws_instance = i-0123456789abcdef0
aws_region = eu-north-1
aws_secret = aws-example
hourly_cost = 6.94 EUR

[server desk]
address = desk.example.test
user = ana
key = keys/desk
"""


def settings(tmp_path, text=AWS):
    path = tmp_path / "servers.conf"
    path.write_text(text, encoding="utf-8")
    return servers.read_settings(path, "vmiao-server")


def test_the_shared_reader_takes_the_aws_keys_and_gives_none_where_they_are_not(tmp_path):
    read = settings(tmp_path)["servers"]
    assert {key: read["aws"][key] for key in ("aws_instance", "aws_region", "aws_secret", "hourly_cost")} == {
        "aws_instance": "i-0123456789abcdef0", "aws_region": "eu-north-1", "aws_secret": "aws-example",
        "hourly_cost": "6.94 EUR"}
    assert [read["desk"][key] for key in ("aws_instance", "aws_region", "aws_secret", "hourly_cost")] == [None] * 4


def test_aws_server_reads_the_instance_region_secret_and_rate(tmp_path):
    server = settings(tmp_path)["servers"]["aws"]
    assert awsserver.aws_settings(server, "aws", Path("/s/servers.conf")) == {
        "instance": "i-0123456789abcdef0", "region": "eu-north-1", "secret": "aws-example",
        "rate": Decimal("6.94"), "currency": "EUR"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_server_without_its_aws_keys(tmp_path):
    server = settings(tmp_path)["servers"]["desk"]
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.aws_settings(server, "desk", Path("/s/servers.conf"))
    assert (caught.value.code, caught.value.message) == (
        170, ("vmiao-server: /s/servers.conf: [server desk] has no aws_instance, aws_region, aws_secret and hourly_cost: "
             "vmiao-server needs all four (see the README)"))


@pytest.mark.parametrize("line, message", [
    ("aws_instance = i-0123456789abcdef0", ("aws_instance '' is not an instance id: it is i- and hex digits, such as "
                                           "i-0123456789abcdef0")),
    ("aws_instance = --terminate", None),
    ("aws_instance = i-07181438 x", None),
    ("aws_instance = I-0718143871EDE1221X", None),
    ("aws_region = eu-north-1", "aws_region '' is not a region: it is letters, digits and '-', such as eu-north-1"),
    ("aws_region = --endpoint-url", None),
    ("aws_region = eu north 1", None),
    ("aws_secret = aws-example", ("aws_secret '' is not a secret set's name: it is letters, digits, '.', '_' and "
                                   "'-'")),
    ("aws_secret = ../secrets", None),
    ("hourly_cost = 6.94 EUR", "hourly_cost '' is not a cost: write a number and a currency, such as 6.94 EUR"),
    ("hourly_cost = 6,94 EUR", None),
    ("hourly_cost = EUR 6.94", None),
    ("hourly_cost = 6.94", None),
    ("hourly_cost = -1 EUR", None),
    ("hourly_cost = 6.94 euros", None),
])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_aws_key_of_the_wrong_form(tmp_path, line, message):
    key, value = line.split(" = ")
    if message is not None:   # the key given empty
        bad = AWS.replace(line, f"{key} =")
    else:
        good = {"aws_instance": "i-0123456789abcdef0", "aws_region": "eu-north-1", "aws_secret": "aws-example",
                "hourly_cost": "6.94 EUR"}[key]
        bad = AWS.replace(f"{key} = {good}", line)
    server = settings(tmp_path, bad)["servers"]["aws"]
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.aws_settings(server, "aws", Path("/s/servers.conf"))
    assert caught.value.code == 170
    shown = value if message is None else ""
    assert caught.value.message.startswith(f"vmiao-server: /s/servers.conf: [server aws] {key} '{shown}' is not ")
    if message is not None:
        assert caught.value.message == f"vmiao-server: /s/servers.conf: [server aws] {message}"
