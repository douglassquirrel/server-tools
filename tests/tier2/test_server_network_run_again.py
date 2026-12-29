"""Tier 2: `network off` and `network reopen` run a second time, as they say themselves, write the set-up window's record where the first run could not; and `reopen` comes to its end without systemd-networkd and beside a radio that is off by its own
switch (gardener's Request 117, point 4; PLAN.md, Settled 353). The invented machine is that of the network off tests."""
import pytest
from test_server_network_off import LINKS, MODULES, WINDOW, machine, off  # noqa: F401
from test_server_network_reopen import LATER, WORD, reopen, said

from servertools import servernetworkoff

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
OPENED = "opened=2027-01-14T08:00:00Z\nlimit=2027-01-16T08:00:00Z\n"
CLOSED, REOPENED = "closed=2027-01-15T08:00:00Z\n", "reopened=2027-01-15T08:10:00Z\n"


@pytest.fixture
def part_way(machine, capfd):  # noqa: F811
    """A machine whose first network off left a link up, which went down by itself after it: all is closed, and the record does not say so."""
    machine.write(WINDOW, OPENED)
    machine.put("ip.stuck")
    assert off() == 239 and machine.read(WINDOW) == OPENED
    for name in ("eth0", "wlan0"):
        machine.write(f"sys/class/net/{name}/flags", "0x1002\n")
    for name in ("ip.addr", "ip.route", "ip.route6"):
        machine.put(name)
    capfd.readouterr()
    return machine


@WAITING
def test_off_run_again_writes_the_closing_that_is_missing(part_way, capfd):
    assert off() == 0
    assert part_way.read(WINDOW) == OPENED + CLOSED
    assert capfd.readouterr().out.splitlines()[-1] == "server-setup: here: network off: everything is closed already; the set-up window's record did not say so: its closing is written now"


@WAITING
def test_a_dry_run_says_that_it_would(part_way, capfd):
    assert off("--dry-run") == 0
    assert part_way.read(WINDOW) == OPENED
    assert capfd.readouterr().out.splitlines()[-2:] == ["server-setup: here: network off: everything is closed already; the set-up window's record does not say so: would write its closing",
                                                        "server-setup: here: network off: --dry-run: nothing was changed"]


def test_a_closing_that_is_there_keeps_its_time(machine):  # noqa: F811
    """(A control.)"""
    machine.write(WINDOW, OPENED)
    assert off() == 0
    machine.write(WINDOW, OPENED + "closed=2027-01-15T07:00:00Z\n")
    assert off() == 0
    assert machine.read(WINDOW) == OPENED + "closed=2027-01-15T07:00:00Z\n"


@pytest.fixture
def closed(machine, capfd):  # noqa: F811
    machine.write(WINDOW, OPENED)
    assert off() == 0
    machine.typed, machine.asked = [WORD], []
    capfd.readouterr()
    return machine


@WAITING
def test_reopen_run_again_writes_the_reopening_that_is_missing(closed, capfd, monkeypatch):
    real = servernetworkoff._write

    def full(path, text):
        if path == f"/{WINDOW}":
            raise servernetworkoff._Failed(f"{path} cannot be written: No space left on device")
        real(path, text)
    monkeypatch.setattr(servernetworkoff, "_write", full)
    assert reopen() == 239 and closed.read(WINDOW) == OPENED + CLOSED
    monkeypatch.setattr(servernetworkoff, "_write", real)
    capfd.readouterr()
    assert reopen() == 0
    assert closed.read(WINDOW) == OPENED + REOPENED
    lines, _ = said(capfd)
    assert lines == ["nothing network off did is left; the set-up window's record did not say so: the reopening is written now", "restart now, so that the links come up and the radios and their modules are loaded"]


@WAITING
def test_and_after_the_long_line_of_last_resort(closed):
    for path in (MODULES, LINKS):
        (closed.root / path).unlink()
    for number in (0, 1):
        closed.write(f"sys/class/rfkill/rfkill{number}/soft", "0\n")
    assert reopen() == 0 and closed.asked == []
    assert closed.read(WINDOW) == OPENED + REOPENED


@WAITING
def test_reopen_goes_on_where_networkd_does_not_run(closed, capfd):
    """A machine that NetworkManager runs alone: `networkctl reload` ends with 1 there, each time, as seen on a real one."""
    closed.put("networkctl.code", "1")
    closed.put("networkctl.err", "Failed to issue io.systemd.Network.Reload() varlink call: Connection refused\n")
    assert reopen() == 0
    lines, err = said(capfd)
    assert "note: networkctl: Failed to issue io.systemd.Network.Reload() varlink call: Connection refused" in lines and err == ""
    assert closed.read(WINDOW) == OPENED + REOPENED


@WAITING
def test_and_beside_a_radio_that_is_off_by_its_own_switch(closed, capfd):
    """Only the block by software is network off's."""
    closed.write("sys/class/rfkill/rfkill0/hard", "1\n")
    assert reopen() == 0
    lines, _ = said(capfd)
    assert "ok: the radio phy0 (wlan): not blocked, but off by its own switch or in the BIOS (expected not blocked)" in lines
    assert closed.read(WINDOW) == OPENED + REOPENED


def test_a_network_manager_that_does_not_turn_on_is_still_a_failure(closed, capfd):
    """(A control.)"""
    closed.put("systemctl.code", "0")
    closed.put("nmcli.code", "1")
    assert reopen() == 239 and "run network reopen again" in said(capfd)[1]
    assert LATER and closed.read(WINDOW) == OPENED + CLOSED
