"""Tier 2: server-boot mount, a memory disk made before the programs start (model-manager's Request 49, item 1; PLAN.md, "server-boot mount,
server-boot add --sandbox, card's SANDBOX= and run --no-output", and open question 119).

`server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER` writes a systemd mount unit (tmpfs, `nosuid,nodev`, NEVER
`noexec`: llama-swap is unpacked into it and run) under /etc/systemd/system, wanted by local-fs.target, and has systemd mount it. The machine
is the invented one of test_server_boot.py (its /etc, /proc and /data under a folder; systemctl a stand-in); servertools/serverbootmount.py,
which does not exist yet, takes its root from servertools.serverboot.ROOT, so each test imports it itself and fails until it does."""
import json
import os

import pytest
from conftest import STUBS
from test_server_boot import LAYER, UNITS, Machine

from servertools import serverboot, servernetworkoff

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

MOUNT = "run-casual.mount"
MEMINFO = "MemTotal:       16777216 kB\nMemFree:         8000000 kB\n"
SHOWN = "ActiveState=active\nSubState=mounted\nUnitFileState=enabled\n"

UNIT = """\
# server-boot mount {"path": "/run/casual", "size": "4G", "mode": "0700", "owner": "root"}
# Written by server-tools' server-boot mount add: take it away with server-boot mount remove.
[Unit]
Description=server-boot: memory disk /run/casual

[Mount]
What=tmpfs
Where=/run/casual
Type=tmpfs
Options=size=4G,mode=0700,uid=0,gid=0,nosuid,nodev

[Install]
WantedBy=local-fs.target
"""


def mounts():
    from servertools import serverbootmount
    return serverbootmount


@pytest.fixture
def machine(tmp_path, monkeypatch):
    found = Machine(tmp_path)
    found.write("proc/meminfo", MEMINFO)
    (found.folder / "after-start").write_text(SHOWN, encoding="utf-8")
    monkeypatch.setenv("BOOT_TEST_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{STUBS / 'boot'}:/usr/bin:/bin")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverboot, "ROOT", found.root)
    monkeypatch.setattr(servernetworkoff, "ROOT", found.root)
    monkeypatch.setattr(serverboot, "sleep", found.slept.append, raising=False)
    return found


def said(verb, *lines, path="/run/casual"):
    return "".join(f"server-boot: mount {verb}: {path}: {line}\n" for line in lines)


def add(**changed):
    given = {"path": "/run/casual", "size": "4G", "mode": "0700", "owner": "root", "dry_run": False}
    return mounts().add(**{**given, **changed})


def unit_file(machine, name=MOUNT):
    return machine.root / UNITS / name


@pytest.fixture
def added(machine, capfd):
    """The machine with /run/casual added, and nothing said or called yet."""
    assert add() == 0
    capfd.readouterr()
    machine.calls()
    return machine


# add

@WAITING
def test_add_writes_the_unit_mounts_it_and_says_so(machine, capfd):
    assert add() == 0
    assert capfd.readouterr() == (said(
        "add", f"wrote /{UNITS}/{MOUNT}: a memory disk of 4G, mode 0700, owner root, made at each start",
        "mounted now: what is written in it is gone when the machine stops, or when mount remove runs"), "")
    assert unit_file(machine).read_text(encoding="utf-8") == UNIT
    assert machine.calls() == ["daemon-reload", f"enable --now {MOUNT}"]


@WAITING
def test_the_options_are_never_noexec(machine):
    assert add() == 0
    options = [line for line in unit_file(machine).read_text(encoding="utf-8").splitlines() if line.startswith("Options=")]
    assert options == ["Options=size=4G,mode=0700,uid=0,gid=0,nosuid,nodev"]
    assert "noexec" not in unit_file(machine).read_text(encoding="utf-8")


@WAITING
def test_the_name_of_the_unit_follows_the_path(machine):
    assert add(path="/run/chat_2", size="512M", mode="0750") == 0
    assert (machine.root / UNITS / "run-chat_2.mount").read_text(encoding="utf-8").splitlines()[0] == (
        '# server-boot mount {"path": "/run/chat_2", "size": "512M", "mode": "0750", "owner": "root"}')
    assert machine.calls() == ["daemon-reload", "enable --now run-chat_2.mount"]


@WAITING
def test_dry_run_shows_the_unit_and_changes_nothing(machine, capfd):
    assert add(dry_run=True) == 0
    assert capfd.readouterr() == (said("add", f"would write /{UNITS}/{MOUNT}:") + UNIT + said("add", "--dry-run: nothing was changed"), "")
    assert not unit_file(machine).exists()
    assert machine.calls() == []


@WAITING
@pytest.mark.parametrize("size", ["8G", "8192M"])
def test_a_size_of_half_the_memory_is_allowed(machine, size):
    assert add(size=size) == 0


@WAITING
def test_a_size_over_half_the_memory_is_refused(machine, capfd):
    assert add(size="9G") == 247
    assert capfd.readouterr() == ("", said(
        "add", "a memory disk of 9G is more than half of this machine's memory (16G): give 8G or less; nothing was changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == []


@WAITING
def test_a_machine_whose_memory_cannot_be_read_is_refused(machine, capfd):
    (machine.root / "proc/meminfo").unlink()
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "/proc/meminfo cannot be read, so the size cannot be checked; nothing was changed"))
    assert not unit_file(machine).exists()


@WAITING
def test_a_unit_there_already_is_refused(added, capfd):
    assert add() == 247
    assert capfd.readouterr() == ("", said(
        "add", "it is there already: server-boot --here mount remove --path /run/casual first; nothing was changed"))
    assert added.calls() == []
    assert unit_file(added).read_text(encoding="utf-8") == UNIT


@WAITING
def test_something_else_mounted_there_is_refused(machine, capfd):
    machine.write("proc/mounts", "/dev/vda1 / ext4 rw,relatime 0 0\ntmpfs /run/casual tmpfs rw,nosuid,nodev,size=1024k 0 0\n")
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "something else is mounted at /run/casual already; nothing was changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == []


@WAITING
def test_a_user_that_is_not_there_is_refused(machine, capfd):
    assert add(owner="nosuchuser-x") == 247
    assert capfd.readouterr() == ("", said("add", "there is no user nosuchuser-x on this machine; nothing was changed"))
    assert not unit_file(machine).exists()


@WAITING
def test_without_root_it_is_refused(machine, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "it needs root: run it with sudo in front; nothing was changed"))
    assert not unit_file(machine).exists()


@WAITING
def test_under_a_layer_in_memory_it_is_refused(machine, capfd):
    machine.write("proc/mounts", LAYER)
    assert add() == 247
    assert capfd.readouterr() == ("", said(
        "add", "the system disk is read-only under a layer in memory, so this would be undone at the next start: "
        "server-setup read-only off first, and restart; nothing was changed"))
    assert not unit_file(machine).exists()


@WAITING
def test_a_unit_systemd_will_not_take_is_taken_back(machine, capfd):
    machine.fails("enable", "Failed to enable unit: invalid")
    assert add() == 248
    assert capfd.readouterr() == ("", said("add", "systemctl: Failed to enable unit: invalid; the unit was taken back, so nothing is changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == ["daemon-reload", f"enable --now {MOUNT}", f"disable --now {MOUNT}", "daemon-reload"]


@WAITING
def test_a_unit_that_cannot_be_written_is_refused_plainly(machine, capfd):
    (machine.root / UNITS).chmod(0o500)
    try:
        assert add() == 248
    finally:
        (machine.root / UNITS).chmod(0o700)
    assert capfd.readouterr() == ("", said("add", f"/{UNITS}/{MOUNT} cannot be written: Permission denied; nothing was changed"))


# remove

@WAITING
def test_remove_unmounts_and_takes_the_unit_away(added, capfd):
    assert mounts().remove("/run/casual", False) == 0
    assert capfd.readouterr() == (said(
        "remove", f"took away /{UNITS}/{MOUNT}: it is unmounted, and what was in it is gone, and it is made no more at a start"), "")
    assert not unit_file(added).exists()
    assert added.calls() == [f"disable --now {MOUNT}", "daemon-reload", f"reset-failed {MOUNT}"]


@WAITING
def test_remove_dry_run_changes_nothing(added, capfd):
    assert mounts().remove("/run/casual", True) == 0
    assert capfd.readouterr() == (said(
        "remove", f"would take away /{UNITS}/{MOUNT}: it would be unmounted, and what is in it would be gone",
        "--dry-run: nothing was changed"), "")
    assert unit_file(added).exists()
    assert added.calls() == []


@WAITING
def test_remove_of_a_mount_that_is_not_added_says_so(machine, capfd):
    assert mounts().remove("/run/casual", False) == 249
    assert capfd.readouterr() == ("", said("remove", "there is no such memory disk: server-boot --here mount list says what there is"))


@WAITING
def test_remove_refuses_while_a_program_needs_the_mount(added, capfd):
    unit = added.root / UNITS / "server-boot-in-house-tools.page.service"
    unit.write_text("[Unit]\nRequiresMountsFor=/data/work /run/casual\n[Service]\nExecStart=/x\n", encoding="utf-8")
    (added.root / UNITS / "server-boot-film.other.service").write_text("[Unit]\nRequiresMountsFor=/data/work\n", encoding="utf-8")
    assert mounts().remove("/run/casual", False) == 247
    assert capfd.readouterr() == ("", said(
        "remove", "server-boot-in-house-tools.page.service needs it: server-boot --here remove that program first; nothing was changed"))
    assert unit_file(added).exists()
    assert added.calls() == []


@WAITING
def test_remove_that_systemd_cannot_do_takes_nothing_away(added, capfd):
    added.fails("disable", "Failed to stop run-casual.mount: Unit is busy")
    assert mounts().remove("/run/casual", False) == 248
    assert capfd.readouterr() == ("", said("remove", "systemctl: Failed to stop run-casual.mount: Unit is busy; nothing was taken away"))
    assert unit_file(added).exists()


@WAITING
def test_remove_without_root_is_refused(added, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert mounts().remove("/run/casual", False) == 247
    assert capfd.readouterr() == ("", said("remove", "it needs root: run it with sudo in front; nothing was changed"))
    assert unit_file(added).exists()


# list and status

@WAITING
def test_list_with_nothing_added_says_so(machine, capfd):
    assert mounts().list_all() == 0
    assert capfd.readouterr() == ("server-boot: mount list: no memory disk is added\n", "")


@WAITING
def test_list_says_each_memory_disk_and_whether_it_is_mounted(added, capfd):
    assert add(path="/run/chat_2", size="512M", mode="0750") == 0
    added.shows("ActiveState=inactive\nSubState=dead\nUnitFileState=enabled\n", "run-chat_2.mount")
    capfd.readouterr()
    assert mounts().list_all() == 0
    assert capfd.readouterr() == (
        said("list", "mounted, 4G, mode 0700, owner root")
        + said("list", "NOT mounted (systemd says inactive), 512M, mode 0750, owner root", path="/run/chat_2"), "")


@WAITING
def test_list_ignores_a_mount_unit_that_is_not_ours(added, capfd):
    (added.root / UNITS / "run-other.mount").write_text("[Mount]\nWhere=/run/other\n", encoding="utf-8")
    assert mounts().list_all() == 0
    assert capfd.readouterr() == (said("list", "mounted, 4G, mode 0700, owner root"), "")


@WAITING
def test_status_of_a_mounted_disk_is_zero(added, capfd):
    assert mounts().status("/run/casual") == 0
    assert capfd.readouterr() == (said("status", "mounted, 4G, mode 0700, owner root", "made at each start of the machine"), "")


@WAITING
def test_status_of_a_disk_that_is_not_mounted_says_what_systemd_says(added, capfd):
    added.shows("ActiveState=failed\nSubState=failed\nUnitFileState=enabled\n", MOUNT)
    assert mounts().status("/run/casual") == 250
    assert capfd.readouterr() == (said(
        "status", "NOT mounted (systemd says failed): systemctl status run-casual.mount says why", "made at each start of the machine"), "")


@WAITING
def test_status_of_a_disk_that_is_not_made_at_a_start_is_not_zero(added, capfd):
    added.shows("ActiveState=active\nSubState=mounted\nUnitFileState=disabled\n", MOUNT)
    assert mounts().status("/run/casual") == 250
    assert capfd.readouterr() == (said(
        "status", "mounted, 4G, mode 0700, owner root", "NOT made at each start of the machine (systemd says disabled): remove it and add it again"), "")


@WAITING
def test_status_of_a_mount_that_is_not_added_says_so(machine, capfd):
    assert mounts().status("/run/casual") == 249
    assert capfd.readouterr() == ("", said("status", "there is no such memory disk: server-boot --here mount list says what there is"))


@WAITING
def test_status_of_a_unit_not_as_we_wrote_it_says_so(added, capfd):
    unit_file(added).write_text("[Mount]\nWhere=/run/casual\n", encoding="utf-8")
    assert mounts().status("/run/casual") == 248
    assert capfd.readouterr() == ("", said("status", f"/{UNITS}/{MOUNT} is not as server-boot wrote it: remove it and add it again"))


# what the unit keeps of what it was made with

@WAITING
def test_the_first_line_of_the_unit_holds_what_it_was_made_with_as_json(added):
    first = unit_file(added).read_text(encoding="utf-8").splitlines()[0]
    assert json.loads(first[len("# server-boot mount "):]) == {"path": "/run/casual", "size": "4G", "mode": "0700", "owner": "root"}
