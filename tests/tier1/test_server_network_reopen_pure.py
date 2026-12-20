"""Tier 1: what network reopen and network status read and write about a network that was closed and is open again (qiang's Request 18; Settled 170):
the window's record with its reopening, the checks of a network open again, and the checks of what reopen itself changes before the restart."""
import pytest

from servertools import servernetwork, servernetworkstatus

NOW = 1_800_000_000.0   # 2027-01-15T08:00:00Z
WAIT = "waiting for the code"


def facts(**changes):
    base = {"links": [{"name": "eth0", "up": True, "wifi": False, "driver": "r8169", "addresses": ["192.0.2.5/24"]}],
            "radios": [{"name": "phy0", "type": "wlan", "blocked": False}], "routes": ["default via 192.0.2.1 dev eth0 proto dhcp"],
            "modules": ["bluetooth", "btusb", "cfg80211"], "loaded": set(), "kept": set(), "kept_down": False, "image_open": False}
    return {**base, **changes}


def said(checks):
    return [(check.looked, check.expected, check.found, check.verdict) for check in checks]


# The window's record

@pytest.mark.parametrize("before, after", [
    ("opened=2027-01-12T08:00:00Z\nlimit=2027-01-15T08:00:00Z\nclosed=2027-01-14T10:00:00Z\n",
     "opened=2027-01-12T08:00:00Z\nlimit=2027-01-15T08:00:00Z\nreopened=2027-01-15T08:00:00Z\n"),
    ("", "reopened=2027-01-15T08:00:00Z\n"),
    ("opened=2027-01-12T08:00:00Z\nreopened=2027-01-14T10:00:00Z\n", "opened=2027-01-12T08:00:00Z\nreopened=2027-01-15T08:00:00Z\n")])
def test_the_reopening_is_written_and_the_closing_taken_out(before, after):
    assert servernetwork.reopen_window(before, NOW) == after


def test_closing_again_takes_the_reopening_out():
    before = "opened=2027-01-12T08:00:00Z\nlimit=2027-01-15T08:00:00Z\nreopened=2027-01-14T10:00:00Z\n"
    assert servernetwork.close_window(before, NOW) == "opened=2027-01-12T08:00:00Z\nlimit=2027-01-15T08:00:00Z\nclosed=2027-01-15T08:00:00Z\n"


# A network that is open again, as network status shows it

def test_a_network_open_again_is_judged_as_open():
    assert said(servernetwork.open_checks(facts())) == [
        ("the link eth0", "up, with an address", "up, 192.0.2.5/24", "ok"),
        ("the radio phy0 (wlan)", "on", "on", "ok"),
        ("the default route", "one", "default via 192.0.2.1 dev eth0 proto dhcp", "ok"),
        ("the Wi-Fi and Bluetooth modules", "free to load", "free to load", "ok"),
        ("the links at the next start", "free to come up", "free to come up", "ok")]


def test_what_is_still_closed_is_not_ok_when_it_should_be_open():
    closed = facts(links=[{"name": "eth0", "up": False, "wifi": False, "driver": "r8169", "addresses": []}],
                   radios=[{"name": "phy0", "type": "wlan", "blocked": True}], routes=[], kept={"btusb", "cfg80211"}, kept_down=True)
    assert said(servernetwork.open_checks(closed)) == [
        ("the link eth0", "up, with an address", "down, no address", "not ok"),
        ("the radio phy0 (wlan)", "on", "blocked", "not ok"),
        ("the default route", "one", "none", "not ok"),
        ("the Wi-Fi and Bluetooth modules", "free to load", "kept from loading: btusb, cfg80211", "not ok"),
        ("the links at the next start", "free to come up", "kept down", "not ok")]


# What reopen changes before the restart

def test_what_reopen_changes_is_judged_before_the_restart():
    still_down = facts(links=[{"name": "eth0", "up": False, "wifi": False, "driver": "r8169", "addresses": []}], routes=[])
    assert said(servernetwork.reopened_checks(still_down, image_there=False)) == [
        ("the radio phy0 (wlan)", "not blocked", "not blocked", "ok"),
        ("the Wi-Fi and Bluetooth modules", "free to load at the next start", "free to load at the next start", "ok"),
        ("the links at the next start", "free to come up", "free to come up", "ok")]


@pytest.mark.parametrize("changes, image, looked, found", [
    ({"radios": [{"name": "phy0", "type": "wlan", "blocked": True}]}, False, "the radio phy0 (wlan)", "blocked"),
    ({"kept": {"btusb"}}, False, "the Wi-Fi and Bluetooth modules", "kept from loading: btusb"),
    ({"kept_down": True}, False, "the links at the next start", "kept down"),
    ({}, True, "the links at the next start", "kept down in the boot image")])
def test_what_reopen_could_not_change_is_not_ok(changes, image, looked, found):
    [check] = [check for check in servernetwork.reopened_checks(facts(**changes), image_there=image) if check.verdict == "not ok"]
    assert (check.looked, check.found) == (looked, found)


# The window, as network status reads it

def test_a_reopened_window_reads_as_open_again():
    window = {"opened": "2027-01-12T08:00:00Z", "limit": "2027-01-15T09:00:00Z", "reopened": "2027-01-15T07:00:00Z"}
    status = {**facts(), "connections": [], "started": [], "block": False, "blocked": 0, "last_blocked": "", "window": window}
    checks = servernetworkstatus.status_checks(status, NOW)
    assert ("the link eth0", "up, with an address", "up, 192.0.2.5/24", "ok") in said(checks)
    assert ("the set-up window", "open again", "reopened at 2027-01-15T07:00:00Z", "ok") in said(checks)
    assert [check.verdict for check in checks if check.verdict == "not ok"] == []


def test_a_window_closed_after_a_reopening_is_judged_as_closed():
    window = {"opened": "2027-01-12T08:00:00Z", "reopened": "2027-01-14T07:00:00Z", "closed": "2027-01-15T07:00:00Z"}
    closed = facts(links=[{"name": "eth0", "up": False, "wifi": False, "driver": "r8169", "addresses": []}], routes=[],
                   radios=[{"name": "phy0", "type": "wlan", "blocked": True}], kept={"bluetooth", "btusb", "cfg80211"}, kept_down=True)
    status = {**closed, "connections": [], "started": [], "block": False, "blocked": 0, "last_blocked": "", "window": window}
    checks = servernetworkstatus.status_checks(status, NOW)
    assert ("the set-up window", "closed", "closed at 2027-01-15T07:00:00Z", "ok") in said(checks)
    assert ("the link eth0", "down, no address", "down, no address", "ok") in said(checks)


# Found on the Lima circle try, 20 December 2026: after a reopening and a restart an address was taken, as it should be, and network status said NOT OK.

@pytest.mark.xfail(strict=True, reason=WAIT)
@pytest.mark.parametrize("started, found, verdict", [
    (["eth0: DHCPv4 address 192.0.2.5/24, gateway 192.0.2.1 acquired from 192.0.2.1"],
     "an address was taken: eth0: DHCPv4 address 192.0.2.5/24, gateway 192.0.2.1 acquired from 192.0.2.1", "ok"),
    ([], "no address was taken", "to note")])
def test_an_address_taken_since_the_start_is_expected_when_the_network_was_reopened(started, found, verdict):
    window = {"opened": "2027-01-12T08:00:00Z", "reopened": "2027-01-15T07:00:00Z"}
    status = {**facts(), "connections": [], "started": started, "block": False, "blocked": 0, "last_blocked": "", "window": window}
    checks = servernetworkstatus.status_checks(status, NOW)
    assert ("the network since this start", "an address", found, verdict) in said(checks)


def test_an_address_taken_since_the_start_is_still_not_ok_when_the_network_is_closed():
    window = {"opened": "2027-01-12T08:00:00Z", "closed": "2027-01-15T07:00:00Z"}
    status = {**facts(), "connections": [], "started": ["eth0: DHCPv4 address 192.0.2.5/24 acquired"], "block": False, "blocked": 0,
              "last_blocked": "", "window": window}
    found = "an address was taken: eth0: DHCPv4 address 192.0.2.5/24 acquired"
    assert ("the network since this start", "no address was taken", found, "not ok") in said(servernetworkstatus.status_checks(status, NOW))
