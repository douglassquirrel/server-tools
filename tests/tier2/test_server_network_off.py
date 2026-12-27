"""Tier 2: server-setup network off, the end of a machine's set-up (qiang's Requests 03 and 11, item 7; Settled 147, 149; open question 93;
PLAN.md "server-setup network"): every radio blocked, every link down, and both kept so at every later start; at the machine's own keyboard
only. The machine is an invented /sys, /proc and /etc under a folder; its programs are stand-ins (tests/stubs/network)."""
import os

import pytest
from conftest import STUBS

from servertools import serversetup, typed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


NOW = 1_800_000_000.0
MODULES = "etc/modprobe.d/server-tools-no-radio.conf"
LINKS = "etc/systemd/network/00-server-tools-off.network"
WINDOW = "etc/server-tools/network-window"
QUESTION = ("This closes every network of this machine, now and at every later start: eth0, wlan0 and 2 radios. Only someone at this keyboard "
            "can undo it. Type off to go on: ")


class Machine:
    def __init__(self, folder, monkeypatch):
        self.folder, self.root = folder, folder / "root"
        self.typed, self.asked = ["off"], []
        monkeypatch.setenv("NETWORK_TEST_DIR", str(folder))
        monkeypatch.setenv("PATH", f"{STUBS / 'network'}:/usr/bin:/bin")
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(os, "getppid", lambda: 4242)
        for path in ("etc/modprobe.d", "etc/systemd/network", "proc", "sys/class/net/lo"):
            (self.root / path).mkdir(parents=True)
        self.write("sys/class/net/lo/flags", "0x9\n")
        self.write("sys/class/net/bonding_masters", "\n")
        self.write("proc/modules", "cfg80211 1 2 mt7925e, Live 0x0\nmt7925e 1 0 - Live 0x0\n")
        self.link("eth0", "r8169")
        self.link("wlan0", "mt7925e", wireless=True)
        self.radio(0, "phy0", "wlan")
        self.radio(1, "hci0", "bluetooth")
        self.device("sys/class/bluetooth/hci0", "btusb")
        self.put("ip.addr", "2: eth0    inet 192.0.2.5/24 brd 192.0.2.255 scope global dynamic eth0\\       valid_lft 80000sec\n")
        self.put("ip.route", "default via 192.0.2.1 dev eth0 proto dhcp src 192.0.2.5 metric 200\n")
        self.put("ip.route6")
        self.put("systemctl.code", "3")
        self.ancestors("bash", "login", "systemd")

    def put(self, name, text=""):
        (self.folder / name).write_text(text, encoding="utf-8")

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def device(self, folder, driver):
        module = self.root / "sys/module" / driver
        module.mkdir(parents=True, exist_ok=True)
        (self.root / folder / "device/driver").mkdir(parents=True)
        (self.root / folder / "device/driver/module").symlink_to(module)

    def link(self, name, driver, wireless=False, flags="0x1003"):
        self.write(f"sys/class/net/{name}/flags", f"{flags}\n")
        self.device(f"sys/class/net/{name}", driver)
        if wireless:
            (self.root / "sys/class/net" / name / "wireless").mkdir()

    def radio(self, number, name, kind, soft="0"):
        for key, value in (("name", name), ("type", kind), ("soft", soft), ("hard", "0")):
            self.write(f"sys/class/rfkill/rfkill{number}/{key}", f"{value}\n")

    def ancestors(self, *names):
        """The processes above this one, the nearest first."""
        number = os.getppid()
        for index, name in enumerate(names):
            above = 0 if index == len(names) - 1 else 900000 + index
            self.write(f"proc/{number}/stat", f"{number} ({name}) S {above} 1 1 0\n")
            number = above

    def calls(self, name):
        path = self.folder / f"{name}.calls"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    def changes(self):
        return [call for call in self.calls("ip") if "link set" in call] + self.calls("networkctl") + self.calls("nmcli")

    def softs(self):
        return [self.read(f"sys/class/rfkill/rfkill{number}/soft").strip() for number in (0, 1)]

    def files(self):
        return [path for path in (MODULES, LINKS, WINDOW) if (self.root / path).exists()]

    def untouched(self):
        return (self.softs(), self.changes(), self.files()) == (["0", "0"], [], [])

    def ask(self, words):
        self.asked.append(words)
        if not self.typed:
            raise EOFError
        return self.typed.pop(0)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    from servertools import servernetworkoff
    found = Machine(tmp_path, monkeypatch)
    monkeypatch.setattr(servernetworkoff, "ROOT", found.root)
    monkeypatch.setattr(servernetworkoff, "ask", found.ask)
    return found


def off(*args):
    return serversetup.main(["network", "off", "--here", *args], now=lambda: NOW)


def said(capfd):
    start = "server-setup: here: network off: "
    out, err = capfd.readouterr()
    return [line.removeprefix(start) for line in out.splitlines()], err


@WAITING
def test_everything_is_closed_and_said(machine, capfd):
    assert off() == 0
    lines, err = said(capfd)
    assert err == ""
    assert lines == [
        "found: eth0 up, wlan0 up (Wi-Fi, mt7925e); radios: phy0 (wlan) on, hci0 (bluetooth) on",
        "wrote /etc/modprobe.d/server-tools-no-radio.conf: bluetooth, btusb, cfg80211, mt7925e kept from loading",
        "wrote /etc/systemd/network/00-server-tools-off.network: every link kept down",
        "blocked 2 radios",
        "took down eth0, wlan0",
        "ok: the link eth0: down, no address (expected down, no address)",
        "ok: the link wlan0: down, no address (expected down, no address)",
        "ok: the radio phy0 (wlan): blocked (expected blocked)",
        "ok: the radio hci0 (bluetooth): blocked (expected blocked)",
        "ok: the default route: none (expected none)",
        "ok: the Wi-Fi and Bluetooth modules: kept from loading, still loaded until a reboot (expected kept from loading)",
        "ok: the links at the next start: kept down (expected kept down)",
        "network off passed: 7 ok, 0 to note",
        f"to open it again, at this keyboard: {typed.line('server-setup', 'network', 'reopen', '--here')}; if that will not run, the last resort follows",
        ("to undo it, at this keyboard: sudo rm /etc/modprobe.d/server-tools-no-radio.conf /etc/systemd/network/00-server-tools-off.network; "
        "for r in /sys/class/rfkill/*/soft; do echo 0 | sudo tee $r; done; sudo reboot"),
        "reboot now, so that the Wi-Fi and Bluetooth modules are gone too"]
    assert machine.asked == [QUESTION]


def test_the_files_keep_it_closed_at_every_later_start(machine):
    off()
    assert machine.read(MODULES).splitlines()[1:] == [line for name in ("bluetooth", "btusb", "cfg80211", "mt7925e")
                                                      for line in (f"blacklist {name}", f"install {name} /bin/false")]
    assert machine.read(LINKS).splitlines()[1:] == ["[Match]", "Name=*", "Type=!loopback", "", "[Link]", "ActivationPolicy=always-down",
                                                    "RequiredForOnline=no"]
    assert (machine.read(MODULES)[0], machine.read(LINKS)[0]) == ("#", "#")


def test_the_files_are_there_before_anything_is_cut(machine):
    """Stopped between the two, the machine must be closed at its next start, not open again."""
    machine.put("ip.stuck")
    (machine.root / LINKS).mkdir()
    assert off() == 239
    assert (machine.softs(), machine.changes()) == (["0", "0"], [])


def test_the_radios_are_blocked_and_the_links_taken_down_with_networkd_told_first(machine):
    off()
    assert machine.softs() == ["1", "1"]
    assert (machine.calls("networkctl"), [call for call in machine.calls("ip") if "link set" in call]) == (
        ["reload"], ["link set dev eth0 down", "link set dev wlan0 down"])
    assert machine.calls("nmcli") == []


def test_network_manager_is_told_where_it_runs(machine, capfd):
    machine.put("systemctl.code", "0")
    assert off() == 0
    assert (machine.calls("systemctl"), machine.calls("nmcli")) == (["is-active --quiet NetworkManager"], ["networking off"])
    assert any("sudo nmcli networking on; " in line for line in said(capfd)[0] if line.startswith("to undo it"))


def test_the_window_s_record_is_closed(machine):
    machine.write(WINDOW, "opened=2027-01-13T08:00:00Z\nlimit=2027-01-16T08:00:00Z\n")
    assert off() == 0
    assert machine.read(WINDOW) == "opened=2027-01-13T08:00:00Z\nlimit=2027-01-16T08:00:00Z\nclosed=2027-01-15T08:00:00Z\n"


def test_with_no_window_s_record_the_closing_is_written(machine):
    assert off() == 0
    assert machine.read(WINDOW) == "closed=2027-01-15T08:00:00Z\n"


def test_a_link_that_stays_up_is_not_ok_and_the_window_stays_open(machine, capfd):
    machine.put("ip.stuck")
    machine.write(WINDOW, "opened=2027-01-13T08:00:00Z\nlimit=2027-01-16T08:00:00Z\n")
    assert off() == 239
    lines, _ = said(capfd)
    assert "NOT OK: the link eth0: up, 192.0.2.5/24 (expected down, no address)" in lines
    assert "NOT OK: the default route: default via 192.0.2.1 dev eth0 proto dhcp src 192.0.2.5 metric 200 (expected none)" in lines
    assert "network off NOT passed: 3 not ok, 4 ok, 0 to note" in lines
    assert "closed=" not in machine.read(WINDOW)
    assert machine.softs() == ["1", "1"]


def test_off_twice_has_nothing_to_do_and_asks_nothing(machine, capfd):
    off()
    said(capfd)
    before = (machine.read(WINDOW), machine.changes())
    machine.typed, machine.asked = [], []
    assert off() == 0
    assert said(capfd)[0][-1] == "nothing to do: everything is closed already"
    assert (machine.asked, (machine.read(WINDOW), machine.changes())) == ([], before)


def test_a_radio_switched_on_again_is_closed_again(machine):
    off()
    machine.write("sys/class/rfkill/rfkill0/soft", "0\n")
    machine.typed = ["off"]
    assert off() == 0
    assert machine.softs() == ["1", "1"]


def test_a_machine_with_no_radio(machine, capfd):
    import shutil
    for path in ("sys/class/rfkill", "sys/class/net/wlan0", "sys/class/bluetooth"):
        shutil.rmtree(machine.root / path)
    assert off() == 0
    assert said(capfd)[0][0] == "found: eth0 up; no radios"
    assert machine.asked == [QUESTION.replace("eth0, wlan0 and 2 radios", "eth0 and 0 radios")]
    assert "install cfg80211 /bin/false" in machine.read(MODULES)


def test_a_radio_switched_off_by_hand_counts_as_blocked(machine, capfd):
    machine.write("sys/class/rfkill/rfkill0/hard", "1\n")
    assert off() == 0
    assert "phy0 (wlan) blocked" in said(capfd)[0][0]


# What stops it

@pytest.mark.parametrize("typed", [[], [""], ["yes"], ["OFF"]])
def test_not_confirmed_nothing_is_changed(machine, capfd, typed):
    machine.typed = list(typed)
    assert off() == 238
    assert said(capfd)[1] == "server-setup: here: network off: not confirmed: nothing was changed\n"
    assert machine.untouched()


@pytest.mark.parametrize("above, why", [
    (("bash", "sshd-session", "sshd", "systemd"), "this is a session over ssh, which it would cut"),
    (("sudo", "bash", "sshd", "systemd"), "this is a session over ssh, which it would cut"),
    (("bash", "tmux: server", "systemd"), "this is inside tmux, which may be reached over ssh: leave it first"),
    (("bash", "screen", "systemd"), "this is inside screen, which may be reached over ssh: leave it first")])
def test_only_at_the_machine_s_own_keyboard(machine, capfd, above, why):
    machine.ancestors(*above)
    assert off() == 238
    assert said(capfd)[1] == f"server-setup: here: network off: run it at the machine's own keyboard: {why}; nothing was changed\n"
    assert (machine.asked, machine.untouched()) == ([], True)


def test_a_process_s_name_may_hold_brackets_and_blanks(machine):
    machine.ancestors("a) S 1 (b", "sshd", "systemd")
    assert off() == 238


def test_where_it_is_run_from_must_be_known(machine, capfd):
    (machine.root / f"proc/{os.getppid()}/stat").unlink()
    assert off() == 238
    assert "it cannot be told where this session comes from" in said(capfd)[1]
    assert machine.untouched()


def test_over_ssh_it_is_refused_before_any_connection(site, capfd):
    assert serversetup.main(["network", "off"]) == 2
    assert capfd.readouterr().err == "server-setup: network off runs at the machine's own keyboard: add --here there\n"
    assert site.ssh_calls() == []


def test_here_takes_no_server(capfd):
    assert serversetup.main(["--server", "gex", "network", "off", "--here"]) == 2
    assert capfd.readouterr().err == "server-setup: --here is this machine: it takes no --server and no --settings\n"


def test_it_needs_root(machine, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert off() == 238
    assert said(capfd)[1] == "server-setup: here: network off: it needs root: run it with sudo in front; nothing was changed\n"


def test_a_dry_run_says_what_it_would_do_anywhere_and_does_none_of_it(machine, capfd):
    machine.ancestors("bash", "sshd", "systemd")
    assert off("--dry-run") == 0
    assert said(capfd)[0][1:] == [
        "would write /etc/modprobe.d/server-tools-no-radio.conf: bluetooth, btusb, cfg80211, mt7925e kept from loading",
        "would write /etc/systemd/network/00-server-tools-off.network: every link kept down",
        "would block 2 radios", "would take down eth0, wlan0", "--dry-run: nothing was changed"]
    assert (machine.asked, machine.untouched()) == ([], True)


def test_a_file_that_cannot_be_written_is_said(machine, capfd):
    (machine.root / MODULES).mkdir()
    assert off() == 239
    err = said(capfd)[1]
    assert err.startswith("server-setup: here: network off: /etc/modprobe.d/server-tools-no-radio.conf cannot be written: ")
    assert err.endswith("; the network was not cut\n")


def test_a_read_that_fails_changes_nothing(machine, capfd):
    (machine.folder / "ip.addr").unlink()
    (machine.folder / "ip.route").unlink()
    machine.put("ip.code", "1")
    assert off() == 238
    assert "the network cannot be read" in said(capfd)[1]
    assert machine.untouched()


def test_help_names_it_and_its_exit_codes(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "server-setup network off --here [--dry-run]" in out
    assert ("  238  network off" in out, "  239  network off" in out) == (True, True)


# The boot image (seen on Lima, 19 December 2026): where dracut makes it, it holds a network file of its own that takes an address for a moment at
# every start, before /etc is read. With our file in the image too, no link comes up at all.

IMAGE = "etc/dracut.conf.d/90-server-tools-off.conf"


@pytest.fixture
def dracut(machine):
    (machine.root / IMAGE).parent.mkdir()
    return machine


def test_the_boot_image_keeps_the_links_down_too(dracut, capfd):
    assert off() == 0
    assert dracut.read(IMAGE).splitlines()[1:] == ['install_items+=" /etc/systemd/network/00-server-tools-off.network "']
    assert dracut.calls("update-initramfs") == ["-u -k all"]
    lines, _ = said(capfd)
    assert lines[3:5] == ["making the boot image anew with that file in it: about a minute", (
        "wrote /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew: no link comes up early in a start")]
    assert "ok: the links at the next start: kept down (expected kept down)" in lines
    [undo] = [line for line in lines if line.startswith("to undo it")]
    assert ("00-server-tools-off.network /etc/dracut.conf.d/90-server-tools-off.conf; " in undo, "sudo update-initramfs -u -k all; sudo reboot" in undo) == (
        True, True)


def test_a_boot_image_that_cannot_be_made_stops_it_before_the_cut(dracut, capfd):
    dracut.put("update-initramfs.code", "1")
    dracut.put("update-initramfs.err", "dracut: no space left\n")
    assert off() == 239
    assert said(capfd)[1] == ("server-setup: here: network off: the boot image cannot be made anew: update-initramfs: dracut: no space left; the "
                              "network was not cut\n")
    assert (dracut.softs(), [call for call in dracut.changes()]) == (["0", "0"], [])


def test_a_boot_image_made_before_is_not_enough_without_its_file(dracut, capfd):
    off()
    (dracut.root / IMAGE).unlink()
    said(capfd)
    dracut.typed = []
    assert off() == 238
    assert off("--dry-run") == 0
    assert ("would write /etc/dracut.conf.d/90-server-tools-off.conf, and make the boot image anew: no link comes up early in a start"
            in said(capfd)[0])


def test_the_image_that_failed_is_made_again_the_next_time(dracut):
    """The file is there after a failure, but the image was not made: it must not pass for closed."""
    dracut.put("update-initramfs.code", "1")
    assert off() == 239
    dracut.put("update-initramfs.code", "0")
    dracut.typed = ["off"]
    assert off() == 0
    assert dracut.calls("update-initramfs") == ["-u -k all"] * 2


def test_with_no_dracut_the_boot_image_is_left_alone(machine):
    assert off() == 0
    assert (machine.calls("update-initramfs"), (machine.root / "etc/dracut.conf.d").exists()) == ([], False)


@WAITING
def test_under_a_read_only_system_disk_it_is_refused(machine, capfd):
    """What it writes would go to the layer in memory, and the network would open again at the next start."""
    machine.write("proc/mounts", "LiveOS_rootfs / overlay rw,relatime,lowerdir=/run/rootfsbase 0 0\n/dev/vda1 /run/rootfsbase ext4 ro 0 0\n")
    assert off() == 238
    assert capfd.readouterr() == ("", ("server-setup: here: network off: the system disk is read-only under a layer in memory, so what keeps the network closed "
                                      f"would be gone at the next start: {typed.line('server-setup', 'read-only', 'off', '--here')} first, and restart; nothing was changed\n"))
    assert machine.untouched()


def test_with_a_writable_system_disk_it_goes_on(machine):
    machine.write("proc/mounts", "/dev/vda1 / ext4 rw,relatime 0 0\noverlay /var/lib/docker/x overlay rw 0 0\n")
    assert off() == 0
