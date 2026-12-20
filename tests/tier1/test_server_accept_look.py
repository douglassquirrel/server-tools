"""Tier 1: server-setup accept takes in the box's monthly look (qiang's Request 19, part 2; PLAN.md open question 114): its read asks for it after the
clock, before its own end marker; the facts hold it (`look`) only when the answer has its section; and the judgement adds its checks after all the others,
only when the facts hold it."""
import copy

import pytest
from test_server_accept_judge import EXPECTED, FACTS

from servertools import serveraccept, serverclock, serverexposure, serverlook

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
LITTLE = ("@@cpu@@ -\n@@cores@@ 2\n@@threads@@ 2\n@@release@@ \n@@kernel@@ \n@@memory@@ \n@@modules@@\n@@edac@@ 0\n@@card@@\n@@cuda@@ \n"
          "@@pci@@\n@@disks@@\n@@errors@@\n@@links@@\n@@radios@@\n")
CLOCK = "@@clock@@\n2026-12-19 12:23:15\n@@clockset@@\nTimezone=UTC\nNTP=no\n@@clock_end@@\n"
LOOK = ('@@look@@\n@@lookwork@@ /dev/nvme1n1p1\n@@lookfull@@ 41%\n@@lookroot@@ overlay\n@@lookcard@@\n43, 0, 0, 0\n@@lookxid@@ 0\n'
        '@@lookdisk@@ nvme0n1\n{"nvme_smart_health_information_log": {"percentage_used": 12, "temperature": 38}, "temperature": {"current": 38}}\n'
        "@@look_end@@\n")
END = "@@end@@\n"
LITTLE_FACTS = {"cpu": "-", "cores": 2, "threads": 2, "release": "", "kernel": "", "memory": None, "ecc": "", "modules": [], "edac": 0,
                "card": [], "cuda": "", "pci": [], "disks": [], "errors": [], "links": [], "radios": []}


def judged(**changes):
    facts = copy.deepcopy(FACTS)
    facts.update(changes)
    return [tuple(check) for check in serveraccept.judge(facts, EXPECTED)]


@WAITING
def test_the_read_asks_for_the_look_once_after_the_clock_and_before_its_own_end_marker():
    text = serveraccept.READ
    assert text.count(serverlook.READ) == 1
    assert text.index(serverexposure.READ) < text.index(serverclock.READ) < text.index(serverlook.READ) < text.index("echo @@end@@")
    assert text.rstrip().endswith("echo @@end@@")


@WAITING
def test_the_facts_hold_the_look_when_its_section_is_there():
    facts = serveraccept.read_accept(LITTLE + CLOCK + LOOK + END)
    assert facts == {**LITTLE_FACTS, "clock": serverclock.read_clock(CLOCK), "look": serverlook.read_look(LOOK)}
    assert facts["look"]["work"]["used"] == 41


def test_the_facts_have_no_look_when_the_answer_has_no_section():
    assert "look" not in serveraccept.read_accept(LITTLE + CLOCK + END)


def test_a_look_cut_short_is_left_out_of_the_facts():
    assert "look" not in serveraccept.read_accept(LITTLE + CLOCK + LOOK.replace("@@look_end@@\n", "") + END)


def test_the_judgement_is_as_before_when_the_facts_hold_no_look():
    assert [c[0] for c in judged()][-2:] == ["the network links", "the radios"]


@WAITING
def test_the_looks_checks_come_last_when_the_facts_hold_it():
    look, clock = serverlook.read_look(LOOK), serverclock.read_clock(CLOCK)
    plain = judged(clock=clock)
    with_look = judged(clock=clock, look=look)
    assert with_look[:len(plain)] == plain
    assert with_look[len(plain):] == [tuple(check) for check in serverlook.look_checks(look)]
    assert len(with_look) == len(plain) + 7


@WAITING
def test_the_look_is_added_without_the_clock_too():
    plain = judged()
    assert len(judged(look=serverlook.read_look(LOOK))) == len(plain) + 7
