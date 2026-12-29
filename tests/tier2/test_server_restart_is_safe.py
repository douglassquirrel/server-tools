"""Tier 2: no verb says "restart now" over packages that dpkg has not set up whole, or a next kernel without the driver's module (gardener, 29 December 2026, 08:13Z, points 1, 2 and 4; PLAN.md, Settled 363). At a box whose network is closed nothing looked:
`check` goes over ssh alone, and `read-only on` ran update-grub over a kernel that was half set up. And an upgrade that failed says why, and the way on that ends it: "run this update again" went round in a circle."""
import subprocess

import pytest
from conftest import STUBS
from test_server_network_off import machine as net_machine  # noqa: F401
from test_server_network_off import off
from test_server_network_reopen import WORD, reopen
from test_server_read_only import OURS, machine, read_only  # noqa: F401
from test_server_update_cut_off import (  # noqa: F401
    BEFORE_OVER_SSH,
    UNWHOLE,
    answers,
    dialog,
    holds,
    over_ssh,
)
from test_server_update_here import (  # noqa: F401
    BEFORE,
    FOLDER,
    LOOKED,
    here,
    hold_part,
    update,
    whole,
)

from servertools import (
    serveraccept,
    serverplace,
    serverreport,
    serverunwhole,
    serverupdatehere,
    typed,
)

HALF = "iF  initramfs-tools\niU  linux-image-7.0.0-1024-generic\nii  libc6"
NAMES = "2 packages are not set up whole (initramfs-tools, linux-image-7.0.0-1024-generic): an upgrade or an install before this one failed or was cut off"
FROM_FOLDER = typed.line("server-setup", "update", "--here", "--packages", "FOLDER")
CONFIGURE = ("sudo dpkg --configure -a (if it says that a package is missing: sudo apt-get -f install, and answer n if it would remove the NVIDIA driver or a kernel, or, without a network, "
             f"{FROM_FOLDER}, which says what to type where FOLDER holds it, then the same again)")
NOT_YET = f"do NOT restart yet: {NAMES}: {CONFIGURE}, then sudo reboot"
MODULE_WANTED = f"and the card would not work after it: {FROM_FOLDER} brings its package of modules, linux-modules-nvidia-...-7.0.0-30-generic, where FOLDER holds it"
waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


# The question

def said(unwhole=(), module="595.71.05", driver="595.71.05", kernel="7.0.0-30-generic"):
    return "".join(f"{line}\n" for line in ("@@unwhole@@", *unwhole, f"@@nextmodule@@ {module}", f"@@driverversion@@ {driver}", f"@@nextkernel@@ {kernel}"))


@pytest.mark.parametrize("answer, unsafe", [
    (said(), None),
    (said(module="", driver=""), None),
    pytest.param(said(unwhole=["iF  initramfs-tools"]), f"1 package is not set up whole (initramfs-tools): an upgrade or an install before this one failed or was cut off: {CONFIGURE}", marks=waiting),
    pytest.param(said(module=""), f"the kernel booted next, 7.0.0-30-generic, has the NVIDIA module none, not 595.71.05 as the driver, {MODULE_WANTED}", marks=waiting),
    pytest.param(said(module="595.60.01"), f"the kernel booted next, 7.0.0-30-generic, has the NVIDIA module 595.60.01, not 595.71.05 as the driver, {MODULE_WANTED}", marks=waiting)],
    ids=["all is well", "no driver", "half set up", "no module", "another module"])
def test_whether_a_restart_is_safe(answer, unsafe):
    assert serverunwhole.unsafe(serverunwhole.read_restart(answer)) == unsafe


def test_the_question_is_asked_of_dpkg_itself(monkeypatch):
    monkeypatch.setenv("DPKG_TEST_WHOLE", HALF)
    ran = subprocess.run(["sh", "-s"], input=serverunwhole.RESTART_READ, capture_output=True, text=True, check=True, env={"PATH": f"{STUBS / 'whole'}:/usr/bin:/bin", "DPKG_TEST_WHOLE": HALF})
    assert serverunwhole.read_restart(ran.stdout)["unwhole"] == ["initramfs-tools", "linux-image-7.0.0-1024-generic"]


def test_an_answer_that_did_not_come_is_not_safe(monkeypatch):
    place = serverplace.Place("here")
    monkeypatch.setattr(place, "ask", lambda *_script: (127, "", "sh: not found\n"))
    assert serverunwhole.why_not_restart(place) == "whether the packages are set up whole could not be asked (sh: not found): look with sudo dpkg --audit, which says nothing where all is well"


# read-only

@waiting
@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_read_only_on_is_refused(machine, monkeypatch, capfd, more):  # noqa: F811
    monkeypatch.setenv("DPKG_TEST_WHOLE", HALF)
    assert read_only("on", *more) == 244
    assert capfd.readouterr() == ("", f"server-setup: here: read-only on: {NAMES}: {CONFIGURE}, then run read-only on again, and do not restart this machine before that; nothing was changed\n")
    assert (machine.calls(), (machine.root / OURS).exists()) == ([], False)


@waiting
def test_read_only_off_under_the_layer_must_restart_and_says_what_may_come(machine, monkeypatch, capfd):  # noqa: F811
    """Nothing can be mended before the restart: what dpkg would write is in memory."""
    machine.layered()
    monkeypatch.setenv("DPKG_TEST_WHOLE", HALF)
    assert read_only("off") == 0
    assert capfd.readouterr().out.endswith(f"read-only off: restart now: sudo reboot; but {NAMES}: if the newest kernel does not start, choose the one before it in GRUB's menu; then {CONFIGURE}\n")


# The network, and no-traces

@waiting
def test_network_off_and_reopen_do_not_say_restart(net_machine, monkeypatch, capfd):  # noqa: F811
    monkeypatch.setenv("DPKG_TEST_WHOLE", HALF)
    assert off() == 0
    assert capfd.readouterr().out.endswith(f"network off: {NOT_YET}\n")
    net_machine.typed = [WORD]
    assert reopen() == 0
    assert capfd.readouterr().out.endswith(f"network reopen: {NOT_YET}\n")


# update at the machine

@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_update_here_says_it_before_any_other_refusal(here, capfd, more):  # noqa: F811
    here.answers.call(1, BEFORE.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    here.answers.call(2, "server-setup: packages: 2 files are not as listed\n", code=188)
    assert update(*more) == 188
    out = capfd.readouterr().out.splitlines()
    assert out[0].startswith("server-setup: here: update: 2 packages are not set up whole (") and out[0].endswith("do not restart this machine before it has")


FULL = ("Setting up linux-image-7.0.0-1024-aws (7.0.0-1024.25) ...\nupdate-initramfs: Generating /boot/initrd.img-7.0.0-1024-aws\ncat: write error: No space left on device\n")
BROKE = ("dpkg: error processing package linux-image-7.0.0-1024-aws (--configure):\n installed linux-image-7.0.0-1024-aws package post-installation script subprocess returned error exit status 1\n"
         "Errors were encountered while processing:\n linux-image-7.0.0-1024-aws\nE: Sub-process /usr/bin/dpkg returned an error code (1)\n")
CAUSE = ("cat: write error: No space left on device; dpkg: error processing package linux-image-7.0.0-1024-aws (--configure): installed linux-image-7.0.0-1024-aws package post-installation script "
         "subprocess returned error exit status 1; E: Sub-process /usr/bin/dpkg returned an error code (1)")


def test_an_upgrade_that_fails_says_why_and_the_way_on_that_ends_it(here, capfd):  # noqa: F811
    here.answers.call(1, BEFORE)
    here.answers.call(2, LOOKED)
    here.answers.call(3, FULL, err=BROKE, code=100)
    here.answers.call(4, hold_part("7.0.0-1024-aws", held=(), file=None))
    here.answers.call(5)
    here.answers.call(6, hold_part("7.0.0-1024-aws"))
    here.answers.call(7, "@@unwhole@@\niF  linux-image-7.0.0-1024-aws\n")
    assert update() == 215
    assert capfd.readouterr().err == (f"server-setup: here: update: the upgrade failed (exit 100): {CAUSE}; the hold was put back, and 1 package is not set up whole (linux-image-7.0.0-1024-aws). "
                                      f"Do not restart this machine: {serverunwhole.way_on({'anew': []}, FOLDER)}, then run this update again\n")


def test_run_again_with_the_new_kernel_next_it_does_not_upgrade_once_more(here, capfd):  # noqa: F811
    """apt has nothing to change, and dpkg's work is left: the same upgrade would fail in the same way, for ever."""
    here.answers.call(1, BEFORE.partition("@@after@@")[0] + nothing_but_a_new_kernel())
    assert update() == 215
    assert "nothing to update, but 2 packages are not set up whole (" in capfd.readouterr().err and len(here.sh_calls()) == 1


def nothing_but_a_new_kernel():
    from test_server_update import read_answer
    return read_answer(sim=(), next_kernel="7.0.0-1024-aws").replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@")


def test_an_update_that_ends_well_reads_no_more_than_before(here):  # noqa: F811
    """(A control.)"""
    whole(here)
    assert update() == 0 and serverupdatehere.AGAIN


# update from the Mac

def test_over_ssh_a_failed_upgrade_says_the_same(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.happy()
    answers.call(1, BEFORE_OVER_SSH)
    answers.call(2, FULL, BROKE, 100)
    answers.call(3, "@@unwhole@@\niF  linux-image-7.0.0-1024-aws\n")
    assert over_ssh(site) == 215
    assert capfd.readouterr().err == (f"server-setup: gex: update: the upgrade failed on the server (exit 100): {CAUSE}; the hold was put back as said above, and 1 package is not set up whole (linux-image-7.0.0-1024-aws). "
                                      f"Do not restart this machine: {serverunwhole.way_on({'anew': []})}, then run this update again\n")


def test_over_ssh_it_is_said_before_the_card_is_in_the_way(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, BEFORE_OVER_SSH.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@").replace("@@card@@\n", "@@card@@\n4242\n"))
    assert over_ssh(site) == 212
    assert "do not restart gex before it has" in capfd.readouterr().out


# accept

@pytest.mark.parametrize("answer, line", [
    (said(), "ok: a restart now: packages whole; the kernel booted next, 7.0.0-30-generic, has the NVIDIA module 595.71.05, as the driver (expected packages set up whole, and the next kernel with the driver's module)"),
    (said(module="", driver=""), "ok: a restart now: packages whole; no NVIDIA driver is installed (expected packages set up whole, and the next kernel with the driver's module)"),
    pytest.param(said(unwhole=["iF  initramfs-tools"]), (f"NOT OK: a restart now: 1 package is not set up whole (initramfs-tools): an upgrade or an install before this one failed or was cut off: {CONFIGURE} "
                                                         "(expected packages set up whole, and the next kernel with the driver's module)"), marks=waiting)], ids=["driver", "no driver", "half"])
def test_accept_has_a_line_for_it(answer, line):
    assert [serverreport.line(check) for check in serverunwhole.restart_checks(serverunwhole.read_restart(answer))] == [line]


def test_accept_asks_it_too():
    assert serverunwhole.RESTART_READ.strip() in serveraccept.READ
    facts = serveraccept.read_accept(said(unwhole=["iF  initramfs-tools"]) + "@@modules@@\n@@end@@\n")
    assert facts["restart"]["unwhole"] == ["initramfs-tools"]
