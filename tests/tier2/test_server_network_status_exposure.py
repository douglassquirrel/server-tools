"""Tier 1: server-setup network status takes in what a box shows to the network and its clock (Settled 162 to 164; qiang's mails of 19 December
2026): its read asks for both, before its own end marker; its facts hold them (`exposure`, `clock`) only when the answer has their sections; and its
checks add theirs after all the others, only when the facts hold them."""
import os

import pytest
from test_server_network import CLOSED, NOW

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverclock, serverexposure, servernetworkstatus

EXPOSURE = ("@@sshd@@\npasswordauthentication no\npermitrootlogin prohibit-password\n@@keylogins@@\n2\n@@listening@@\n"
            'tcp   LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=1,fd=3))\n@@firewall@@\nStatus: active\n@@exposure_end@@\n')
CLOCK = "@@clock@@\n2026-12-19 12:23:15\n@@clockset@@\nTimezone=UTC\nNTP=no\n@@clock_end@@\n"


def with_parts(*parts):
    return CLOSED.replace("@@done@@\n", "".join(parts) + "@@done@@\n")


def test_the_read_asks_for_both_before_its_own_end_marker():
    text = servernetworkstatus.READ
    assert text.count(serverexposure.READ) == 1 and text.count(serverclock.READ) == 1
    assert text.index(serverexposure.READ) < text.index(serverclock.READ) < text.index("echo @@done@@")
    assert text.rstrip().endswith("echo @@done@@")


def test_the_facts_hold_the_exposure_and_the_clock_when_their_sections_are_there():
    plain = servernetworkstatus.read_status(CLOSED)
    facts = servernetworkstatus.read_status(with_parts(EXPOSURE, CLOCK))
    assert facts == {**plain, "exposure": serverexposure.read_exposure(EXPOSURE), "clock": serverclock.read_clock(CLOCK)}
    assert facts["exposure"]["keylogins"] == 2 and facts["clock"]["ntp"] == "no"


def test_the_facts_have_neither_when_the_answer_has_neither_section():
    facts = servernetworkstatus.read_status(CLOSED)
    assert "exposure" not in facts and "clock" not in facts


def test_the_facts_have_only_what_the_answer_has():
    assert "clock" not in servernetworkstatus.read_status(with_parts(EXPOSURE))
    assert "exposure" not in servernetworkstatus.read_status(with_parts(CLOCK))


def test_the_checks_end_with_the_exposures_five_and_the_clocks_one_when_the_facts_hold_them():
    plain = servernetworkstatus.status_checks(servernetworkstatus.read_status(CLOSED), NOW)
    facts = servernetworkstatus.read_status(with_parts(EXPOSURE, CLOCK))
    both = servernetworkstatus.status_checks(facts, NOW)
    assert both[:len(plain)] == plain
    assert both[len(plain):] == serverexposure.exposure_checks(facts["exposure"]) + serverclock.clock_checks(facts["clock"])
    assert len(both) == len(plain) + 6


def test_each_is_added_without_the_other():
    plain = servernetworkstatus.status_checks(servernetworkstatus.read_status(CLOSED), NOW)
    assert len(servernetworkstatus.status_checks(servernetworkstatus.read_status(with_parts(CLOCK)), NOW)) == len(plain) + 1
    assert len(servernetworkstatus.status_checks(servernetworkstatus.read_status(with_parts(EXPOSURE)), NOW)) == len(plain) + 5
