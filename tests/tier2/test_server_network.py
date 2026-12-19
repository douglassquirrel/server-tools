"""Tier 2: server-setup network open and network status (qiang's Requests 03 and 11, items 3 and 7; Settled 147; open question 92; PLAN.md
"server-setup network"): the set-up window's record on the machine, and one report that shows its network is closed. Over ssh, or --here at the
machine, the same lines. The stand-in ssh and sh answer from a folder; one test runs the read itself on an invented /sys, /proc and /etc."""
import os
import subprocess

import pytest
from test_server_job_here import Here
from test_server_log import NOT_ANSWERING, Answers
from test_server_network_off import LINKS, MODULES, WINDOW, Machine

from servertools import serversetup

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
CLOSED = """\
@@links@@
eth0 0x1002 wired r8169
wlan0 0x1002 wifi mt7925e
@@radios@@
1 0 wlan phy0
1 0 bluetooth hci0
@@bluetooth@@
btusb
@@loaded@@
nvidia
@@kept@@
bluetooth
btusb
cfg80211
mt7925e
@@keptdown@@
yes
@@addresses@@
@@routes@@
@@end@@
@@window@@
opened=2027-01-12T08:00:00Z
limit=2027-01-15T08:00:00Z
closed=2027-01-14T10:00:00Z
@@connections@@
tcp   0      0      127.0.0.1:8000       127.0.0.1:51000
tcp   0      0      [::1]:8000           [::1]:51002
@@started@@
@@block@@ on
@@blocked@@ 0
@@done@@
"""
ALL_OK = [
    "ok: the link eth0: down, no address (expected down, no address)",
    "ok: the link wlan0: down, no address (expected down, no address)",
    "ok: the radio phy0 (wlan): blocked (expected blocked)",
    "ok: the radio hci0 (bluetooth): blocked (expected blocked)",
    "ok: the default route: none (expected none)",
    "ok: the Wi-Fi and Bluetooth modules: kept from loading (expected kept from loading)",
    "ok: the links at the next start: kept down (expected kept down)",
    "ok: connections with other machines: none (expected none)",
    "ok: the network since this start: no address was taken (expected no address was taken)",
    "ok: what tried to get out since this start: nothing (expected nothing)",
    "ok: the set-up window: closed at 2027-01-14T10:00:00Z (expected closed)",
    "network status passed: 11 ok, 0 to note"]


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    return Here(tmp_path, monkeypatch)


def network(*args):
    return serversetup.main(["network", *args], now=lambda: NOW)


def said(capfd, verb="network status", place="here"):
    start = f"server-setup: {place}: {verb}: "
    out, err = capfd.readouterr()
    assert all(line.startswith(start) for line in out.splitlines())
    return [line[len(start):] for line in out.splitlines()], err


def with_section(name, text):
    """CLOSED with this section's lines in place of its own."""
    before, _, rest = CLOSED.partition(f"@@{name}@@")
    _own, _, after = rest.partition("@@")
    return f"{before}@@{name}@@{text}@@{after}"


# status

def test_everything_closed(here, capfd):
    here.answers.call(1, CLOSED)
    assert network("status", "--here") == 0
    assert said(capfd) == (ALL_OK, "")
    assert here.sh_calls() == [["-s", "--", ""]]


def test_over_ssh_the_lines_are_the_same(site, answers, capfd):
    answers.call(1, CLOSED)
    assert network("status") == 0
    assert said(capfd, place="gex") == (ALL_OK, "")
    assert site.ssh_calls()[0][-1] == "sh -s -- ''"


def test_the_one_read_is_the_links_read_and_more_and_changes_nothing(here):
    from servertools import servernetwork, servernetworkstatus
    here.answers.call(1, CLOSED)
    network("status", "--here")
    sent = here.answers.sent(1)
    assert sent == servernetworkstatus.READ and sent.startswith(servernetwork.READ)
    for word in ("tee", "mkdir", "rm ", "mv ", "modprobe ", "link set", "systemctl", "> /", ">>", "nft add", "nft delete"):
        assert word not in sent


def test_an_open_network_is_not_ok_on_each_line_that_is_open(here, capfd):
    text = with_section("links", "\neth0 0x1003 wired r8169\n").replace("@@addresses@@\n", (
        "@@addresses@@\n2: eth0    inet 192.0.2.5/24 brd 192.0.2.255 scope global dynamic eth0\n"))
    text = text.replace("@@routes@@\n", "@@routes@@\ndefault via 192.0.2.1 dev eth0\n").replace("1 0 wlan phy0", "0 0 wlan phy0")
    here.answers.call(1, text)
    assert network("status", "--here") == 240
    lines, _ = said(capfd)
    assert [line for line in lines if line.startswith("NOT OK")] == [
        "NOT OK: the link eth0: up, 192.0.2.5/24 (expected down, no address)", "NOT OK: the radio phy0 (wlan): on (expected blocked)",
        "NOT OK: the default route: default via 192.0.2.1 dev eth0 (expected none)"]
    assert lines[-1] == "network status NOT passed: 3 not ok, 7 ok, 0 to note"


def one_line(here, capfd, text, looked):
    here.answers.call(1, text)
    code = network("status", "--here")
    [line] = [line for line in said(capfd)[0] if f": {looked}: " in line]
    return code, line


def test_connections_with_other_machines_are_not_ok(here, capfd):
    text = with_section("connections", ("\ntcp 0 0 127.0.0.1:8000 127.0.0.1:51000\ntcp 0 64 192.0.2.5:22 192.0.2.9:50123\n"
                                        "udp 0 0 192.0.2.5%eth0:68 192.0.2.1:67\n"))
    assert one_line(here, capfd, text, "connections with other machines") == (
        240, ("NOT OK: connections with other machines: 2: 192.0.2.5:22 with 192.0.2.9:50123; 192.0.2.5%eth0:68 with 192.0.2.1:67 "
              "(expected none)"))


def test_an_address_taken_for_a_moment_at_the_start_is_not_ok(here, capfd):
    """Seen on 19 December 2026: the boot image's own network file asks for an address before the machine's files are read."""
    text = with_section("started", "\nenp0s1: DHCPv4 address 192.0.2.5/24, gateway 192.0.2.1 acquired from 192.0.2.1\n")
    assert one_line(here, capfd, text, "the network since this start") == (
        240, ("NOT OK: the network since this start: an address was taken: enp0s1: DHCPv4 address 192.0.2.5/24, gateway 192.0.2.1 acquired "
              "from 192.0.2.1 (expected no address was taken)"))


def test_what_the_outgoing_block_logged_is_not_ok(here, capfd):
    text = CLOSED.replace("@@blocked@@ 0\n", "@@blocked@@ 3\nSERVER-TOOLS-BLOCKED IN= OUT=eth0 SRC=192.0.2.5 DST=192.0.2.80 PROTO=TCP DPT=443\n")
    assert one_line(here, capfd, text, "what tried to get out since this start") == (
        240, ("NOT OK: what tried to get out since this start: 3, the last: SERVER-TOOLS-BLOCKED IN= OUT=eth0 SRC=192.0.2.5 DST=192.0.2.80 "
              "PROTO=TCP DPT=443 (expected nothing)"))


def test_with_no_outgoing_block_nothing_is_known_of_what_tried(here, capfd):
    assert one_line(here, capfd, CLOSED.replace("@@block@@ on", "@@block@@ off"), "what tried to get out since this start") == (
        0, "to note: what tried to get out since this start: not known: server-setup block is not on here")


@pytest.mark.parametrize("record, code, line", [
    ("", 0, "to note: the set-up window: no window was opened here"),
    ("opened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n", 240,
     "NOT OK: the set-up window: open since 2027-01-14T08:00:00Z, to be closed by 2027-01-17T08:00:00Z (expected closed)"),
    ("opened=2027-01-10T08:00:00Z\nlimit=2027-01-13T08:00:00Z\n", 240,
     "NOT OK: the set-up window: open since 2027-01-10T08:00:00Z, and past its limit, 2027-01-13T08:00:00Z (expected closed)"),
    ("opened=2027-01-10T08:00:00Z\n", 240, "NOT OK: the set-up window: its record has no limit (expected closed)"),
    ("closed=2027-01-14T10:00:00Z\n", 0, "ok: the set-up window: closed at 2027-01-14T10:00:00Z (expected closed)")])
def test_the_window(here, capfd, record, code, line):
    assert one_line(here, capfd, with_section("window", f"\n{record}"), "the set-up window") == (code, line)


@pytest.mark.parametrize("out, err, code, words", [
    ("", "ip: gone\n", 1, "the read failed (exit 1): ip: gone"),
    (CLOSED.partition("@@window@@")[0], "", 0, "the read failed (exit 0): it said nothing")])
def test_a_read_that_failed_or_was_cut_short_shows_nothing_closed(here, capfd, out, err, code, words):
    here.answers.call(1, out, err, code)
    assert network("status", "--here") == 240
    assert capfd.readouterr() == ("", f"server-setup: here: network status: {words}\n")


def test_a_server_that_does_not_answer(site, answers, capfd):
    answers.call(1, code=255)
    assert network("status") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_the_read_itself_on_an_invented_machine(tmp_path, monkeypatch):
    from servertools import servernetworkstatus
    machine = Machine(tmp_path, monkeypatch)
    machine.write(WINDOW, "opened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n")
    machine.write(MODULES, "# ours\nblacklist cfg80211\ninstall cfg80211 /bin/false\n")
    machine.write(LINKS, "[Match]\n")
    tools = tmp_path / "tools"
    tools.mkdir()
    for name, text in (("ss", "echo 'tcp 0 0 192.0.2.5:22 192.0.2.9:50123'"), ("nft", "exit 0"), ("journalctl", (
            'case "$*" in *-k*) echo "SERVER-TOOLS-BLOCKED IN= OUT=eth0 DST=192.0.2.80"; echo "usb 1-1: new" ;; '
            '*) echo "eth0: Gained carrier"; echo "eth0: DHCPv4 address 192.0.2.5/24 acquired from 192.0.2.1" ;; esac'))):
        (tools / name).write_text(f"#!/bin/sh\n{text}\n", encoding="utf-8")
        (tools / name).chmod(0o755)
    done = subprocess.run(["sh", "-s", "--", str(machine.root)], input=servernetworkstatus.READ, capture_output=True, text=True, check=False,
                          env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})
    facts = servernetworkstatus.read_status(done.stdout)
    assert (done.returncode, done.stderr) == (0, "")
    assert {key: facts[key] for key in ("window", "connections", "started", "block", "blocked", "last_blocked", "kept_down", "kept")} == {
        "window": {"opened": "2027-01-14T08:00:00Z", "limit": "2027-01-17T08:00:00Z"}, "connections": [("192.0.2.5:22", "192.0.2.9:50123")],
        "started": ["eth0: DHCPv4 address 192.0.2.5/24 acquired from 192.0.2.1"], "block": True, "blocked": 1,
        "last_blocked": "SERVER-TOOLS-BLOCKED IN= OUT=eth0 DST=192.0.2.80", "kept_down": True, "kept": {"cfg80211"}}


# open

def test_open_writes_the_start_and_the_limit_on_the_machine(here, capfd):
    here.answers.call(1, "@@written@@\n")
    assert network("open", "--days", "3", "--here") == 0
    assert said(capfd, "network open") == ([
        "the set-up window is open from 2027-01-15T08:00:00Z to 2027-01-18T08:00:00Z (3 days); network off closes it"], "")
    assert here.sh_calls() == [["-s", "--", "", "2027-01-15T08:00:00Z", "2027-01-18T08:00:00Z"]]


def test_open_for_one_day_over_ssh(site, answers, capfd):
    answers.call(1, "@@written@@\n")
    assert network("open", "--days", "1") == 0
    assert said(capfd, "network open", "gex")[0] == [
        "the set-up window is open from 2027-01-15T08:00:00Z to 2027-01-16T08:00:00Z (1 day); network off closes it"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_window_open_already_is_extended_from_now(here, capfd):
    here.answers.call(1, "@@extended@@\nopened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n")
    assert network("open", "--days", "30", "--here") == 0
    assert said(capfd, "network open") == ([
        ("the set-up window, open since 2027-01-14T08:00:00Z, now ends 2027-02-14T08:00:00Z (30 days from now; it was to end 2027-01-17T08:00:00Z); "
         "network off closes it")], "")
    assert here.sh_calls() == [["-s", "--", "", "2027-01-15T08:00:00Z", "2027-02-14T08:00:00Z"]]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_window_extended_for_one_day_says_day(here, capfd):
    here.answers.call(1, "@@extended@@\nopened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n")
    assert network("open", "--days", "1", "--here") == 0
    assert said(capfd, "network open")[0] == [
        ("the set-up window, open since 2027-01-14T08:00:00Z, now ends 2027-01-16T08:00:00Z (1 day from now; it was to end 2027-01-17T08:00:00Z); "
         "network off closes it")]


def test_open_that_could_not_write_says_so(here, capfd):
    here.answers.call(1, "", "mkdir: cannot create directory: Read-only file system\n", 1)
    assert network("open", "--days", "3", "--here") == 241
    assert capfd.readouterr() == ("", ("server-setup: here: network open: the window's record cannot be written (exit 1): mkdir: cannot create "
                                       "directory: Read-only file system\n"))


def run_open(root):
    from servertools import servernetworkstatus
    return subprocess.run(["sh", "-s", "--", str(root), "2027-01-15T08:00:00Z", "2027-01-18T08:00:00Z"], input=servernetworkstatus.OPEN,
                          capture_output=True, text=True, check=False).stdout


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_script_writes_the_record_and_moves_its_limit_when_it_is_open(tmp_path):
    assert run_open(tmp_path).splitlines()[0] == "@@written@@"
    record = tmp_path / WINDOW
    assert record.read_text(encoding="utf-8") == "opened=2027-01-15T08:00:00Z\nlimit=2027-01-18T08:00:00Z\n"
    record.write_text("opened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n", encoding="utf-8")
    assert run_open(tmp_path).splitlines() == ["@@extended@@", "opened=2027-01-14T08:00:00Z", "limit=2027-01-17T08:00:00Z"]
    assert record.read_text(encoding="utf-8") == "opened=2027-01-14T08:00:00Z\nlimit=2027-01-18T08:00:00Z\n"
    assert [file.name for file in record.parent.iterdir()] == ["network-window"]


def test_a_closed_window_may_be_opened_again(tmp_path):
    (tmp_path / WINDOW).parent.mkdir(parents=True)
    (tmp_path / WINDOW).write_text("opened=2027-01-01T08:00:00Z\nlimit=2027-01-02T08:00:00Z\nclosed=2027-01-02T07:00:00Z\n", encoding="utf-8")
    assert run_open(tmp_path).splitlines()[0] == "@@written@@"
    assert (tmp_path / WINDOW).read_text(encoding="utf-8") == "opened=2027-01-15T08:00:00Z\nlimit=2027-01-18T08:00:00Z\n"
    assert [path.name for path in (tmp_path / WINDOW).parent.iterdir()] == ["network-window"]


# The flags

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("days", ["0", "366", "-1", "1.5", "two", "²", "10000"])
def test_days_are_a_whole_number_from_1_to_365(site, capfd, days):
    assert network("open", f"--days={days}") == 2
    assert capfd.readouterr().err == f"server-setup: --days: '{days}' is not a whole number of days from 1 to 365\n"
    assert site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("days, limit", [("100", "2027-04-25T08:00:00Z"), ("365", "2028-01-15T08:00:00Z")])
def test_a_long_window_is_taken(here, capfd, days, limit):
    here.answers.call(1, "@@written@@\n")
    assert network("open", "--days", days, "--here") == 0
    assert here.sh_calls() == [["-s", "--", "", "2027-01-15T08:00:00Z", limit]]


@pytest.mark.parametrize("args, words", [
    (("open",), "network open needs --days N: in how many days the set-up must be done"),
    (("status", "--days", "3"), "--days is for network open"), (("off", "--here", "--days", "3"), "--days is for network open"),
    (("status", "--dry-run"), "--dry-run is for network off"), (("open", "--days", "3", "--dry-run"), "--dry-run is for network off")])
def test_flags_that_do_not_belong_are_refused(site, capfd, args, words):
    assert network(*args) == 2
    assert capfd.readouterr().err == f"server-setup: {words}\n"
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args", [("status", "--here"), ("open", "--days", "3", "--here")])
def test_here_takes_no_server(here, capfd, args):
    assert serversetup.main(["--server", "gex", "network", *args]) == 2
    assert capfd.readouterr().err == "server-setup: --here is this machine: it takes no --server and no --settings\n"
    assert here.sh_calls() == []


def test_help_names_them_and_their_exit_codes(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "network status [--here]" in out and "network open --days N [--here]" in out
    assert ("  240  network status" in out, "  241  network open" in out) == (True, True)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_does_not_say_that_an_open_window_is_refused(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "  241  network open: its record cannot be written\n" in out
    assert "open already" not in out
