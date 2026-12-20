"""Tier 2: server-setup network reopen, the way back from network off (qiang's Request 18; Settled 170): at the machine's own keyboard only; it
undoes exactly what network off did and nothing else; it can be run again; and it writes the reopening in the set-up window's record. The machine
is an invented /sys, /proc and /etc under a folder, as for network off; the machine is closed by network off first."""
import pytest
from test_server_network_off import IMAGE, LINKS, MODULES, NOW, WINDOW, Machine

from servertools import serversetup

WAIT = "waiting for the code"
LATER = NOW + 600   # 2027-01-15T08:10:00Z
WORD = "reopen"


@pytest.fixture
def machine(tmp_path, monkeypatch):
    from servertools import servernetworkoff
    found = Machine(tmp_path, monkeypatch)
    monkeypatch.setattr(servernetworkoff, "ROOT", found.root)
    monkeypatch.setattr(servernetworkoff, "ask", found.ask)
    return found


@pytest.fixture
def closed(machine):
    """The machine after network off."""
    assert serversetup.main(["network", "off", "--here"], now=lambda: NOW) == 0
    machine.typed = [WORD]
    machine.asked = []
    return machine


@pytest.fixture
def dracut(closed):
    """A machine that makes its boot image with dracut, closed by network off with the image kept too."""
    return closed


def make_dracut(machine):
    (machine.root / IMAGE).parent.mkdir()


def reopen(*args):
    return serversetup.main(["network", "reopen", "--here", *args], now=lambda: LATER)


def said(capfd):
    start = "server-setup: here: network reopen: "
    out, err = capfd.readouterr()
    return [line.removeprefix(start) for line in out.splitlines()], err


def still_closed(machine):
    return (machine.softs(), [(machine.root / path).exists() for path in (MODULES, LINKS)], machine.calls("networkctl"), machine.calls("nmcli")) == (
        ["1", "1"], [True, True], ["reload"], [])


QUESTION = ("This opens every network of this machine again, undoing what network off did: it removes the two files that keep it closed and "
            "unblocks 2 radios. It does not touch the firewall, ssh or any network's name or password. Type reopen to go on: ")


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_everything_network_off_did_is_undone_and_said(closed, capfd):
    capfd.readouterr()
    assert reopen() == 0
    lines, err = said(capfd)
    assert err == ""
    assert lines == [
        ("found: closed by network off: /etc/modprobe.d/server-tools-no-radio.conf, /etc/systemd/network/00-server-tools-off.network; "
         "radios blocked: phy0 (wlan), hci0 (bluetooth)"),
        "removed /etc/modprobe.d/server-tools-no-radio.conf",
        "removed /etc/systemd/network/00-server-tools-off.network",
        "unblocked 2 radios",
        "ok: the radio phy0 (wlan): not blocked (expected not blocked)",
        "ok: the radio hci0 (bluetooth): not blocked (expected not blocked)",
        "ok: the Wi-Fi and Bluetooth modules: free to load at the next start (expected free to load at the next start)",
        "ok: the links at the next start: free to come up (expected free to come up)",
        "network reopen passed: 4 ok, 0 to note",
        "restart now, so that the links come up and the radios and their modules are loaded"]
    assert closed.asked == [QUESTION]
    assert (closed.softs(), closed.files()) == (["0", "0"], [WINDOW])
    assert closed.calls("networkctl") == ["reload", "reload"]


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_the_window_s_record_has_the_reopening_in_place_of_the_closing(closed):
    closed.write(WINDOW, "opened=2027-01-13T08:00:00Z\nlimit=2027-01-16T08:00:00Z\nclosed=2027-01-15T08:00:00Z\n")
    assert reopen() == 0
    assert closed.read(WINDOW) == "opened=2027-01-13T08:00:00Z\nlimit=2027-01-16T08:00:00Z\nreopened=2027-01-15T08:10:00Z\n"


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_nothing_else_is_touched(closed):
    others = {"etc/ufw/ufw.conf": "ENABLED=yes\n", "etc/ssh/sshd_config.d/10-keys.conf": "PasswordAuthentication no\n",
              "etc/modprobe.d/mine.conf": "options foo bar=1\n", "etc/systemd/network/10-mine.network": "[Match]\nName=eth0\n",
              "etc/netplan/50-cloud-init.yaml": "network: {}\n"}
    for path, text in others.items():
        closed.write(path, text)
    assert reopen() == 0
    assert {path: closed.read(path) for path in others} == others
    assert closed.calls("nmcli") == []
    assert closed.calls("ip") == [call for call in closed.calls("ip") if call.startswith(("-o addr", "route", "-6 route", "link set dev"))]


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_file_of_the_same_name_that_is_not_ours_is_left(closed, capfd):
    closed.write(MODULES, "# mine, not network off's\nblacklist foo\n")
    capfd.readouterr()
    assert reopen() == 239
    lines, err = said(capfd)
    assert closed.read(MODULES) == "# mine, not network off's\nblacklist foo\n"
    assert not (closed.root / LINKS).exists()
    assert ("note: not removed: /etc/modprobe.d/server-tools-no-radio.conf was not written by network off" in lines, "restart now" in " ".join(lines), "went part way" in err) == (True, False, True)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_network_manager_is_told_where_it_runs(closed):
    closed.put("systemctl.code", "0")
    assert reopen() == 0
    assert closed.calls("nmcli") == ["networking off", "networking on"]


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_the_boot_image_is_made_anew_without_our_file(machine, capfd):
    make_dracut(machine)
    assert serversetup.main(["network", "off", "--here"], now=lambda: NOW) == 0
    machine.typed, machine.asked = [WORD], []
    capfd.readouterr()
    assert reopen() == 0
    lines, _ = said(capfd)
    assert "removed /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew" in lines
    assert not (machine.root / IMAGE).exists()
    assert machine.calls("update-initramfs") == ["-u -k all"] * 2


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_boot_image_that_cannot_be_made_is_said_and_made_again_the_next_time(machine, capfd):
    make_dracut(machine)
    assert serversetup.main(["network", "off", "--here"], now=lambda: NOW) == 0
    machine.typed, machine.asked = [WORD], []
    machine.put("update-initramfs.code", "1")
    machine.put("update-initramfs.err", "dracut: no space left\n")
    capfd.readouterr()
    assert reopen() == 239
    err = capfd.readouterr().err
    assert ("the boot image cannot be made anew: update-initramfs: dracut: no space left; the network may stay down at the next start: "
            "run network reopen again") in err
    assert (machine.root / IMAGE).exists()
    machine.put("update-initramfs.code", "0")
    machine.typed = [WORD]
    assert reopen() == 0
    assert not (machine.root / IMAGE).exists()


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_run_again_it_finishes_what_was_left(closed, capfd):
    assert reopen() == 0
    closed.write("sys/class/rfkill/rfkill1/soft", "1\n")
    closed.typed = [WORD]
    capfd.readouterr()
    assert reopen() == 0
    lines, _ = said(capfd)
    assert lines[0] == "found: radios blocked: hci0 (bluetooth)" and "unblocked 1 radio" in lines
    assert closed.softs() == ["0", "0"]


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_when_nothing_is_closed_it_says_so_and_asks_nothing(machine, capfd):
    assert reopen() == 0
    assert said(capfd) == (["nothing to do: nothing network off did is left"], "")
    assert (machine.asked, machine.untouched()) == ([], True)


@pytest.mark.xfail(strict=True, reason=WAIT)
@pytest.mark.parametrize("typed", [[], [""], ["off"], ["yes"], ["Reopen"]])
def test_the_word_must_be_typed_or_nothing_is_changed(closed, capfd, typed):
    closed.typed = list(typed)
    capfd.readouterr()
    assert reopen() == 238
    assert said(capfd)[1] == "server-setup: here: network reopen: not confirmed: nothing was changed\n"
    assert still_closed(closed)


@pytest.mark.xfail(strict=True, reason=WAIT)
@pytest.mark.parametrize("above, why", [
    (("bash", "sshd-session", "sshd", "systemd"), "this is a session over ssh, which it would cut"),
    (("bash", "tmux: server", "systemd"), "this is inside tmux, which may be reached over ssh: leave it first"),
    (("bash", "screen", "systemd"), "this is inside screen, which may be reached over ssh: leave it first")])
def test_only_at_the_machine_s_own_keyboard(closed, capfd, above, why):
    closed.ancestors(*above)
    capfd.readouterr()
    assert reopen() == 238
    assert said(capfd)[1] == f"server-setup: here: network reopen: run it at the machine's own keyboard: {why}; nothing was changed\n"
    assert (closed.asked, still_closed(closed)) == ([], True)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_it_needs_root(closed, monkeypatch, capfd):
    monkeypatch.setattr("os.geteuid", lambda: 1000)
    capfd.readouterr()
    assert reopen() == 238
    assert said(capfd)[1] == "server-setup: here: network reopen: it needs root: run it with sudo in front; nothing was changed\n"
    assert still_closed(closed)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_under_a_read_only_system_disk_it_is_refused_and_says_what_to_type_first(closed, capfd):
    closed.write("proc/mounts", "LiveOS_rootfs / overlay rw,relatime,lowerdir=/run/rootfsbase 0 0\n/dev/vda1 /run/rootfsbase ext4 ro 0 0\n")
    capfd.readouterr()
    assert reopen() == 238
    assert capfd.readouterr() == ("", (
        "server-setup: here: network reopen: the system disk is read-only under a layer in memory, so what it changes in /etc would be gone at "
        "the next start: type, first, sudo ./server-setup read-only off --here and then sudo reboot; then run this again; nothing was changed\n"))
    assert (closed.asked, still_closed(closed)) == ([], True)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_read_that_fails_changes_nothing(closed, capfd):
    (closed.folder / "ip.addr").unlink()
    (closed.folder / "ip.route").unlink()
    closed.put("ip.code", "1")
    capfd.readouterr()
    assert reopen() == 238
    assert said(capfd)[1] == "server-setup: here: network reopen: the network cannot be read: it said nothing; nothing was changed\n"
    assert still_closed(closed)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_a_dry_run_says_what_it_would_do_anywhere_and_does_none_of_it(closed, capfd):
    closed.ancestors("bash", "sshd-session", "sshd", "systemd")
    capfd.readouterr()
    assert reopen("--dry-run") == 0
    lines, err = said(capfd)
    assert err == "" and lines == [
        ("found: closed by network off: /etc/modprobe.d/server-tools-no-radio.conf, /etc/systemd/network/00-server-tools-off.network; "
         "radios blocked: phy0 (wlan), hci0 (bluetooth)"),
        "would remove /etc/modprobe.d/server-tools-no-radio.conf",
        "would remove /etc/systemd/network/00-server-tools-off.network",
        "would unblock 2 radios",
        "--dry-run: nothing was changed"]
    assert (closed.asked, still_closed(closed)) == ([], True)


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_off_straight_after_reopen_closes_everything_again(closed):
    assert reopen() == 0
    closed.write("sys/class/net/eth0/flags", "0x1003\n")
    closed.put("ip.addr", "2: eth0    inet 192.0.2.5/24 brd 192.0.2.255 scope global dynamic eth0\\       valid_lft 80000sec\n")
    closed.typed = ["off"]
    assert serversetup.main(["network", "off", "--here"], now=lambda: LATER + 60) == 0
    assert (closed.softs(), [(closed.root / path).exists() for path in (MODULES, LINKS)]) == (["1", "1"], [True, True])
    assert closed.read(WINDOW) == "closed=2027-01-15T08:11:00Z\n"


@pytest.mark.xfail(strict=True, reason=WAIT)
def test_network_off_names_the_new_command_before_its_last_resort(machine, capfd):
    assert serversetup.main(["network", "off", "--here"], now=lambda: NOW) == 0
    out = capfd.readouterr().out.splitlines()
    start = "server-setup: here: network off: "
    [first] = [line for line in out if "to open it again" in line]
    [undo] = [line for line in out if line.startswith(start + "to undo it")]
    assert out.index(first) < out.index(undo)
    assert first == start + "to open it again, at this keyboard: server-setup network reopen --here; if that will not run, the last resort follows"


@pytest.mark.xfail(strict=True, reason=WAIT)
@pytest.mark.parametrize("args, message", [
    (["network", "reopen"], "network reopen runs at the machine's own keyboard: add --here there"),
    (["network", "reopen", "--here", "--days", "3"], "--days is for network open")])
def test_the_flags_it_takes(args, message, capfd):
    assert serversetup.main(args, now=lambda: NOW) == 2
    assert capfd.readouterr() == ("", f"server-setup: {message}\n")
