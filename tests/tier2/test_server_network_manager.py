"""Tier 2: `network off` says "passed" only where NetworkManager is off too, and run again it forgets no driver (gardener's second reading of 29 December 2026, points 1 and 2; PLAN.md, Settled 369). A refusal of NetworkManager's was a note: the closing was written, a
second run said "nothing to do", and it may bring the cable up at the next start, as our file for the links is systemd-networkd's alone. Ubuntu Server has none; whoever puts a screen on the machine may bring it along."""
import pytest
from test_server_network_off import MODULES, WINDOW, machine, off, said  # noqa: F401

from servertools import typed

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")
UNIT, STATE = "etc/systemd/system/multi-user.target.wants/NetworkManager.service", "var/lib/NetworkManager/NetworkManager.state"
STILL_ON = "NOT OK: NetworkManager's networking: on (expected off)"


def status():
    from servertools import serversetup
    return serversetup.main(["network", "status", "--here"], now=lambda: 1_800_000_000.0)


@pytest.fixture
def managed(machine):  # noqa: F811
    """A machine on which NetworkManager runs."""
    machine.put("systemctl.code", "0")
    return machine


@waiting
def test_a_refusal_of_network_managers_is_not_passed_and_the_closing_is_not_written(managed, capfd):
    managed.put("nmcli.code", "1")
    managed.put("nmcli.err", "Error: failed to set networking: not authorized\n")
    assert off() == 239
    lines, _ = said(capfd)
    assert STILL_ON in lines and any("not authorized" in line for line in lines)
    assert "closed=" not in (managed.read(WINDOW) if (managed.root / WINDOW).exists() else "")


@waiting
def test_and_a_second_run_does_it_again(managed):
    managed.put("nmcli.code", "1")
    assert off() == 239
    managed.put("nmcli.code", "0")
    managed.typed = ["off"]
    assert off() == 0
    assert managed.calls("nmcli") == ["networking off"] * 2 and "closed=" in managed.read(WINDOW)


@waiting
def test_where_it_is_off_it_is_said(managed, capfd):
    assert off() == 0
    assert "ok: NetworkManager's networking: off (expected off)" in said(capfd)[0]


@waiting
def test_turned_on_again_by_somebody_it_is_not_closed(managed, capfd):
    assert off() == 0
    managed.put("nmcli.state", "enabled\n")
    said(capfd)
    assert status() != 0
    assert any(STILL_ON in line for line in capfd.readouterr().out.splitlines())
    managed.typed = ["off"]
    assert off() == 0 and managed.calls("nmcli") == ["networking off"] * 2


@pytest.mark.parametrize("state, code", [pytest.param("[main]\nNetworkingEnabled=true\n", 239, marks=waiting), pytest.param(None, 239, marks=waiting), ("[main]\nNetworkingEnabled=false\n", 0)], ids=["on", "never set", "off"])
def test_one_that_does_not_run_but_will_at_the_next_start_counts_by_what_it_kept(machine, capfd, state, code):  # noqa: F811
    machine.write(UNIT, "[Unit]\n")
    if state:
        machine.write(STATE, state)
    assert off() == code
    lines, _ = said(capfd)
    assert (STILL_ON in lines) is (code == 239)
    assert any("sudo systemctl start NetworkManager" in line for line in lines) is (code == 239)


def test_where_there_is_none_nothing_is_said_of_it(machine, capfd):  # noqa: F811
    assert off() == 0
    assert "NetworkManager" not in "\n".join(line for line in said(capfd)[0] if not line.startswith("to undo"))


@waiting
def test_run_again_after_the_restart_it_keeps_the_wi_fi_driver_that_is_not_loaded_any_more(machine):  # noqa: F811
    """The driver is no longer found by then, and the file was written anew without it."""
    assert off() == 0
    assert "blacklist mt7925e\n" in machine.read(MODULES)
    (machine.root / "sys/class/net/wlan0/device/driver/module").unlink()
    machine.write("sys/class/net/eth0/flags", "0x1003\n")
    machine.typed = ["off"]
    assert off() == 0
    assert "blacklist mt7925e\n" in machine.read(MODULES) and machine.read(MODULES).count("blacklist mt7925e\n") == 1


def test_the_way_back_is_named_as_ever(managed, capfd):
    assert off() == 0
    assert any(typed.line("server-setup", "network", "reopen", "--here") in line for line in said(capfd)[0])
