"""Tier 1: the judgement of server-setup accept adds the checks of what a box shows to the network and of its clock (Settled 162 to 164): after all
the others, the exposure's five and then the clock's one, each only when the facts hold it."""
import copy
import os

import pytest
from test_server_accept_judge import EXPECTED, FACTS

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serveraccept, serverclock, serverexposure

EXPOSURE = ("@@sshd@@\npasswordauthentication no\npermitrootlogin prohibit-password\n@@keylogins@@\n2\n@@listening@@\n"
            'tcp   LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=1,fd=3))\n@@firewall@@\nStatus: active\n@@exposure_end@@\n')
CLOCK = "@@clock@@\n2026-12-19 12:23:15\n@@clockset@@\nTimezone=UTC\nNTP=no\n@@clock_end@@\n"


def judged(**changes):
    facts = copy.deepcopy(FACTS)
    facts.update(changes)
    return [tuple(check) for check in serveraccept.judge(facts, EXPECTED)]


def test_the_judgement_is_as_before_when_the_facts_hold_neither():
    plain = judged()
    assert [c[0] for c in plain][-2:] == ["the network links", "the radios"]


def test_the_exposure_checks_and_then_the_clock_check_come_last_when_the_facts_hold_them():
    exposure, clock = serverexposure.read_exposure(EXPOSURE), serverclock.read_clock(CLOCK)
    plain = judged()
    both = judged(exposure=exposure, clock=clock)
    assert both[:len(plain)] == plain
    assert both[len(plain):] == [tuple(c) for c in serverexposure.exposure_checks(exposure) + serverclock.clock_checks(clock)]
    assert len(both) == len(plain) + 6


def test_each_is_added_without_the_other():
    plain = judged()
    assert len(judged(clock=serverclock.read_clock(CLOCK))) == len(plain) + 1
    assert len(judged(exposure=serverexposure.read_exposure(EXPOSURE))) == len(plain) + 5
