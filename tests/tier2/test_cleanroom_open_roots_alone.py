"""Tier 2: cleanroom opens no drive whose top folder another account could change, nor one whose layer holds a server-tools that is not root's alone (findings 10 and 5 b of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a and 280).
Whoever owns the top can put another folder in the place of cleanroom's, in which systemd opens the programs' logs as root; and what the layer holds stands in the place of the machine's own while the drive is open: the operator types
`sudo ./cleanroom close` out of it."""
import os

import pytest
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import ROOTS, box, cleanroom  # noqa: F401
from test_cleanroom_close import close, private  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    HELD,
    PLACE,
    calls,
    kept_on_the_drive,
    not_opened,
    opened,
    ready,
)

from servertools import rootsown
from servertools.serverreport import Check

LAYER = f"{HELD}/work-upper"
OURS = f"{HELD.lstrip('/')}/work-upper/server-tools"
HAND = "/run/by-hand/c07"


def by_hand(look_at, mend, code="c07"):
    """The lines that a person types: the drive lies where no program but root's reaches it, the look shows owners and rights and no name, and the machine is restarted, as no mark tells of this opening."""
    hand = f"/run/by-hand/{code}"
    return (f"by hand, with no name of a file typed, as the command log keeps it. (1) Unlock it where only root reaches it, and see whose the things on it are: sudo cryptsetup open /dev/disk/by-label/{code} {code} && "
            f"sudo install -d -m 700 /run/by-hand && sudo mkdir -p {hand} && sudo mount -o nosuid,nodev,noexec /dev/mapper/{code} {hand} && "
            f"sudo find {look_at} -xdev \\( ! -user root -o ! -type l -perm /022 \\) -printf '%u %g %m\\n' | sort | uniq -c (2) If that is as you know it: {mend} "
            f"(3) sudo umount {hand}; sudo cryptsetup close {code} (4) sudo reboot")


def top_words(mode, code="c07"):
    hand = f"/run/by-hand/{code}"
    return ("its top folder can be changed by another account than root (", (f" {mode}), who could put another folder in the place of cleanroom's, where root writes. Give it to root, "
            f"{by_hand(hand, f'sudo chown root {hand} && sudo chmod go-w {hand}', code)}"))


def refused(ready, capfd, *words):  # noqa: F811
    """Refused before anything was written on the drive, or stopped on the machine."""
    assert cleanroom("open", "c07") == 3
    err = capfd.readouterr().err
    assert all(some in err for some in words) and err.endswith("; c07 is locked, and all is as it was\n")
    did = calls(ready)
    assert did[-1] == "cryptsetup close c07" and not [one for one in did if one.startswith("systemctl")]
    return did


@pytest.mark.parametrize(("rights", "mode"), [(0o775, "drwxrwxr-x"), (0o757, "drwxr-xrwx"), (0o1777, "drwxrwxrwt")])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_whose_top_others_may_write_in_is_not_opened(ready, capfd, rights, mode):  # noqa: F811
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (ready.root / PLACE.lstrip("/")).chmod(rights)
    did = refused(ready, capfd, *top_words(mode))
    assert f"mount -o remount,rw {PLACE}" not in did and not (ready.root / HELD.lstrip("/")).exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_whose_top_is_another_accounts_is_not_opened(ready, capfd, monkeypatch):  # noqa: F811
    from servertools import cleanroomtop
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (ready.root / PLACE.lstrip("/")).chmod(0o755)
    monkeypatch.setattr(cleanroomtop, "machines_own", lambda: Check("the machine's own folders", "root's alone", "root's alone", "ok"), raising=False)          # it asks the same of them
    monkeypatch.setattr(rootsown, "ours", lambda: os.getuid() + 1)
    refused(ready, capfd, *top_words("drwxr-xr-x"))


def test_a_drive_whose_top_lets_an_account_through_and_no_more_is_opened(ready, capfd):  # noqa: F811
    """As the README has it for add-ons: chgrp miao, chmod 710."""
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (ready.root / PLACE.lstrip("/")).chmod(0o710)
    opened(capfd)


# server-tools in the drive's layer

def layer_words(first):
    return (f"what it holds of server-tools, which would stand in the place of the machine's own while it is open, is not root's alone ({first}", ("what root runs from there could be another account's. "
            f"Take it out of the layer, {by_hand(f'{HAND}/cleanroom/work-upper/server-tools', f'sudo mv {HAND}/cleanroom/work-upper/server-tools {HAND}/cleanroom/server-tools.not-roots-$(date -u +%Y%m%dT%H%M%SZ)')}"))          # a name of its own each time: else the third goes into the folder of the first


@pytest.mark.parametrize("which", ["", "/releases/aaa/cleanroom", "/releases"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_whose_layer_holds_a_server_tools_that_others_may_change_is_not_opened(ready, capfd, which):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/server-tools/releases/aaa/cleanroom", "#!/bin/sh\n")
    path = ready.root / f"{OURS}{which}"
    path.chmod(path.stat().st_mode | 0o020)
    refused(ready, capfd, *layer_words(f"{LAYER}/server-tools{which}: "))


@pytest.mark.parametrize("what", ["a link", "a file"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_tools_in_the_layer_that_is_no_folder_is_refused(ready, capfd, what):  # noqa: F811
    """The commands of this machine would be another's, or there would be none to close the drive with."""
    kept_on_the_drive(ready, "work-upper/film.txt", "words\n")
    if what == "a link":
        (ready.root / OURS).symlink_to("/home/miao/server-tools")
    else:
        ready.write(OURS, "")
    refused(ready, capfd, *layer_words(f"{LAYER}/server-tools: no folder"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_tools_in_the_layer_that_cannot_be_looked_at_is_refused(ready, capfd, monkeypatch):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/server-tools/releases/aaa/cleanroom", "#!/bin/sh\n")
    folder = ready.root / f"{OURS}/releases"
    folder.chmod(0)
    try:
        refused(ready, capfd, *layer_words(f"{LAYER}/server-tools: whose it is cannot be read (Permission denied)"))
    finally:
        folder.chmod(0o755)


def test_a_server_tools_of_roots_in_the_layer_is_no_hindrance_nor_are_links_in_it(ready, capfd):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/server-tools/releases/aaa/cleanroom", "#!/bin/sh\n")
    (ready.root / OURS / "current").symlink_to("releases/aaa")
    opened(capfd)


# The machine's own folders, out of which root's commands come (gardener's answer to our doubt (b), 25 December 2026, 22:41Z; PLAN.md, Settled 281)

MACHINES = "data/work/server-tools"


@pytest.fixture
def installed(ready):  # noqa: F811
    """A release of server-tools on the machine's own disk, in use, and an older one."""
    for release in ("aaa", "bbb"):
        ready.write(f"{MACHINES}/releases/{release}/cleanroom", "#!/bin/sh\n")
    (ready.root / MACHINES / "current").symlink_to("releases/bbb")
    return ready


def looked(capfd, *args):
    capfd.readouterr()
    left = cleanroom(*args, "--dry-run")
    return left, [line.removeprefix("cleanroom: ") for line in capfd.readouterr().out.splitlines()]


def test_folders_that_are_roots_alone_are_right(installed, capfd):
    left, lines = looked(capfd, "open", "c07")
    assert left == 0 and ROOTS in lines


def test_a_machine_with_no_release_of_server_tools_is_right(ready, capfd):  # noqa: F811
    left, lines = looked(capfd, "open", "c07")
    assert left == 0 and ROOTS in lines


@pytest.mark.parametrize("which", ["data/work", MACHINES, f"{MACHINES}/releases"])
def test_a_folder_of_the_machines_that_others_may_write_in_is_seen_before_the_passphrase(installed, capfd, which):
    (installed.root / which).chmod(0o775)
    left, lines = looked(capfd, "open", "c07")
    [line] = [line for line in lines if line.startswith("NOT OK")]
    assert left == 3 and line.startswith(f"NOT OK: the machine's own folders: /{which} can be changed by another account than root (") and " drwxrwxr-x), who could put another release in the place of the one installed." in line
    assert f"sudo chown root:root /{which}; sudo chmod go-w /{which}" in line
    assert cleanroom("open", "c07") == 3 and calls(installed) == []


def test_a_folder_of_cleanrooms_marks_that_others_may_write_in_is_seen_before_the_passphrase(installed, capfd):
    """A memory disk of an account's in its place, say: root writes its marks there, and would follow a link (A3 of gardener's reading of 25 December 2026)."""
    marks = installed.root / "run/miao"
    marks.mkdir(parents=True, exist_ok=True)
    marks.chmod(0o775)
    left, lines = looked(capfd, "open", "c07")
    [line] = [line for line in lines if line.startswith("NOT OK")]
    assert left == 3 and line.startswith("NOT OK: the machine's own folders: /run/miao can be changed by another account than root (")
    assert line.endswith(" drwxrwxr-x), who could forge cleanroom's marks there, or lead root elsewhere. If it is a memory disk (sudo ./server-boot --here mount list), take that away: sudo ./server-boot --here mount remove --path /run/miao; "
                         "if not: sudo chown root:root /run/miao; sudo chmod go-w /run/miao (expected root's alone)")
    assert cleanroom("open", "c07") == 3 and calls(installed) == []


def test_a_file_of_the_release_in_use_that_others_may_write_in_is_seen(installed, capfd):
    (installed.root / MACHINES / "releases/bbb/cleanroom").chmod(0o666)
    left, lines = looked(capfd, "open", "c07")
    [line] = [line for line in lines if line.startswith("NOT OK")]
    assert left == 3 and line.startswith(f"NOT OK: the machine's own folders: /{MACHINES}/releases/bbb is the release in use, and it is not root's alone (/{MACHINES}/releases/bbb/cleanroom: ") and "install another release first" in line


def test_a_folder_of_the_machines_that_is_another_accounts_is_seen(installed, capfd, monkeypatch):
    monkeypatch.setattr(rootsown, "ours", lambda: os.getuid() + 1)
    left, lines = looked(capfd, "open", "c07")
    assert left == 3 and any(line.startswith("NOT OK: the machine's own folders: /data/work can be changed by another account than root (") for line in lines)


def test_a_backup_looks_at_the_machines_own_folders_too(pair, capfd):  # noqa: F811
    left, lines = looked(capfd, "backup", "c07", "c08")
    assert left == 0 and ROOTS in lines
    (pair.root / "data/work").chmod(0o775)
    left, lines = looked(capfd, "backup", "c07", "c08")
    assert left == 3 and ROOTS not in lines


def test_no_drive_is_kept_open_for_it(private, capfd):  # noqa: F811
    (private.root / "data/work").chmod(0o777)
    assert close(capfd)[0][-1].startswith("c07 is closed and locked: you can unplug it.")


# A backup's two drives (gardener's I4): root writes the command log and the record on the one, through a link if one lies there

AT = {"c07": "/mnt/cleanroom-backup/main", "c08": "/mnt/cleanroom-backup/copy"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("code", ["c07", "c08"])
def test_a_backup_with_a_drive_whose_top_others_may_write_in_is_refused(pair, capfd, code):  # noqa: F811
    top = pair.root / AT[code].lstrip("/")
    top.chmod(0o775)
    assert cleanroom("backup", "c07", "c08") == 3
    err = capfd.readouterr().err
    assert err.startswith(f"cleanroom: {code}: its top folder can be changed by another account than root (") and top_words("drwxrwxr-x", code)[1] in err
    assert err.endswith("; c08 and c07 are locked, and all is as it was\n") and not [one for one in calls(pair) if one.startswith(("rsync", "systemctl"))]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("what", ["a link", "a file in it", "the folder"])
def test_a_backup_onto_a_drive_whose_log_folder_is_not_roots_alone_is_refused(pair, capfd, what):  # noqa: F811
    log = pair.root / AT["c08"].lstrip("/") / ".cleanroom-backup-log"
    if what == "a link":
        log.symlink_to(pair.folder)
    else:
        (log / "audit").mkdir(parents=True)
        (log if what == "the folder" else log / "audit").chmod(0o777)
    assert cleanroom("backup", "c07", "c08") == 3
    err = capfd.readouterr().err
    assert err.startswith("cleanroom: c08: the folder of its record, .cleanroom-backup-log, in which root writes, is not root's alone (")
    assert "Take it out of the way, " + by_hand("/run/by-hand/c08/.cleanroom-backup-log", "sudo mv /run/by-hand/c08/.cleanroom-backup-log /run/by-hand/c08/backup-log.not-roots-$(date -u +%Y%m%dT%H%M%SZ)", "c08") in err
    assert not [one for one in calls(pair) if one.startswith(("rsync", "systemctl"))]
