"""Tier 1: server-setup accept takes in what a box shows to the network and its clock (Settled 162 to 164; qiang's mails of 19 December 2026):
its read asks for both, before its own end marker; the facts it reads hold them (`exposure`, `clock`) only when the answer has their sections; and
the judgement adds their checks after all the others, only when the facts hold them."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serveraccept, serverclock, serverexposure

LITTLE = ("@@cpu@@ -\n@@cores@@ 2\n@@threads@@ 2\n@@release@@ \n@@kernel@@ \n@@memory@@ \n@@modules@@\n@@edac@@ 0\n@@card@@\n@@cuda@@ \n"
          "@@pci@@\n@@disks@@\n@@errors@@\n@@links@@\n@@radios@@\n")
EXPOSURE = ("@@sshd@@\npasswordauthentication no\npermitrootlogin prohibit-password\n@@keylogins@@\n2\n@@listening@@\n"
            'tcp   LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=1,fd=3))\n@@firewall@@\nStatus: active\n@@exposure_end@@\n')
CLOCK = "@@clock@@\n2026-12-19 12:23:15\n@@clockset@@\nTimezone=UTC\nNTP=no\n@@clock_end@@\n"
END = "@@end@@\n"
LITTLE_FACTS = {"cpu": "-", "cores": 2, "threads": 2, "release": "", "kernel": "", "memory": None, "ecc": "", "modules": [], "edac": 0,
                "card": [], "cuda": "", "pci": [], "disks": [], "errors": [], "links": [], "radios": []}


def test_the_read_asks_for_both_before_its_own_end_marker():
    text = serveraccept.READ
    assert text.count(serverexposure.READ) == 1 and text.count(serverclock.READ) == 1
    assert text.index(serverexposure.READ) < text.index(serverclock.READ) < text.index("echo @@end@@")
    assert text.rstrip().endswith("echo @@end@@")


def test_the_facts_hold_the_exposure_and_the_clock_when_their_sections_are_there():
    facts = serveraccept.read_accept(LITTLE + EXPOSURE + CLOCK + END)
    assert facts == {**LITTLE_FACTS, "exposure": serverexposure.read_exposure(EXPOSURE), "clock": serverclock.read_clock(CLOCK)}
    assert facts["exposure"]["keylogins"] == 2 and facts["clock"]["timezone"] == "UTC"


def test_the_facts_have_neither_when_the_answer_has_neither_section():
    assert serveraccept.read_accept(LITTLE + END) == LITTLE_FACTS


def test_the_facts_have_only_what_the_answer_has():
    assert "clock" not in serveraccept.read_accept(LITTLE + EXPOSURE + END)
    assert "exposure" not in serveraccept.read_accept(LITTLE + CLOCK + END)


def test_a_section_cut_short_is_left_out_of_the_facts():
    facts = serveraccept.read_accept(LITTLE + EXPOSURE.replace("@@exposure_end@@\n", "") + CLOCK + END)
    assert "exposure" not in facts and "clock" in facts
