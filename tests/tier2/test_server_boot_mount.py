"""Tier 2: server-boot mount, a memory disk made before the programs start (model-manager's Request 49, item 1; PLAN.md, "server-boot mount,
server-boot add --sandbox, card's SANDBOX= and run --no-output", and open question 119).

`server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER` writes a systemd mount unit (tmpfs, `nosuid,nodev`, NEVER
`noexec`: llama-swap is unpacked into it and run) under /etc/systemd/system, wanted by local-fs.target, and has systemd mount it. The machine
is the invented one of test_server_boot.py (its /etc, /proc and /data under a folder; systemctl a stand-in); servertools/serverbootmount.py,
which takes its root from servertools.serverbootbase.ROOT, so each test imports it itself."""
import json
import os

import pytest
from conftest import STUBS
from test_server_boot import LAYER, UNITS, Machine

from servertools import serverboot, serverbootbase, servernetworkoff, typed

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
    monkeypatch.setattr(serverbootbase, "ROOT", found.root)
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

def test_add_writes_the_unit_mounts_it_and_says_so(machine, capfd):
    assert add() == 0
    assert capfd.readouterr() == (said(
        "add", f"wrote /{UNITS}/{MOUNT}: a memory disk of 4G, mode 0700, owner root, made at each start",
        "mounted now: what is written in it is gone when the machine stops, or when mount remove runs"), "")
    assert unit_file(machine).read_text(encoding="utf-8") == UNIT
    assert machine.calls() == ["daemon-reload", f"enable --now {MOUNT}"]


def test_the_options_are_never_noexec(machine):
    assert add() == 0
    options = [line for line in unit_file(machine).read_text(encoding="utf-8").splitlines() if line.startswith("Options=")]
    assert options == ["Options=size=4G,mode=0700,uid=0,gid=0,nosuid,nodev"]
    assert "noexec" not in unit_file(machine).read_text(encoding="utf-8")


def test_the_name_of_the_unit_follows_the_path(machine):
    assert add(path="/run/chat_2", size="512M", mode="0750") == 0
    assert (machine.root / UNITS / "run-chat_2.mount").read_text(encoding="utf-8").splitlines()[0] == (
        '# server-boot mount {"path": "/run/chat_2", "size": "512M", "mode": "0750", "owner": "root"}')
    assert machine.calls() == ["daemon-reload", "enable --now run-chat_2.mount"]


def test_dry_run_shows_the_unit_and_changes_nothing(machine, capfd):
    assert add(dry_run=True) == 0
    assert capfd.readouterr() == (said("add", f"would write /{UNITS}/{MOUNT}:") + UNIT + said("add", "--dry-run: nothing was changed"), "")
    assert not unit_file(machine).exists()
    assert machine.calls() == []


@pytest.mark.parametrize("size", ["8G", "8192M"])
def test_a_size_of_half_the_memory_is_allowed(machine, size):
    assert add(size=size) == 0


def test_a_size_over_half_the_memory_is_refused(machine, capfd):
    assert add(size="9G") == 247
    assert capfd.readouterr() == ("", said(
        "add", "a memory disk of 9G is more than half of this machine's memory (16G): give 8G or less; nothing was changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == []


def test_a_machine_whose_memory_cannot_be_read_is_refused(machine, capfd):
    (machine.root / "proc/meminfo").unlink()
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "/proc/meminfo cannot be read, so the size cannot be checked; nothing was changed"))
    assert not unit_file(machine).exists()


def test_a_unit_there_already_is_refused(added, capfd):
    assert add() == 247
    assert capfd.readouterr() == ("", said(
        "add", f"it is there already: {typed.line('server-boot', '--here', 'mount', 'remove', '--path', '/run/casual')} first; nothing was changed"))
    assert added.calls() == []
    assert unit_file(added).read_text(encoding="utf-8") == UNIT


def test_something_else_mounted_there_is_refused(machine, capfd):
    machine.write("proc/mounts", "/dev/vda1 / ext4 rw,relatime 0 0\ntmpfs /run/casual tmpfs rw,nosuid,nodev,size=1024k 0 0\n")
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "something else is mounted at /run/casual already; nothing was changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == []


@pytest.mark.parametrize("dry_run", [True, False])
def test_cleanrooms_own_folder_is_refused_there_or_not(machine, capfd, dry_run):
    """A3 of gardener's reading of 25 December 2026: with --owner miao the marks, the lock and the command log in memory would lie in a folder of miao's, and root writes there."""
    assert add(path="/run/miao", owner="nobody", dry_run=dry_run) == 247
    assert capfd.readouterr() == ("", said("add", "it is cleanroom's own folder, where its marks and its lock lie: give another name; nothing was changed", path="/run/miao"))
    assert not unit_file(machine, "run-miao.mount").exists() and machine.calls() == []


@pytest.mark.parametrize("kind", ["empty folder", "folder", "file", "link that points nowhere"])
def test_a_folder_of_the_machines_that_is_there_already_is_refused(machine, capfd, kind):
    """/run/sshd is empty, and must be root's: with a disk of another's in its place nobody could log in any more."""
    place = machine.root / "run/sshd"
    place.parent.mkdir()
    {"empty folder": place.mkdir, "folder": lambda: machine.write("run/sshd/a", ""), "file": lambda: machine.write("run/sshd", ""), "link that points nowhere": lambda: place.symlink_to("nowhere")}[kind]()
    assert add(path="/run/sshd") == 247
    assert capfd.readouterr() == ("", said("add", "it is there already, and is no memory disk of server-boot's: a program of the machine may need it as it is: give another name; "
                                                  "if it is only left over from a memory disk, take it away first: sudo rmdir /run/sshd; nothing was changed", path="/run/sshd"))
    assert not unit_file(machine, "run-sshd.mount").exists() and machine.calls() == []


def test_a_user_that_is_not_there_is_refused(machine, capfd):
    assert add(owner="nosuchuser-x") == 247
    assert capfd.readouterr() == ("", said("add", "there is no user nosuchuser-x on this machine; nothing was changed"))
    assert not unit_file(machine).exists()


def test_without_root_it_is_refused(machine, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert add() == 247
    assert capfd.readouterr() == ("", said("add", "it needs root: run it with sudo in front; nothing was changed"))
    assert not unit_file(machine).exists()


def test_under_a_layer_in_memory_it_is_refused(machine, capfd):
    machine.write("proc/mounts", LAYER)
    assert add() == 247
    assert capfd.readouterr() == ("", said(
        "add", "the system disk is read-only under a layer in memory, so this would be undone at the next start: "
        f"{typed.line('server-setup', 'read-only', 'off', '--here')} first, and restart; nothing was changed"))
    assert not unit_file(machine).exists()


def test_a_unit_systemd_will_not_take_is_taken_back(machine, capfd):
    machine.fails("enable", "Failed to enable unit: invalid")
    assert add() == 248
    assert capfd.readouterr() == ("", said("add", "systemctl: Failed to enable unit: invalid; the unit was taken back, so nothing is changed"))
    assert not unit_file(machine).exists()
    assert machine.calls() == ["daemon-reload", f"enable --now {MOUNT}", f"disable --now {MOUNT}", "daemon-reload"]


@pytest.mark.parametrize("filled, words", [(False, "so nothing is changed"), (True, "but the folder /run/casual was made and could not be taken away: Directory not empty")])
def test_the_folder_that_systemd_made_before_the_mount_failed_is_taken_away_too(machine, capfd, monkeypatch, filled, words):
    """Left there, the next add would be refused, as something is there already (gardener's reading of da5126d, 26 December 2026)."""
    machine.fails("enable", "Job failed")
    called, place = serverbootbase._called, machine.root / "run/casual"

    def and_made(*args):
        if args[0] == "enable":
            place.mkdir(parents=True)
            if filled:
                (place / "a file").touch()
        called(*args)
    monkeypatch.setattr(serverbootbase, "_called", and_made)
    assert add() == 248
    assert capfd.readouterr() == ("", said("add", f"systemctl: Job failed; the unit was taken back, {words}"))
    assert place.exists() == filled and not unit_file(machine).exists()


def test_a_unit_that_cannot_be_written_is_refused_plainly(machine, capfd):
    (machine.root / UNITS).chmod(0o500)
    try:
        assert add() == 248
    finally:
        (machine.root / UNITS).chmod(0o700)
    assert capfd.readouterr() == ("", said("add", f"/{UNITS}/{MOUNT} cannot be written: Permission denied; nothing was changed"))


# remove

def test_remove_unmounts_and_takes_the_unit_away(added, capfd):
    assert mounts().remove("/run/casual", False) == 0
    assert capfd.readouterr() == (said(
        "remove", f"took away /{UNITS}/{MOUNT}: it is unmounted, and what was in it is gone, and it is made no more at a start"), "")
    assert not unit_file(added).exists()
    assert added.calls() == [f"disable --now {MOUNT}", "daemon-reload", f"reset-failed {MOUNT}"]


def test_the_empty_folder_that_a_memory_disk_leaves_is_taken_away_so_that_it_can_be_added_again(added):
    """systemd makes the folder at the mount, and leaves it."""
    (added.root / "run/casual").mkdir(parents=True)
    assert mounts().remove("/run/casual", False) == 0
    assert not (added.root / "run/casual").exists() and add() == 0


def test_a_folder_that_is_not_empty_after_a_remove_stays(added):
    left = added.write("run/casual/words", "something\n")
    assert mounts().remove("/run/casual", False) == 0 and left.exists()


def test_remove_dry_run_changes_nothing(added, capfd):
    assert mounts().remove("/run/casual", True) == 0
    assert capfd.readouterr() == (said(
        "remove", f"would take away /{UNITS}/{MOUNT}: it would be unmounted, and what is in it would be gone",
        "--dry-run: nothing was changed"), "")
    assert unit_file(added).exists()
    assert added.calls() == []


def test_remove_of_a_mount_that_is_not_added_says_so(machine, capfd):
    assert mounts().remove("/run/casual", False) == 249
    assert capfd.readouterr() == ("", said("remove", f"there is no such memory disk: {typed.line('server-boot', '--here', 'mount', 'list')} says what there is"))


def test_remove_refuses_while_a_program_needs_the_mount(added, capfd):
    unit = added.root / UNITS / "server-boot-in-house-tools.page.service"
    unit.write_text("[Unit]\nRequiresMountsFor=/data/work /run/casual\n[Service]\nExecStart=/x\n", encoding="utf-8")
    (added.root / UNITS / "server-boot-film.other.service").write_text("[Unit]\nRequiresMountsFor=/data/work\n", encoding="utf-8")
    assert mounts().remove("/run/casual", False) == 247
    assert capfd.readouterr() == ("", said(
        "remove", f"in-house-tools/page needs it: {typed.line('server-boot', '--here', 'remove', '--who', 'in-house-tools', '--name', 'page')} first; nothing was changed"))
    assert unit_file(added).exists()
    assert added.calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_remove_that_systemd_cannot_do_takes_nothing_away(added, capfd):
    added.fails("disable", "Failed to stop run-casual.mount: Unit is busy")
    assert mounts().remove("/run/casual", False) == 248
    assert capfd.readouterr() == ("", said("remove", "systemctl: Failed to stop run-casual.mount: Unit is busy; nothing was taken away. Who uses it: sudo fuser -vm /run/casual"))
    assert unit_file(added).exists()


def test_remove_without_root_is_refused(added, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert mounts().remove("/run/casual", False) == 247
    assert capfd.readouterr() == ("", said("remove", "it needs root: run it with sudo in front; nothing was changed"))
    assert unit_file(added).exists()


# list and status

def test_list_with_nothing_added_says_so(machine, capfd):
    assert mounts().list_all() == 0
    assert capfd.readouterr() == ("server-boot: mount list: no memory disk is added\n", "")


def test_list_says_each_memory_disk_and_whether_it_is_mounted(added, capfd):
    assert add(path="/run/chat_2", size="512M", mode="0750") == 0
    added.shows("ActiveState=inactive\nSubState=dead\nUnitFileState=enabled\n", "run-chat_2.mount")
    capfd.readouterr()
    assert mounts().list_all() == 0
    assert capfd.readouterr() == (
        said("list", "mounted, 4G, mode 0700, owner root")
        + said("list", "NOT mounted (systemd says inactive), 512M, mode 0750, owner root", path="/run/chat_2"), "")


def test_list_ignores_a_mount_unit_that_is_not_ours(added, capfd):
    (added.root / UNITS / "run-other.mount").write_text("[Mount]\nWhere=/run/other\n", encoding="utf-8")
    assert mounts().list_all() == 0
    assert capfd.readouterr() == (said("list", "mounted, 4G, mode 0700, owner root"), "")


def test_status_of_a_mounted_disk_is_zero(added, capfd):
    assert mounts().status("/run/casual") == 0
    assert capfd.readouterr() == (said("status", "mounted, 4G, mode 0700, owner root", "made at each start of the machine"), "")


def test_status_of_a_disk_that_is_not_mounted_says_what_systemd_says(added, capfd):
    added.shows("ActiveState=failed\nSubState=failed\nUnitFileState=enabled\n", MOUNT)
    assert mounts().status("/run/casual") == 250
    assert capfd.readouterr() == (said(
        "status", "NOT mounted (systemd says failed): systemctl status run-casual.mount says why", "made at each start of the machine"), "")


def test_status_of_a_disk_that_is_not_made_at_a_start_is_not_zero(added, capfd):
    added.shows("ActiveState=active\nSubState=mounted\nUnitFileState=disabled\n", MOUNT)
    assert mounts().status("/run/casual") == 250
    assert capfd.readouterr() == (said(
        "status", "mounted, 4G, mode 0700, owner root", "NOT made at each start of the machine (systemd says disabled): remove it and add it again"), "")


def test_status_of_a_mount_that_is_not_added_says_so(machine, capfd):
    assert mounts().status("/run/casual") == 249
    assert capfd.readouterr() == ("", said("status", f"there is no such memory disk: {typed.line('server-boot', '--here', 'mount', 'list')} says what there is"))


def test_status_of_a_unit_not_as_we_wrote_it_says_so(added, capfd):
    unit_file(added).write_text("[Mount]\nWhere=/run/casual\n", encoding="utf-8")
    assert mounts().status("/run/casual") == 248
    assert capfd.readouterr() == ("", said("status", f"/{UNITS}/{MOUNT} is not as server-boot wrote it: remove it and add it again"))


# what the unit keeps of what it was made with

def test_the_first_line_of_the_unit_holds_what_it_was_made_with_as_json(added):
    first = unit_file(added).read_text(encoding="utf-8").splitlines()[0]
    assert json.loads(first[len("# server-boot mount "):]) == {"path": "/run/casual", "size": "4G", "mode": "0700", "owner": "root"}


# --group: the group of the memory disk (qiang's Request 22, the survey; PLAN.md, "The service account miao", fix (d)): the tmpfs gets `gid=` of that group in place of the
# owner's own group, so that, with the mode 2750 (the group may read, and what is made in it belongs to the group), a login in the group `miao-logs` reads what the
# service account's programs write there. The group must be on the machine. The unit's first line keeps `"group"` only when it is given. Written by Miao (task 166).

@pytest.fixture
def groups(monkeypatch):
    import grp
    import types
    monkeypatch.setattr(grp, "getgrnam", lambda name: types.SimpleNamespace(gr_name=name, gr_gid=4242) if name == "miao-logs" else (_ for _ in ()).throw(KeyError(name)))


def test_a_group_is_the_gid_of_the_memory_disk(machine, groups, capfd):
    assert add(mode="2750", group="miao-logs") == 0
    assert capfd.readouterr() == (said(
        "add", f"wrote /{UNITS}/{MOUNT}: a memory disk of 4G, mode 2750, owner root, group miao-logs, made at each start",
        "mounted now: what is written in it is gone when the machine stops, or when mount remove runs"), "")
    text = unit_file(machine).read_text(encoding="utf-8")
    assert "Options=size=4G,mode=2750,uid=0,gid=4242,nosuid,nodev" in text.splitlines()
    assert text.splitlines()[0] == '# server-boot mount {"path": "/run/casual", "size": "4G", "mode": "2750", "owner": "root", "group": "miao-logs"}'


def test_without_a_group_the_unit_is_as_before(machine):
    assert add(group=None) == 0
    assert unit_file(machine).read_text(encoding="utf-8") == UNIT


def test_a_group_that_is_not_there_is_refused(machine, groups, capfd):
    assert add(group="no-such-group") == 247
    assert capfd.readouterr() == ("", said("add", "there is no group no-such-group on this machine; nothing was changed"))
    assert not unit_file(machine).exists() and machine.calls() == []


def test_a_dry_run_with_a_group_shows_the_unit_and_changes_nothing(machine, groups, capfd):
    assert add(mode="2750", group="miao-logs", dry_run=True) == 0
    assert "gid=4242" in capfd.readouterr().out
    assert not unit_file(machine).exists() and machine.calls() == []


def test_the_status_and_list_still_read_a_unit_that_has_a_group(machine, groups, capfd):
    assert add(mode="2750", group="miao-logs") == 0
    capfd.readouterr()
    assert mounts().list_all() == 0
    assert "/run/casual" in capfd.readouterr().out


# A disk that cannot be asked about was left out of the list, with exit 0 (gardener's Request 108, 6)

def test_list_says_a_disk_that_systemd_does_not_answer_for(added, capfd):
    added.fails("show", "Failed to connect to system scope bus")
    assert mounts().list_all() == 248
    assert capfd.readouterr() == ("", said("list", "systemctl: Failed to connect to system scope bus"))


def test_list_says_one_whose_file_is_not_as_we_wrote_it_and_goes_on(added, capfd):
    added.write(f"{UNITS}/run-broken.mount", "# server-boot mount {not json\n[Mount]\n")
    assert mounts().list_all() == 248
    out, err = capfd.readouterr()
    assert err == said("list", "/etc/systemd/system/run-broken.mount is not as server-boot wrote it: remove it and add it again", path="/run/broken")
    assert out == said("list", "mounted, 4G, mode 0700, owner root")


# systemd turns the start at boot off before it finds that the disk is in use (seen with systemd 259 on 27 December 2026): "nothing was taken away" was not so

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_disk_in_use_that_cannot_be_removed_is_still_made_at_the_next_start(added, capfd):
    added.fails("disable", 'Job failed. See "journalctl -xe" for details.')
    assert mounts().remove("/run/casual", False) == 248
    assert added.calls()[-2:] == ["disable --now run-casual.mount", "enable run-casual.mount"]
    assert capfd.readouterr() == ("", said("remove", 'systemctl: Job failed. See "journalctl -xe" for details.; nothing was taken away. Who uses it: sudo fuser -vm /run/casual'))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_where_that_cannot_be_put_back_it_is_said(added, capfd):
    added.fails("disable", "Job failed.")
    added.fails("enable", "Read-only file system")
    assert mounts().remove("/run/casual", False) == 248
    assert capfd.readouterr() == ("", said("remove", "systemctl: Job failed.; it is still there, but it may not be made at the next start any more: sudo systemctl enable run-casual.mount. Who uses it: sudo fuser -vm /run/casual"))
