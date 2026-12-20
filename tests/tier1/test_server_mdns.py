"""Tier 1: first-boot's step that turns multicast DNS off (Settled 171): when it is wanted, the words it says, the script it runs, and what is wrong
after it. The facts are first-boot's own: "mdns" is "yes" when our drop-in is there, "no" when it is not, and "resolved" is what
`systemctl is-active systemd-resolved` said. A read that says nothing of either (an older answer) wants no step."""
import os
import shlex

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import servermdns

FILE = "/etc/systemd/resolved.conf.d/server-tools-no-mdns.conf"


def facts(mdns="no", resolved="active"):
    return {"mdns": mdns, "resolved": resolved}


@pytest.mark.parametrize("given, wanted", [
    (facts(), True), (facts(mdns="yes"), False), (facts(resolved="inactive"), False), (facts(resolved="failed"), False),
    (facts(resolved=""), False), ({}, False), ({"mdns": "no"}, False), ({"resolved": "active"}, False)])
def test_the_step_is_wanted_when_resolved_runs_and_our_file_is_not_there(given, wanted):
    assert servermdns.wanted(given) is wanted


def test_the_dry_run_says_what_it_would_do():
    assert servermdns.would_line(facts()) == (
        f"would turn multicast DNS off: our file {FILE} (MulticastDNS=no), and restart systemd-resolved: nothing listens for it then")


def test_the_dialog_names_it():
    assert servermdns.question_part() == "turns multicast DNS off"


def test_the_script_writes_our_file_whole_and_restarts_resolved_and_says_it_is_done():
    lines = servermdns.script().splitlines()
    assert lines[0] == "mkdir -p /etc/systemd/resolved.conf.d"
    assert lines[1] == "printf '%s\\n' " + " ".join(shlex.quote(line) for line in servermdns.DROPIN_LINES) + f" > {FILE}"
    assert lines[2:] == ["systemctl restart systemd-resolved", "echo '@@did@@ mdns'"]


def test_the_file_says_it_is_ours_and_turns_multicast_dns_off():
    assert servermdns.DROPIN_LINES[1:] == ("[Resolve]", "MulticastDNS=no")
    assert servermdns.DROPIN_LINES[0].startswith("# server-tools' server-setup first-boot: multicast DNS off")


@pytest.mark.parametrize("given, wrong", [
    (facts(mdns="yes"), []), (facts(), ["multicast DNS is still on"]), (facts(resolved="inactive"), []), ({}, [])])
def test_after_the_change_what_is_wrong(given, wrong):
    assert servermdns.wrong(given) == wrong


def test_the_read_asks_for_the_two_facts_and_changes_nothing():
    assert "@@mdns@@" in servermdns.READ and "@@resolved@@" in servermdns.READ and FILE in servermdns.READ
    assert "is-active systemd-resolved" in servermdns.READ
    for word in ("restart", "tee", "> /", "mkdir", "rm "):
        assert word not in servermdns.READ
