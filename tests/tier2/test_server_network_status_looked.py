"""Tier 2: `server-setup network status` shows that a machine is closed, so it never says "none" where it could not look (gardener's reading of the stand-ins, 27 December 2026, 1; PLAN.md, Settled 331). The part of its script that looks is run here by the real sh, with stand-ins for ss, journalctl and nft (tests/stubs/netstatus)
that say something, fail, or are not there."""
import os
import subprocess

import pytest
from conftest import STUBS

from servertools import serverexposure, servernetworkstatus

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


CLOSED = {"ss": "", "journalctl": "kernel: Linux version 7\n", "nft": "table inet server-tools-block\n"}
CONNECTIONS, STARTED, OUT = "connections with other machines", "the network since this start", "what tried to get out since this start"


@pytest.fixture
def looked(tmp_path, monkeypatch):
    """What the three looks come to: {what: (found, verdict)}; given {program: what it says, or the code it fails with, or None where it is not there}."""
    programs, says = tmp_path / "programs", tmp_path / "says"
    programs.mkdir()
    says.mkdir()

    def look(reopened=False, **given):
        for name, said in {**CLOSED, **given}.items():
            if said is not None:
                (programs / name).symlink_to(STUBS / "netstatus" / name)
                (says / f"{name}.{'code' if isinstance(said, int) else 'out'}").write_text(str(said), encoding="utf-8")
        done = subprocess.run(["sh", "-c", "set -u\nroot=$1\n" + servernetworkstatus._MORE, "sh", str(tmp_path)], env={"PATH": f"{programs}:/usr/bin:/bin", "NETSTATUS_TEST": str(says)}, capture_output=True, text=True, check=True)
        assert done.stderr == "" and "@@done@@" in done.stdout
        facts = servernetworkstatus.read_looks(done.stdout)
        return {check.looked: (check.found, check.verdict) for check in servernetworkstatus.look_checks(facts, reopened)}
    assert os.access(STUBS / "netstatus" / "ss", os.X_OK)
    return look


def test_a_closed_machine_that_was_looked_at_is_ok(looked):
    assert looked() == {CONNECTIONS: ("none", "ok"), STARTED: ("no address was taken", "ok"), OUT: ("nothing", "ok")}


@pytest.mark.parametrize("ss, why", [(1, "ss: for the test"), (None, "ss")])
def test_connections_that_cannot_be_listed_are_not_none(looked, ss, why):
    found, verdict = looked(ss=ss)[CONNECTIONS]
    assert found.startswith("could not be looked at (") and why in found and verdict == "not ok"


@pytest.mark.parametrize("journal", [1, None, ""])
def test_a_journal_that_says_nothing_of_this_start_is_no_word_on_it(looked, journal):
    """It ends with 0 and says nothing where its files are not there or cannot be read."""
    found = looked(journalctl=journal)
    assert found[STARTED] == ("could not be looked at (the journal has no line of this start)", "not ok")
    assert found[OUT] == ("could not be looked at (the journal has no line of the kernel's since this start)", "not ok")


@pytest.mark.parametrize("nft", [1, None])
def test_nor_is_a_block_that_could_not_be_asked_about(looked, nft):
    assert looked(nft=nft)[OUT] == ("not known: whether server-setup block is on cannot be asked (nft)", "to note")


@pytest.mark.parametrize("line", ["eth0: DHCPv4 address 192.168.1.5/24, gateway 192.168.1.1 acquired from 192.168.1.1", "<info>  [1798300000.1] dhcp4 (wlp3s0): state changed new lease, address=192.168.1.5"])
def test_an_address_that_either_program_took_is_named(looked, line):
    """Ubuntu Server has systemd-networkd, a desktop NetworkManager."""
    found, verdict = looked(journalctl=f"one\n{line}\n")[STARTED]
    assert line in found and verdict == "not ok"


def test_after_the_network_was_opened_again_it_is_a_note(looked):
    assert looked(reopened=True, journalctl="")[STARTED] == ("could not be looked at (the journal has no line of this start)", "to note")


def test_what_was_found_is_said_as_before(looked):
    found = looked(ss="tcp 0 0 192.168.1.5:22 192.168.1.9:50000\n", journalctl="a\nSERVER-TOOLS-BLOCKED IN= OUT=eth0 one\nSERVER-TOOLS-BLOCKED IN= OUT=eth0 two\n")
    assert found[CONNECTIONS] == ("1: 192.168.1.5:22 with 192.168.1.9:50000", "not ok") and found[OUT] == ("2, the last: SERVER-TOOLS-BLOCKED IN= OUT=eth0 two", "not ok")


# What listens (seen on a real machine on 27 December 2026, with ss taken away: "nothing listens on 22/tcp: ssh is not running")

LISTENS, LOCAL = "what listens on the network", "what listens on this machine only"


@pytest.fixture
def listening(tmp_path):
    """What the look at the listeners comes to, by the script that `accept` and `network status` share."""
    def look(**given):
        programs, says = tmp_path / "programs", tmp_path / "says"
        programs.mkdir()
        says.mkdir()
        for name, said in given.items():
            (programs / name).symlink_to(STUBS / "netstatus" / name)
            (says / f"{name}.{'code' if isinstance(said, int) else 'out'}").write_text(str(said), encoding="utf-8")
        done = subprocess.run(["sh", "-c", "set -u\n" + serverexposure.READ], env={"PATH": f"{programs}:/usr/bin:/bin", "NETSTATUS_TEST": str(says)}, capture_output=True, text=True, check=True)
        assert done.stderr == ""
        return {check.looked: (check.found, check.verdict) for check in serverexposure.exposure_checks(serverexposure.read_exposure(done.stdout))}
    return look


@WAITING
@pytest.mark.parametrize("given, why", [({"ss": 1}, "ss: for the test"), ({}, "ss")])
def test_listeners_that_cannot_be_listed_are_not_none(listening, given, why):
    found = listening(**given)
    for what, verdict in ((LISTENS, "not ok"), (LOCAL, "to note")):
        assert found[what][0].startswith("could not be looked at (") and why in found[what][0] and found[what][1] == verdict


def test_listeners_that_were_listed_are_said_as_before(listening):
    found = listening(ss='tcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=812,fd=3))\ntcp LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*\n')
    assert (found[LISTENS], found[LOCAL]) == (("ssh only", "ok"), ("tcp 127.0.0.53:53", "to note"))


def test_that_nothing_listens_is_said_where_ss_says_so(listening):
    found = listening(ss="")
    assert (found[LISTENS], found[LOCAL]) == (("nothing listens on 22/tcp: ssh is not running", "to note"), ("nothing", "to note"))
