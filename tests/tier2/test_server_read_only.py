"""Tier 2: server-setup read-only (qiang's Request 13; question 99; PLAN.md, Settled 153 and 154): the system disk read-only from the next start on, with a layer in
memory over it; whether it is; and the way back. The machine is an invented /proc, /etc, /boot and /run under a folder; its programs are stand-ins
(tests/stubs/readonly). The lines of /proc/mounts are as the throwaway Ubuntu 26.04 machine gave them on 19 December 2026."""
import os
from collections import namedtuple

import pytest
from conftest import STUBS

from servertools import serverreadonly, serversetup, typed

NOW = 1_800_000_000.0
OURS = "etc/default/grub.d/90-server-tools-read-only.cfg"
CONFIG = "boot/grub/grub.cfg"
REAL = "run/rootfsbase"
LINKS = "etc/systemd/network/00-server-tools-off.network"
MIB = 1024 * 1024
Usage = namedtuple("Usage", "total used free")
LAYER = "LiveOS_rootfs / overlay rw,relatime,lowerdir=/run/rootfsbase,upperdir=/run/overlayfs,workdir=/run/ovlwork 0 0\n/dev/vda1 /run/rootfsbase ext4 ro,relatime 0 0\n"
PLAIN = "/dev/vda1 / ext4 rw,relatime,errors=remount-ro 0 0\n"
OTHERS = ("tmpfs /run tmpfs rw,nosuid,nodev,size=399508k,mode=755 0 0\n/dev/vda15 /boot/efi vfat rw,relatime 0 0\n"
          "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n/dev/sda2 /mnt/t7 exfat ro,relatime 0 0\n/dev/nvme1n1p2 /data/my\\040films ext4 rw,relatime 0 0\n")
BOOT = "/dev/vda13 /boot ext4 rw,relatime 0 0\n"


class Machine:
    def __init__(self, folder, monkeypatch):
        self.folder, self.root = folder, folder / "root"
        monkeypatch.setenv("READONLY_TEST_DIR", str(folder))
        monkeypatch.setenv("NETWORK_TEST_DIR", str(folder))
        monkeypatch.setenv("PATH", f"{STUBS / 'readonly'}:{STUBS / 'network'}:/usr/bin:/bin")
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        self.slept = []
        self.usage = Usage(400 * MIB, 30 * MIB, 370 * MIB)
        for path in ("etc/default/grub.d", "proc", "boot/grub", "usr/lib/dracut/modules.d/70overlayfs"):
            (self.root / path).mkdir(parents=True)
        self.write("etc/default/grub.d/50-cloudimg-settings.cfg", "GRUB_TIMEOUT=0\n")
        self.write(CONFIG, "linux /vmlinuz root=UUID=1 ro quiet\n")
        self.write(LINKS, "[Match]\n")
        self.write("etc/modprobe.d/server-tools-no-radio.conf", "".join(f"install {name} /bin/false\n" for name in ("bluetooth", "btusb", "cfg80211")))
        for name in ("ip.addr", "ip.route", "ip.route6"):
            (folder / name).write_text("", encoding="utf-8")
        self.mounts(PLAIN)

    def write(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def mounts(self, root, own_boot=True):
        self.write("proc/mounts", root + (BOOT if own_boot else "") + OTHERS)
        if own_boot:
            (self.folder / "own-boot").write_text("", encoding="utf-8")
        else:
            (self.folder / "own-boot").unlink(missing_ok=True)

    def layered(self, own_boot=True):
        """The machine once it has started with the layer on: the real system disk is under /run/rootfsbase, and cannot be written."""
        self.mounts(LAYER, own_boot)
        words = 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT rd.overlay"\n'
        self.write(OURS, words)
        self.write(f"{REAL}/{OURS}", words)
        self.write(CONFIG if own_boot else f"{REAL}/{CONFIG}", "linux /vmlinuz root=UUID=1 ro quiet rd.overlay\n")
        (self.root / REAL / "etc/default/grub.d").chmod(0o555)

    def fails(self, program, words, code=1):
        (self.folder / f"{program}.code").write_text(str(code), encoding="utf-8")
        (self.folder / f"{program}.err").write_text(words + "\n", encoding="utf-8")

    def calls(self):
        path = self.folder / "calls"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


@pytest.fixture
def machine(tmp_path, monkeypatch):
    found = Machine(tmp_path, monkeypatch)
    monkeypatch.setattr(serverreadonly, "ROOT", found.root)
    monkeypatch.setattr(serverreadonly, "usage", lambda path: found.usage, raising=False)
    monkeypatch.setattr(serverreadonly, "sleep", found.slept.append, raising=False)
    yield found
    for folder in found.root.rglob("grub.d"):
        folder.chmod(0o755)


def read_only(*args):
    return serversetup.main(["read-only", *args, "--here"], now=lambda: NOW)


def said(*lines, verb):
    return "".join(f"server-setup: here: read-only {verb}: {line}\n" for line in lines)


STAYS = "stays writable, and is kept: /boot, /boot/efi, /data/my films, /data/work"
MEMORY = "all else that is written goes to memory, and is gone at the next start"


# On

def test_on_sets_it_for_the_next_start_and_says_what_stays_writable(machine, capfd):
    assert read_only("on") == 0
    assert capfd.readouterr() == (said(
        f"wrote /{OURS}, and made GRUB's settings anew: the system disk is read-only from the next start on", STAYS, MEMORY,
        f"restart now: sudo reboot; then: {typed.line('server-setup', 'read-only', 'status', '--here')}", verb="on"), "")
    assert machine.read(OURS).splitlines()[-1] == 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT rd.overlay"'
    assert machine.read(OURS).startswith("# server-tools' server-setup read-only on: ")
    assert "rd.overlay" in machine.read(CONFIG)
    assert machine.calls() == ["update-grub "]


def test_on_twice_changes_nothing_the_second_time(machine, capfd):
    assert read_only("on") == 0
    capfd.readouterr()
    assert read_only("on") == 0
    assert capfd.readouterr() == (said("nothing to do: it is set already, and takes hold at the next start: sudo reboot", verb="on"), "")
    assert machine.calls() == ["update-grub "]


def test_on_when_it_is_on(machine, capfd):
    machine.layered()
    assert read_only("on") == 0
    assert capfd.readouterr() == (said("nothing to do: the system disk is read-only already", verb="on"), "")
    assert machine.calls() == []


def test_on_dry_run_changes_nothing(machine, capfd):
    assert read_only("on", "--dry-run") == 0
    assert capfd.readouterr() == (said(
        f"would write /{OURS}, and make GRUB's settings anew: the system disk is read-only from the next start on", STAYS, MEMORY,
        "--dry-run: nothing was changed", verb="on"), "")
    assert (machine.calls(), (machine.root / OURS).exists()) == ([], False)


def test_on_before_the_network_is_closed_is_refused(machine, capfd):
    (machine.root / LINKS).unlink()
    assert read_only("on") == 244
    assert capfd.readouterr() == ("", said(
        f"the network is not closed (the links at the next start: not kept down): run {typed.line('server-setup', 'network', 'off', '--here')} first, again if it was run before: "
        "what it writes after this would be gone at the next start (to go on all the same: --network-open); nothing was changed", verb="on"))
    assert (machine.calls(), (machine.root / OURS).exists()) == ([], False)


def test_on_with_the_network_open_if_told(machine):
    (machine.root / LINKS).unlink()
    assert read_only("on", "--network-open") == 0
    assert "rd.overlay" in machine.read(CONFIG)


def test_on_is_refused_where_the_boot_image_cannot_do_it(machine, capfd):
    (machine.root / "usr/lib/dracut/modules.d/70overlayfs").rmdir()
    assert read_only("on") == 244
    assert capfd.readouterr() == ("", said(
        "this machine's boot image is not made by a dracut that has the module overlayfs (Ubuntu 26.04 has it); nothing was changed", verb="on"))
    assert machine.calls() == []


def test_on_that_fails_takes_its_file_back(machine, capfd):
    machine.fails("update-grub", "grub-mkconfig: no space left")
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said("update-grub: grub-mkconfig: no space left; our file was taken back, so nothing is changed", verb="on"))
    assert not (machine.root / OURS).exists()


def test_on_that_did_not_take_is_not_called_done(machine, capfd, monkeypatch):
    """GRUB's settings made anew without our word in them: another file may set the whole line after ours."""
    (machine.folder / "update-grub.code").write_text("0", encoding="utf-8")
    (machine.folder / "update-grub.err").write_text("", encoding="utf-8")
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said(
        "GRUB's settings do not have rd.overlay after update-grub; our file was taken back, so nothing is changed", verb="on"))
    assert not (machine.root / OURS).exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_on_where_our_file_cannot_be_written(machine, capfd):
    (machine.root / "etc/default/grub.d").chmod(0o555)
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said(f"/{OURS} cannot be written: Permission denied; nothing was changed", verb="on"))
    assert machine.calls() == []


def test_on_after_off_and_before_the_restart_waits_for_it(machine, capfd):
    machine.layered()
    read_only("off")
    capfd.readouterr()
    before = machine.calls()
    assert read_only("on") == 244
    assert capfd.readouterr() == ("", said("read-only off was run since the last start: restart first (sudo reboot); nothing was changed", verb="on"))
    assert machine.calls() == before


def test_on_is_refused_where_work_is_not_a_disk_of_its_own(machine, capfd):
    machine.write("proc/mounts", PLAIN + BOOT + OTHERS.replace("/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n", ""))
    assert serverreadonly.turn_on(False, False, False) == 244
    assert capfd.readouterr() == ("", said(
        "/data/work is not a disk of its own: what is written there is in the memory layer, and gone at the next start; mount its disk first "
        "(to go on all the same: --work-on-the-system-disk); nothing was changed", verb="on"))
    assert (machine.calls(), (machine.root / OURS).exists()) == ([], False)


def test_on_dry_run_is_refused_the_same_where_work_is_not_a_disk_of_its_own(machine, capfd):
    machine.write("proc/mounts", PLAIN + OTHERS.replace("/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n", ""))
    assert serverreadonly.turn_on(False, True, False) == 244
    assert "is not a disk of its own" in capfd.readouterr().err


def test_on_where_work_is_not_a_disk_of_its_own_if_told(machine):
    machine.write("proc/mounts", PLAIN + BOOT + OTHERS.replace("/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n", ""))
    assert serverreadonly.turn_on(False, False, True) == 0
    assert "rd.overlay" in machine.read(CONFIG)


# Status

def test_status_passes_when_it_is_on(machine, capfd):
    machine.layered()
    assert read_only("status") == 0
    assert capfd.readouterr() == (said(
        "ok: the system disk: read-only, under a layer in memory (expected read-only, under a layer in memory)",
        "ok: the next start: read-only too (expected read-only too)",
        "ok: the layer in memory: 30 MiB of 400 MiB used, 7% (expected under 80%)",
        "to note: writable besides it, and kept: /boot, /boot/efi, /data/my films, /data/work",
        "read-only status passed: 3 ok, 1 to note", verb="status"), "")
    assert machine.calls() == []


def test_status_says_a_writable_system_disk(machine, capfd):
    assert read_only("status") == 246
    assert capfd.readouterr() == (said(
        "NOT OK: the system disk: writable: read-only is off (expected read-only, under a layer in memory)",
        "NOT OK: the next start: writable: read-only is off (expected read-only too)",
        "to note: writable besides it, and kept: /boot, /boot/efi, /data/my films, /data/work",
        "read-only status NOT passed: 2 not ok, 0 ok, 1 to note", verb="status"), "")


def test_status_between_on_and_the_restart(machine, capfd):
    read_only("on")
    capfd.readouterr()
    assert read_only("status") == 246
    out = capfd.readouterr().out
    assert "NOT OK: the system disk: writable until the restart (expected read-only, under a layer in memory)" in out
    assert "ok: the next start: read-only too (expected read-only too)" in out


def test_status_between_off_and_the_restart(machine, capfd):
    machine.layered()
    read_only("off")
    capfd.readouterr()
    assert read_only("status") == 246
    out = capfd.readouterr().out
    assert "ok: the system disk: read-only, under a layer in memory (expected read-only, under a layer in memory)" in out
    assert "NOT OK: the next start: writable: read-only is off (expected read-only too)" in out


def test_status_says_a_layer_that_is_nearly_full(machine, capfd):
    """It is shared with all else in /run: a machine whose layer is full fails in odd ways."""
    machine.layered()
    machine.usage = Usage(400 * MIB, 320 * MIB, 80 * MIB)
    assert read_only("status") == 246
    assert "NOT OK: the layer in memory: 320 MiB of 400 MiB used, 80% (expected under 80%)" in capfd.readouterr().out


def test_status_reads_the_real_disks_settings_where_boot_is_on_it(machine, capfd):
    machine.layered(own_boot=False)
    assert read_only("status") == 0
    assert "writable besides it, and kept: /boot/efi, /data/my films, /data/work" in capfd.readouterr().out


# Off

OPENED = ["mount -o remount,rw /run/rootfsbase", "mount --bind --make-private /dev /run/rootfsbase/dev", "mount --bind --make-private /proc /run/rootfsbase/proc",
          "mount --bind --make-private /sys /run/rootfsbase/sys", "mount --bind --make-private /run /run/rootfsbase/run"]
CLOSED = ["umount /run/rootfsbase/run", "umount /run/rootfsbase/sys", "umount /run/rootfsbase/proc", "umount /run/rootfsbase/dev",
          "mount -o remount,ro /run/rootfsbase"]
BOOT_IN = ["mount --bind --make-private /boot /run/rootfsbase/boot", "mount --bind --make-private /boot/efi /run/rootfsbase/boot/efi"]
BOOT_OUT = ["umount /run/rootfsbase/boot/efi", "umount /run/rootfsbase/boot"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_changes_the_real_disk_and_closes_it_again(machine, capfd):
    machine.layered()
    assert read_only("off") == 0
    assert capfd.readouterr() == (said(
        f"took away /{OURS}, and made GRUB's settings anew: the system disk is writable from the next start on, until read-only on",
        "restart now: sudo reboot", verb="off"), "")
    assert not (machine.root / REAL / OURS).exists()
    assert "rd.overlay" not in machine.read(CONFIG)
    assert machine.calls() == [*OPENED, *BOOT_IN, "chroot /run/rootfsbase update-grub", *BOOT_OUT, *CLOSED]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_where_boot_is_on_the_system_disk(machine):
    machine.layered(own_boot=False)
    assert read_only("off") == 0
    assert "rd.overlay" not in machine.read(f"{REAL}/{CONFIG}")
    assert machine.calls() == [*OPENED, BOOT_IN[1], "chroot /run/rootfsbase update-grub", BOOT_OUT[0], *CLOSED]


def test_off_before_the_restart_takes_it_back(machine, capfd):
    read_only("on")
    capfd.readouterr()
    assert read_only("off") == 0
    assert capfd.readouterr() == (said(
        f"took away /{OURS}, and made GRUB's settings anew: the system disk stays writable, until read-only on", verb="off"), "")
    assert machine.calls() == ["update-grub ", "update-grub "]
    assert "rd.overlay" not in machine.read(CONFIG)


def test_off_when_it_is_off(machine, capfd):
    assert read_only("off") == 0
    assert capfd.readouterr() == (said("nothing to do: the system disk is writable already", verb="off"), "")
    assert machine.calls() == []


def test_off_twice_changes_nothing_the_second_time(machine, capfd):
    machine.layered()
    read_only("off")
    capfd.readouterr()
    before = machine.calls()
    assert read_only("off") == 0
    assert capfd.readouterr() == (said("nothing to do: the system disk is writable from the next start on: sudo reboot", verb="off"), "")
    assert machine.calls() == before


def test_off_dry_run_changes_nothing(machine, capfd):
    machine.layered()
    assert read_only("off", "--dry-run") == 0
    assert capfd.readouterr() == (said(
        f"would take away /{OURS}, and make GRUB's settings anew: the system disk is writable from the next start on, until read-only on",
        "--dry-run: nothing was changed", verb="off"), "")
    assert machine.calls() == []


def test_off_that_fails_puts_its_file_back_and_closes_the_real_disk(machine, capfd):
    machine.layered()
    machine.fails("chroot", "grub-probe: error: no such device")
    assert read_only("off") == 245
    assert capfd.readouterr() == ("", said(
        "update-grub: grub-probe: error: no such device; our file was put back, so the system disk stays read-only", verb="off"))
    assert "rd.overlay" in machine.read(f"{REAL}/{OURS}")
    assert machine.calls()[-7:] == [*BOOT_OUT, *CLOSED]


def test_off_where_the_real_disk_cannot_be_opened(machine, capfd):
    machine.layered()
    machine.fails("mount", "mount: cannot remount /dev/vda1 read-write, is write-protected", 32)
    assert read_only("off") == 245
    assert capfd.readouterr() == ("", said(
        "mount: cannot remount /dev/vda1 read-write, is write-protected; nothing was changed", verb="off"))
    assert "rd.overlay" in machine.read(f"{REAL}/{OURS}")
    assert not any(call.startswith("chroot") for call in machine.calls())


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_where_the_disk_opens_but_is_not_ready_closes_it_again(machine, capfd):
    machine.layered()
    (machine.folder / "no-bind").write_text("", encoding="utf-8")
    assert read_only("off") == 245
    assert capfd.readouterr() == ("", said("mount: bind failed, for the test; nothing was changed", verb="off"))
    assert machine.calls() == [*OPENED[:2], CLOSED[-1]]
    assert "rd.overlay" in machine.read(f"{REAL}/{OURS}")


def test_off_that_did_not_take_is_not_called_done(machine, capfd):
    """Another file of GRUB's has the word too."""
    machine.layered()
    (machine.folder / "chroot.code").write_text("0", encoding="utf-8")
    assert read_only("off") == 245
    assert capfd.readouterr().err == said(
        "GRUB's settings still have rd.overlay after update-grub; our file was put back, so the system disk stays read-only", verb="off")
    assert "rd.overlay" in machine.read(f"{REAL}/{OURS}")


def test_off_tries_again_when_a_place_is_busy_for_a_moment(machine, capfd):
    """Something that update-grub started may still have a file open in /run (seen on 19 December 2026)."""
    machine.layered()
    (machine.folder / "busy").write_text("1\n2\n", encoding="utf-8")
    assert read_only("off") == 0
    assert capfd.readouterr().err == ""
    assert machine.slept == [1, 1]
    assert machine.calls()[-1] == CLOSED[-1]


def test_off_does_not_try_for_ever(machine):
    machine.layered()
    (machine.folder / "busy").write_text("busy\n" * 1000, encoding="utf-8")
    assert read_only("off") == 245
    assert len(machine.slept) == 10


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_that_cannot_close_the_real_disk_again_says_so(machine, capfd):
    machine.layered()
    machine.fails("umount", "umount: /run/rootfsbase/run: target is busy.", 32)
    assert read_only("off") == 245
    out, err = capfd.readouterr()
    assert out.startswith(said(f"took away /{OURS}, and made GRUB's settings anew: the system disk is writable from the next start on, until read-only on", verb="off"))
    assert machine.calls()[-1] == CLOSED[-1]
    assert err == said("umount: /run/rootfsbase/run: target is busy.; the real system disk is read-only again, but what was mounted on it for this is not all off: restart now", verb="off")


# All three

@pytest.mark.parametrize("verb", ["on", "status", "off"])
def test_it_needs_root(machine, capfd, monkeypatch, verb):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert read_only(verb) == {"on": 244, "status": 246, "off": 244}[verb]
    assert capfd.readouterr() == ("", said("it needs root: run it with sudo in front; nothing was changed", verb=verb))
    assert machine.calls() == []


@pytest.mark.parametrize("verb", ["on", "status", "off"])
def test_a_machine_that_cannot_be_read_is_said(machine, capfd, verb):
    (machine.root / "proc/mounts").unlink()
    assert read_only(verb) == {"on": 244, "status": 246, "off": 244}[verb]
    assert capfd.readouterr() == ("", said("/proc/mounts cannot be read: No such file or directory; nothing was changed", verb=verb))


# A machine that starts without an initramfs (AWS's Ubuntu cloud image: /etc/default/grub.d/40-force-partuuid.cfg sets GRUB_FORCE_PARTUUID, and GRUB's first
# entry then loads no initramfs, so dracut never reads rd.overlay; seen on virtual Miao on 22 December 2026, 18:13Z; PLAN.md, Settled 212)

FORCE = "etc/default/grub.d/40-force-partuuid.cfg"
INITRDLESS = "attempting initrdless boot"
OLD_OURS = ("# server-tools' server-setup read-only on: the system disk read-only under a layer in memory; take it away with read-only off.\n"
            'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT rd.overlay"\n')


def starts_without_an_initramfs(machine):
    machine.write(FORCE, "# Force boot without an initramfs by setting GRUB_FORCE_PARTUUID\nGRUB_FORCE_PARTUUID=a4ab7458-b04e-401a-ad4a-c1a1d5b613e3\n")


def test_on_turns_off_the_start_without_an_initramfs(machine, capfd):
    starts_without_an_initramfs(machine)
    assert read_only("on") == 0
    assert capfd.readouterr() == (said(
        f"wrote /{OURS}, and made GRUB's settings anew: the system disk is read-only from the next start on", STAYS, MEMORY,
        f"restart now: sudo reboot; then: {typed.line('server-setup', 'read-only', 'status', '--here')}", verb="on"), "")
    assert "GRUB_FORCE_PARTUUID=" in machine.read(OURS).splitlines()
    assert machine.read(OURS).splitlines()[-1] == 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT rd.overlay"'
    assert "rd.overlay" in machine.read(CONFIG) and INITRDLESS not in machine.read(CONFIG)
    assert machine.read(FORCE).endswith("GRUB_FORCE_PARTUUID=a4ab7458-b04e-401a-ad4a-c1a1d5b613e3\n")   # the image's own file is not touched
    assert machine.calls() == ["update-grub "]


def test_on_writes_the_line_also_where_nothing_starts_without_an_initramfs(machine):
    assert read_only("on") == 0
    assert "GRUB_FORCE_PARTUUID=" in machine.read(OURS).splitlines()
    assert INITRDLESS not in machine.read(CONFIG)


def test_on_that_cannot_turn_off_the_start_without_an_initramfs_takes_its_file_back(machine, capfd):
    starts_without_an_initramfs(machine)
    (machine.folder / "force-stays").write_text("", encoding="utf-8")
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said(
        "GRUB's settings still start the machine without an initramfs first (GRUB_FORCE_PARTUUID), and rd.overlay needs one; "
        "our file was taken back, so nothing is changed", verb="on"))
    assert not (machine.root / OURS).exists()
    assert machine.calls() == ["update-grub ", "update-grub "]


def test_on_mends_an_earlier_setting_that_starts_without_an_initramfs(machine, capfd):
    starts_without_an_initramfs(machine)
    machine.write(OURS, OLD_OURS)
    machine.write(CONFIG, f"linux /vmlinuz root=UUID=1 ro quiet rd.overlay\necho 'GRUB_FORCE_PARTUUID set, {INITRDLESS}.'\n")
    assert read_only("on") == 0
    assert capfd.readouterr() == (said(
        f"wrote /{OURS}, and made GRUB's settings anew: the system disk is read-only from the next start on", STAYS, MEMORY,
        f"restart now: sudo reboot; then: {typed.line('server-setup', 'read-only', 'status', '--here')}", verb="on"), "")
    assert "GRUB_FORCE_PARTUUID=" in machine.read(OURS).splitlines()
    assert INITRDLESS not in machine.read(CONFIG)
    assert machine.calls() == ["update-grub "]


def test_on_dry_run_says_it_would_mend_an_earlier_setting_and_changes_nothing(machine, capfd):
    starts_without_an_initramfs(machine)
    machine.write(OURS, OLD_OURS)
    machine.write(CONFIG, f"linux /vmlinuz root=UUID=1 ro quiet rd.overlay\necho 'GRUB_FORCE_PARTUUID set, {INITRDLESS}.'\n")
    assert read_only("on", "--dry-run") == 0
    assert capfd.readouterr() == (said(
        f"would write /{OURS}, and make GRUB's settings anew: the system disk is read-only from the next start on", STAYS, MEMORY,
        "--dry-run: nothing was changed", verb="on"), "")
    assert (machine.read(OURS), machine.calls()) == (OLD_OURS, [])


def test_status_says_the_next_start_would_be_without_an_initramfs(machine, capfd):
    starts_without_an_initramfs(machine)
    machine.write(OURS, OLD_OURS)
    machine.write(CONFIG, f"linux /vmlinuz root=UUID=1 ro quiet rd.overlay\necho 'GRUB_FORCE_PARTUUID set, {INITRDLESS}.'\n")
    assert read_only("status") == 246
    out = capfd.readouterr().out
    assert ("NOT OK: the next start: read-only, but GRUB starts the machine without an initramfs first, so the layer is not made: "
            "run read-only on again (expected read-only too)") in out
    assert machine.calls() == []


def test_status_says_the_last_start_was_without_an_initramfs(machine, capfd):
    machine.write("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=PARTUUID=a4ab ro console=ttyS0 rd.overlay panic=-1\n")
    (machine.folder / "initrd-time").write_text("0\n", encoding="utf-8")
    assert read_only("status") == 246
    assert capfd.readouterr() == (said(
        "NOT OK: the system disk: writable: read-only is off (expected read-only, under a layer in memory)",
        "NOT OK: the next start: writable: read-only is off (expected read-only too)",
        "NOT OK: the last start: without an initramfs, so rd.overlay was not read (expected the layer made from rd.overlay)",
        "to note: writable besides it, and kept: /boot, /boot/efi, /data/my films, /data/work",
        "read-only status NOT passed: 3 not ok, 0 ok, 1 to note", verb="status"), "")
    assert machine.calls() == ["systemctl show --property=InitRDTimestampMonotonic --value"]


def test_status_says_the_last_start_had_its_initramfs_but_no_layer(machine, capfd):
    machine.write("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=UUID=1 ro quiet rd.overlay\n")
    assert read_only("status") == 246
    assert ("NOT OK: the last start: with an initramfs, but no layer was made (expected the layer made from rd.overlay)"
            in capfd.readouterr().out)


def test_status_says_when_it_cannot_tell_how_the_last_start_was_made(machine, capfd):
    machine.write("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=UUID=1 ro quiet rd.overlay\n")
    machine.fails("systemctl", "Failed to connect to bus: No such file or directory")
    assert read_only("status") == 246
    assert ("NOT OK: the last start: no layer was made, and whether it had an initramfs is not known "
            "(systemctl: Failed to connect to bus: No such file or directory) (expected the layer made from rd.overlay)" in capfd.readouterr().out)


def test_status_says_nothing_of_the_last_start_when_rd_overlay_was_not_on_its_command_line(machine, capfd):
    machine.write("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=UUID=1 ro quiet\n")
    assert read_only("status") == 246
    assert "the last start" not in capfd.readouterr().out
    assert machine.calls() == []


def test_status_says_nothing_of_the_last_start_under_the_layer(machine, capfd):
    machine.layered()
    machine.write("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=UUID=1 ro quiet rd.overlay\n")
    assert read_only("status") == 0
    assert "the last start" not in capfd.readouterr().out
    assert machine.calls() == []


def test_on_says_so_when_update_grub_fails_again_after_taking_its_file_back(machine, capfd):
    starts_without_an_initramfs(machine)
    (machine.folder / "force-stays").write_text("", encoding="utf-8")
    (machine.folder / "update-grub.fail-second").write_text("update-grub: no space left, for the test\n", encoding="utf-8")
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said(
        "GRUB's settings still start the machine without an initramfs first (GRUB_FORCE_PARTUUID), and rd.overlay needs one; "
        "our file was taken back, but update-grub failed again (update-grub: no space left, for the test): "
        "GRUB's settings may still hold rd.overlay: run update-grub", verb="on"))
    assert not (machine.root / OURS).exists()


def test_on_that_cannot_mend_an_earlier_setting_puts_it_back_as_it_was(machine, capfd):
    starts_without_an_initramfs(machine)
    machine.write(OURS, OLD_OURS)
    machine.write(CONFIG, f"linux /vmlinuz root=UUID=1 ro quiet rd.overlay\necho 'GRUB_FORCE_PARTUUID set, {INITRDLESS}.'\n")
    (machine.folder / "force-stays").write_text("", encoding="utf-8")
    assert read_only("on") == 245
    assert capfd.readouterr() == ("", said(
        "GRUB's settings still start the machine without an initramfs first (GRUB_FORCE_PARTUUID), and rd.overlay needs one; "
        "our earlier file was put back as it was, so nothing is changed", verb="on"))
    assert machine.read(OURS) == OLD_OURS
    assert machine.calls() == ["update-grub ", "update-grub "]
