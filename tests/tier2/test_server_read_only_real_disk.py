"""Tier 2: the real system disk under the read-only layer is looked at, and not only the layer (gardener's Request 143; PLAN.md, Settled 374). `read-only off` opens it for writing, and where it could not be closed again
a private drive was opened all the same, with "read-only, under a layer in memory" said of a disk that could be written. The invented machine is that of the read-only tests."""
import pytest
from test_cleanroom_checks import WELL, box, cleanroom  # noqa: F401
from test_server_read_only import (  # noqa: F401
    machine,
    read_only,
    said,
)

from servertools import cleanroomsteps, serverplace, serverreadonly

RO = "/dev/vda1 /run/rootfsbase ext4 ro,relatime 0 0\n"
OPEN = "read-only, under a layer in memory, but the real disk below it can be written: restart the machine first (sudo reboot)"
UNKNOWN = "read-only, under a layer in memory, but whether the real disk below it is read-only cannot be told: restart the machine first (sudo reboot)"
REAL_DISKS = pytest.mark.parametrize(("real", "found"), [(RO.replace(" ro,", " rw,"), OPEN), ("", UNKNOWN), (RO.replace("ro,relatime", "relatime"), UNKNOWN), (RO + RO.replace(" ro,", " rw,"), OPEN)],
                                     ids=["open", "not there", "options that cannot be read", "the last mount counts"])
BUSY = "mount: /run/rootfsbase: mount point is busy."
STILL_OPEN = "the real system disk is still open under the layer: restart now"


def has(machine, real):  # noqa: F811
    """The real disk is mounted so."""
    text = machine.read("proc/mounts")
    assert RO in text
    machine.write("proc/mounts", text.replace(RO, real))


def busy(machine, times):  # noqa: F811
    (machine.folder / "mount-busy").write_text("busy\n" * times, encoding="utf-8")


@REAL_DISKS
def test_status_says_a_real_disk_that_is_not_read_only(machine, capfd, real, found):  # noqa: F811
    machine.layered()
    has(machine, real)
    assert read_only("status") == 246
    assert f"NOT OK: the system disk: {found} (expected read-only, under a layer in memory)" in capfd.readouterr().out


@REAL_DISKS
@pytest.mark.parametrize("command", [("open", "c07"), ("backup", "c07", "c08")], ids=["open", "backup"])
def test_no_private_drive_is_opened_over_it(box, capfd, real, found, command):  # noqa: F811
    has(box, real)
    capfd.readouterr()
    assert cleanroom(*command, "--dry-run") == 3
    assert f"cleanroom: NOT OK: the system disk: {found} (expected read-only, under a layer in memory)" in capfd.readouterr().out.splitlines()


def test_one_that_is_read_only_is_called_so(box, capfd):  # noqa: F811
    cleanroom("open", "c07", "--dry-run")
    assert f"cleanroom: {WELL[0]}" in capfd.readouterr().out.splitlines()


def test_off_tries_again_while_the_real_disk_is_busy(machine, capfd):  # noqa: F811
    """`mount` says it in its first line, and dmesg(1) in its last."""
    machine.layered()
    busy(machine, 2)
    assert read_only("off") == 0
    assert capfd.readouterr().err == "" and machine.slept == [1, 1] and RO in machine.read("proc/mounts")


def test_off_that_cannot_close_it_says_why_and_the_next_one_too(machine, capfd):  # noqa: F811
    machine.layered()
    busy(machine, 1000)
    assert read_only("off") == 245
    assert capfd.readouterr().err == said(f"{BUSY}; {STILL_OPEN}", verb="off") and len(machine.slept) == 10
    assert read_only("off") == 244
    assert capfd.readouterr() == ("", said(f"it was taken away already, but {STILL_OPEN} (sudo reboot); nothing was changed", verb="off"))


def test_and_so_does_one_that_failed_before_it(machine, capfd):  # noqa: F811
    machine.layered()
    machine.fails("chroot", "grub-probe: error: no such device")
    busy(machine, 1000)
    assert read_only("off") == 245
    assert capfd.readouterr().err == said(f"update-grub: grub-probe: error: no such device; our file was put back, so the system disk stays read-only; {BUSY}; {STILL_OPEN}", verb="off")
    capfd.readouterr()
    assert read_only("on") == 244
    assert capfd.readouterr().err == said("the real system disk can be written under the layer: restart first (sudo reboot); nothing was changed", verb="on")


def test_and_so_does_one_that_could_not_make_it_ready(machine, capfd):  # noqa: F811
    machine.layered()
    (machine.folder / "no-bind").touch()
    busy(machine, 1000)
    assert read_only("off") == 245
    assert capfd.readouterr().err == said(f"mount: bind failed, for the test; nothing was changed; {BUSY}; {STILL_OPEN}", verb="off")


def test_where_it_cannot_be_looked_at_any_more_that_is_said(machine, capfd, monkeypatch):  # noqa: F811
    machine.layered()
    looked, real = [], serverreadonly.Machine.__init__

    def once(self):
        looked.append(self)
        if len(looked) > 1:
            raise serverreadonly.Failed("/proc/mounts cannot be read: Input/output error; nothing was changed")
        real(self)
    monkeypatch.setattr(serverreadonly.Machine, "__init__", once)
    assert read_only("off") == 245
    assert "whether the real system disk is read-only again under the layer cannot be told (/proc/mounts cannot be read: Input/output error; nothing was changed): restart now" in capfd.readouterr().err


def test_what_is_mounted_meanwhile_does_not_come_up_below_it(machine):  # noqa: F811
    """In the first seconds after a start each login prompt mounts something in /run, and the bound one was busy with it then."""
    machine.layered()
    assert read_only("off") == 0
    bound = [call for call in machine.calls() if "--bind" in call]
    assert len(bound) == 6 and all(call.startswith("mount --bind --make-private /") for call in bound)


def test_a_drive_that_cannot_be_mounted_says_why(box, monkeypatch):  # noqa: F811
    """Everywhere where `mount` fails: its last line is no cause."""
    monkeypatch.setattr(serverreadonly.subprocess, "run", lambda argv, **_: serverreadonly.subprocess.CompletedProcess(
        argv, 32, "", "mount: /mnt/x: wrong fs type, bad option, bad superblock on /dev/mapper/c07, missing codepage or helper program, or other error.\n       dmesg(1) may have more information after failed mount system call.\n"))
    with pytest.raises(cleanroomsteps.Failed) as failed:
        cleanroomsteps.mount("c07", "/mnt/x")
    assert str(failed.value) == "mount: /mnt/x: wrong fs type, bad option, bad superblock on /dev/mapper/c07, missing codepage or helper program, or other error."


def test_dmesg_alone_is_better_than_nothing():
    assert serverplace.last_line("dmesg(1) may have more information after failed mount system call.\n") == "dmesg(1) may have more information after failed mount system call."
