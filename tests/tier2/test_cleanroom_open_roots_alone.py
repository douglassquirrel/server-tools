"""Tier 2: cleanroom opens no drive whose top folder another account could change, nor one whose layer holds a server-tools that is not root's alone (findings 10 and 5 b of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a and 280).
Whoever owns the top can put another folder in the place of cleanroom's, in which systemd opens the programs' logs as root; and what the layer holds stands in the place of the machine's own while the drive is open: the operator types
`sudo ./cleanroom close` out of it."""
import os

import pytest
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    HELD,
    PLACE,
    calls,
    kept_on_the_drive,
    not_opened,
    opened,
    ready,
)

LAYER = f"{HELD}/work-upper"
OURS = f"{HELD.lstrip('/')}/work-upper/server-tools"
BY_HAND = f"unlock it by hand: sudo cryptsetup open /dev/sda c07; sudo mount /dev/mapper/c07 {PLACE}; "
LOCK_IT = f"; sudo umount {PLACE}; sudo cryptsetup close c07"


def top_words(mode):
    return ("its top folder can be changed by another account than root (", (f" {mode}), who could put another folder in the place of cleanroom's, where root writes. Look at what lies on it, and give it to root: {BY_HAND}"
            f"sudo chown root:root {PLACE}; sudo chmod go-w {PLACE}{LOCK_IT}"))


def refused(ready, capfd, *words):  # noqa: F811
    """Refused before anything was written on the drive, or stopped on the machine."""
    assert cleanroom("open", "c07") == 3
    err = capfd.readouterr().err
    assert all(some in err for some in words) and err.endswith("; c07 is locked, and all is as it was\n")
    did = calls(ready)
    assert did[-1] == "cryptsetup close c07" and not [one for one in did if one.startswith("systemctl")]
    return did


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("rights", "mode"), [(0o775, "drwxrwxr-x"), (0o757, "drwxr-xrwx"), (0o1777, "drwxrwxrwt")])
def test_a_drive_whose_top_others_may_write_in_is_not_opened(ready, capfd, rights, mode):  # noqa: F811
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (ready.root / PLACE.lstrip("/")).chmod(rights)
    did = refused(ready, capfd, *top_words(mode))
    assert f"mount -o remount,rw {PLACE}" not in did and not (ready.root / HELD.lstrip("/")).exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_whose_top_is_another_accounts_is_not_opened(ready, capfd, monkeypatch):  # noqa: F811
    from servertools import cleanroomtop
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(cleanroomtop, "ours", lambda: os.getuid() + 1, raising=False)
    refused(ready, capfd, *top_words("drwxr-xr-x"))


def test_a_drive_whose_top_lets_an_account_through_and_no_more_is_opened(ready, capfd):  # noqa: F811
    """As the README has it for add-ons: chgrp miao, chmod 710."""
    (ready.root / PLACE.lstrip("/")).mkdir(parents=True, exist_ok=True)
    (ready.root / PLACE.lstrip("/")).chmod(0o710)
    opened(capfd)


# server-tools in the drive's layer

def layer_words(first):
    return (f"what it holds of server-tools, which would stand in the place of the machine's own while it is open, is not root's alone ({first}", ("what root runs from there could be another account's. "
            f"Take it out of the layer: {BY_HAND}sudo mv {LAYER}/server-tools {HELD}/server-tools.not-roots{LOCK_IT}"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("which", ["", "/releases/aaa/cleanroom", "/releases"])
def test_a_drive_whose_layer_holds_a_server_tools_that_others_may_change_is_not_opened(ready, capfd, which):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/server-tools/releases/aaa/cleanroom", "#!/bin/sh\n")
    path = ready.root / f"{OURS}{which}"
    path.chmod(path.stat().st_mode | 0o020)
    refused(ready, capfd, *layer_words(f"{LAYER}/server-tools{which}: "))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("what", ["a link", "a file"])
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
        refused(ready, capfd, *layer_words("whose it is cannot be read"))
    finally:
        folder.chmod(0o755)


def test_a_server_tools_of_roots_in_the_layer_is_no_hindrance_nor_are_links_in_it(ready, capfd):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/server-tools/releases/aaa/cleanroom", "#!/bin/sh\n")
    (ready.root / OURS / "current").symlink_to("releases/aaa")
    opened(capfd)
