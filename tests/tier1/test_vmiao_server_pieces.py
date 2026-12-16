"""Tier 1: vmiao-server's reading of AWS's answers, its state line, and its writing of the address and host key."""
import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from servertools import awsserver

UTC = timezone.utc
RUNNING = ('{"State": "running", "PublicIpAddress": "203.0.113.9", '
           '"LaunchTime": "2026-12-09T06:35:55+00:00"}')
NOW = datetime(2026, 12, 9, 14, 12, 0, tzinfo=UTC).timestamp()   # 7 h 36 min 5 s after the launch


def test_reads_the_state_address_and_launch_time():
    assert awsserver.read_instance(RUNNING) == {
        "state": "running", "address": "203.0.113.9", "since": datetime(2026, 12, 9, 6, 35, 55, tzinfo=UTC)}


def test_reads_a_stopped_instance_with_no_address():
    text = '{"State": "stopped", "PublicIpAddress": null, "LaunchTime": "2026-12-08T20:01:02Z"}'
    assert awsserver.read_instance(text) == {
        "state": "stopped", "address": None, "since": datetime(2026, 12, 8, 20, 1, 2, tzinfo=UTC)}


@pytest.mark.parametrize("text", [
    "", "null", "[]", "not json", '{"State": "running"}', ('{"State": "asleep", "PublicIpAddress": null, '
    '"LaunchTime": "2026-12-08T20:01:02Z"}'), ('{"State": "running", "PublicIpAddress": "-oProxy", '
    '"LaunchTime": "2026-12-08T20:01:02Z"}'), '{"State": "running", "PublicIpAddress": null, "LaunchTime": "yesterday"}',
])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_an_answer_it_does_not_know(text):
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.read_instance(text)
    assert caught.value.code == 174
    assert caught.value.message.startswith("vmiao-server: AWS's answer about the server is not in the form "
                                           "vmiao-server knows: ")


def test_says_a_running_server_s_address_time_and_cost():
    info = awsserver.read_instance(RUNNING)
    assert awsserver.state_line("aws", info, NOW, Decimal("6.94"), "EUR") == (
        "aws: running at 203.0.113.9 since 2026-12-09T06:35Z (7 h 36 min, about 52.74 EUR at 6.94 EUR an hour)")


def test_says_minutes_alone_under_an_hour():
    info = awsserver.read_instance(RUNNING)
    now = datetime(2026, 12, 9, 7, 1, 0, tzinfo=UTC).timestamp()
    assert awsserver.state_line("aws", info, now, Decimal("6.94"), "EUR") == (
        "aws: running at 203.0.113.9 since 2026-12-09T06:35Z (25 min, about 2.89 EUR at 6.94 EUR an hour)")


@pytest.mark.parametrize("state, address, line", [
    ("stopped", None, "aws: stopped"), ("stopping", "203.0.113.9", "aws: stopping"),
    ("pending", None, "aws: pending (starting)"), ("pending", "203.0.113.9", "aws: pending (starting) at 203.0.113.9"),
])
def test_says_other_states_with_no_cost(state, address, line):
    info = {"state": state, "address": address, "since": datetime(2026, 12, 9, 6, 35, 55, tzinfo=UTC)}
    assert awsserver.state_line("aws", info, NOW, Decimal("6.94"), "EUR") == line


def test_gives_the_state_as_json():
    info = awsserver.read_instance(RUNNING)
    assert json.loads(awsserver.state_json("aws", info, NOW, Decimal("6.94"), "EUR")) == {
        "server": "aws", "state": "running", "address": "203.0.113.9", "since": "2026-12-09T06:35:55Z",
        "minutes": 456, "cost": 52.74, "currency": "EUR"}


def test_gives_nulls_in_json_where_there_is_no_running_time():
    info = {"state": "stopped", "address": None, "since": datetime(2026, 12, 9, 6, 35, 55, tzinfo=UTC)}
    assert json.loads(awsserver.state_json("aws", info, NOW, Decimal("6.94"), "EUR")) == {
        "server": "aws", "state": "stopped", "address": None, "since": None, "minutes": None, "cost": None,
        "currency": "EUR"}


def test_reads_aws_s_error_code_and_words():
    err = ("\naws: [ERROR]: An error occurred (InsufficientInstanceCapacity) when calling the StartInstances "
           "operation: We currently do not have sufficient m5.large capacity.\n")
    assert awsserver.aws_error(err) == ("InsufficientInstanceCapacity",
                                        "We currently do not have sufficient m5.large capacity.")


def test_reads_an_error_with_no_operation():
    err = 'aws: [ERROR]: An error occurred (NoCredentials): Unable to locate credentials.\n'
    assert awsserver.aws_error(err) == ("NoCredentials", "Unable to locate credentials.")


def test_gives_the_last_line_of_an_error_it_does_not_know():
    assert awsserver.aws_error("something\n\ncould not connect to the endpoint URL\n\n") == (
        None, "could not connect to the endpoint URL")
    assert awsserver.aws_error("") == (None, "(it said nothing)")


SETTINGS = """\
# the shared settings
[project]
log = server-log
known_hosts = known_hosts

[server aws]
address = 203.0.113.9
user = root
aws_instance = i-0123456789abcdef0

[server other]
address = 203.0.113.9
"""


def test_writes_only_the_servers_address_line():
    assert awsserver.with_address(SETTINGS, "aws", "198.51.100.4") == SETTINGS.replace(
        "[server aws]\naddress = 203.0.113.9", "[server aws]\naddress = 198.51.100.4")


def test_keeps_the_form_of_the_address_line():
    text = SETTINGS.replace("address = 203.0.113.9\nuser", "  address:203.0.113.9   \nuser")
    assert awsserver.with_address(text, "aws", "198.51.100.4") == text.replace(
        "  address:203.0.113.9   \nuser", "  address:198.51.100.4   \nuser")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_to_write_when_the_section_has_no_single_address_line():
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.with_address(SETTINGS.replace("[server aws]\naddress = 203.0.113.9\n", "[server aws]\n"), "aws",
                               "198.51.100.4")
    assert (caught.value.code, caught.value.message) == (
        179, ("vmiao-server: the settings file has no one address line in [server aws] to write the new address in: "
             "write it there by hand, address = 198.51.100.4"))


KNOWN = """\
# a comment
203.0.113.9 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOld
203.0.113.99 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOther
[203.0.113.9]:2222 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPort
desk,203.0.113.9 ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ
|1|hashed= ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHashed
"""


def test_finds_the_keys_known_for_an_address():
    assert awsserver.known_keys(KNOWN, "203.0.113.9", 22) == {
        ("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIOld"), ("ssh-rsa", "AAAAB3NzaC1yc2EAAAADAQABAAABAQ")}
    assert awsserver.known_keys(KNOWN, "203.0.113.9", 2222) == {("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIPort")}
    assert awsserver.known_keys(KNOWN, "198.51.100.4", 22) == set()


def test_reads_the_keys_ssh_keyscan_prints_past_its_comment_lines():
    out = ("# 198.51.100.4:22 SSH-2.0-OpenSSH_9.6\n198.51.100.4 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOld\n"
           "[198.51.100.4]:2222 ssh-rsa AAAAB3Nza\n\n")
    assert awsserver.scanned_keys(out) == [("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIOld"), ("ssh-rsa", "AAAAB3Nza")]
    assert awsserver.scanned_keys("# only a comment\n") == []


def test_reads_aws_s_error_when_it_says_how_often_it_retried():
    # AWS's own words, from aws on 14 December 2026, 08:36Z (open question 83)
    err = ("aws: [ERROR]: An error occurred (InsufficientInstanceCapacity) when calling the StartInstances operation "
           "(reached max retries: 2): Insufficient capacity.\n")
    assert awsserver.aws_error(err) == ("InsufficientInstanceCapacity", "Insufficient capacity.")
