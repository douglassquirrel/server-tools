"""Tier 2: a boot image that `network off` or `reopen` was making when it failed, or was cut off, counts wherever a restart is spoken of, and for `read-only on`; and the way on can be typed at a machine with no network, and under the read-only layer (gardener, 29 December
2026, 08:41Z, points 1 to 3; PLAN.md, Settled 366). `accept` said "ok: a restart now" beside our own mark "being made", `read-only on` took one file for a closed network, and the way on fetched from the network that had just been closed."""
import re
import subprocess

import pytest
from conftest import STUBS
from test_server_network_off import IMAGE, MODULES, off
from test_server_network_off import LINKS as LINKS_FILE
from test_server_network_off import machine as net_machine  # noqa: F401
from test_server_network_reopen import WORD, reopen
from test_server_read_only import OURS, machine, read_only  # noqa: F401
from test_server_restart_is_safe import HALF, said
from test_server_update import AFTER_UPGRADE
from test_server_update_cut_off import (  # noqa: F401
    BEFORE_OVER_SSH,
    answers,
    dialog,
    holds,
    over_ssh,
)
from test_server_update_here import here, nothing_new, update, whole  # noqa: F401

from servertools import serveraccept, serverunwhole, typed
from servertools.serverplace import Place

MARK = "etc/server-tools/boot-image"
OFF = typed.line("server-setup", "network", "off", "--here")
LAYER_OFF = typed.line("server-setup", "read-only", "off", "--here")
FROM_FOLDER = typed.line("server-setup", "update", "--here", "--packages", "FOLDER")
UNSURE = f"the boot image was being made when network off or network reopen failed or was cut off, so this machine may not start again: run {OFF} again, or network reopen"
UNDER = f"the system disk is read-only under a layer in memory, where a mend is gone at the next start: first {LAYER_OFF} and sudo reboot (if the newest kernel does not start, choose the one before it in GRUB's menu), then "


def not_before(verb):
    return f"; do NOT restart this machine before network {verb} has run to its end: its boot image may not be whole, and it may not start\n"


@pytest.fixture
def dracut(net_machine, monkeypatch):  # noqa: F811
    """The machine of the network's tests, with a boot image that dracut makes."""
    monkeypatch.setattr(serverunwhole, "ROOT", net_machine.root, raising=False)
    (net_machine.root / IMAGE).parent.mkdir()
    return net_machine


# The question

@pytest.mark.parametrize("mark, file, half", [("being made\n", True, True), ("being made\n", False, True), ("closed\n", False, True), ("", True, True), ("closed\n", True, False), (None, False, False)],
                         ids=["being made", "being made, its file taken away", "closed, and its file gone", "an empty mark", "closed", "never touched"])
def test_the_mark_is_read_on_the_machine_itself(tmp_path, mark, file, half):
    for path, there in ((MARK, mark is not None), (IMAGE, file)):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        if there:
            (tmp_path / path).write_text(mark or "", encoding="utf-8")
    ran = subprocess.run(["sh", "-s", "--", str(tmp_path)], input=f"root=$1\n{serverunwhole.RESTART_READ}", capture_output=True, text=True, check=True, env={"PATH": f"{STUBS / 'whole'}:/usr/bin:/bin"})
    assert serverunwhole.read_restart(ran.stdout)["half_image"] is half


@pytest.mark.parametrize("answer, line", [
    (said() + "@@halfimage@@ yes\n", UNSURE),
    (said(unwhole=["iF  dracut"], module="", driver="") + "@@halfimage@@ yes\n", (f"{UNSURE}; and 1 package is not set up whole (dracut): an upgrade or an install before this one failed or was cut off: sudo dpkg --configure -a (if it says that a package is missing: "
     f"sudo apt-get -f install, and answer n if it would remove the NVIDIA driver or a kernel, or, without a network, {FROM_FOLDER}, which says what to type where FOLDER holds it, then the same again)")),
    (said(module=""), ("the kernel booted next, 7.0.0-30-generic, has the NVIDIA module none, not 595.71.05 as the driver, and the card would not work after it: "
                       f"{FROM_FOLDER} brings its package of modules, linux-modules-nvidia-...-7.0.0-30-generic, where FOLDER holds it"))],
    ids=["the image", "the image and a package", "the module"])
def test_accept_says_not_ok_with_lines_that_need_no_network(answer, line):
    [check] = serverunwhole.restart_checks(serverunwhole.read_restart(answer))
    assert (check.verdict, check.found) == ("not ok", line)


def test_a_package_that_is_half_installed_has_a_way_on_without_a_network_too():
    why = serverunwhole.unsafe(serverunwhole.read_restart(said(unwhole=["iHR libc6"])))
    assert "first install libc6 anew (sudo apt-get install --reinstall, or, without a network, sudo dpkg -i its .deb), then sudo dpkg --configure -a (" in why


@pytest.mark.parametrize("answer", [said(unwhole=["iF  dracut"]), said(module=""), said() + "@@halfimage@@ yes\n"], ids=["a package", "the module", "the image"])
def test_under_the_layer_the_layer_goes_first(answer):
    """What dpkg writes there is in memory: accept said "ok" after it, and the restart undid it."""
    why = serverunwhole.unsafe(serverunwhole.read_restart(answer + "@@layer@@ overlay\n"))
    assert UNDER in why and why.index(UNDER) < max(why.find(words) for words in ("sudo dpkg --configure", FROM_FOLDER, OFF))


def test_accept_from_the_mac_names_the_release_on_the_server():
    [check] = serverunwhole.restart_checks({**serverunwhole.read_restart(said() + "@@halfimage@@ yes\n"), "here": False})
    assert f"run {typed.there('server-setup', 'network', 'off', '--here')} again" in check.found


def test_accept_asks_where_it_is_said(monkeypatch):
    seen = []
    monkeypatch.setattr(serveraccept, "read_accept", lambda _text: {"restart": {}})
    monkeypatch.setattr(serveraccept, "judge", lambda facts, _expected: seen.append(facts["restart"]["here"]) or [])

    class Asked:
        name = "gex"

        def __init__(self, is_here):
            self.here = is_here

        def ask(self, _script):
            return 0, "", ""

        def say(self, _line):
            pass
    for is_here in (True, False):
        serveraccept.accept(Asked(is_here), None, None, 0.0)
    assert seen == [True, False]


# network off and reopen

def test_an_image_that_fails_says_not_to_restart_and_accept_agrees(dracut, capfd):
    dracut.put("update-initramfs.code", "1")
    dracut.put("update-initramfs.err", "dracut: no space left\n")
    assert off() == 239
    assert capfd.readouterr().err == f"server-setup: here: network off: the boot image cannot be made anew: update-initramfs: dracut: no space left; the network was not cut{not_before('off')}"
    assert serverunwhole.why_not_restart(Place("here")) == UNSURE


def test_so_does_reopen(dracut, capfd):
    assert off() == 0
    dracut.typed = [WORD]
    dracut.put("update-initramfs.code", "1")
    capfd.readouterr()
    assert reopen() == 239
    assert capfd.readouterr().err.endswith(f": run network reopen again{not_before('reopen')}")
    dracut.put("update-initramfs.code", "0")
    dracut.typed = [WORD]
    assert reopen() == 0 and serverunwhole.why_not_restart(Place("here")) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_reopen_after_an_off_whose_image_failed_makes_one_that_holds_none_of_our_files(dracut):
    """Seen on the real machine: it made the images before it removed our files, dracut copied them in all the same, and `reopen` said "passed" over images that keep the links down."""
    dracut.put("update-initramfs.code", "1")
    assert off() == 239
    dracut.put("update-initramfs.code", "0")
    dracut.typed = [WORD]
    assert reopen() == 0
    assert "server-tools" not in (dracut.folder / "image").read_text(encoding="utf-8")


def test_the_image_of_off_holds_them(dracut):
    """(A control.)"""
    assert off() == 0
    assert "00-server-tools-off.network" in (dracut.folder / "image").read_text(encoding="utf-8")


def test_a_failure_before_the_image_says_nothing_of_a_restart(dracut, capfd):
    (dracut.root / MODULES).mkdir()
    assert off() == 239
    assert capfd.readouterr().err.endswith("; the network was not cut\n")


def test_the_line_of_last_resort_restarts_only_with_a_whole_image_and_the_mark_goes_last(dracut, capfd):
    assert off() == 0
    [undo] = [line for line in capfd.readouterr().out.splitlines() if "to undo it, at this keyboard: " in line]
    assert undo.endswith(f"done; sudo update-initramfs -u -k all && sudo rm /{MARK} && sudo reboot") and undo.count(MARK) == 1


def test_off_says_what_is_to_be_mended_before_it_asks(dracut, monkeypatch, capfd):
    """While there is a network still. A boot image that was cut off is its own work, and no reason."""
    monkeypatch.setenv("DPKG_TEST_WHOLE", HALF)
    dracut.write(MARK, "being made\n")
    dracut.typed = []
    assert off() == 238
    [note] = [line for line in capfd.readouterr().out.splitlines() if "note: " in line]
    assert note.startswith("server-setup: here: network off: note: mend this first, while there is a network: 2 packages are not set up whole (") and UNSURE not in note
    assert note.endswith("; then run network off again")


def test_off_has_no_such_note_where_all_is_whole(dracut, capfd):
    """(A control.)"""
    dracut.typed = []
    assert off() == 238
    assert "note: " not in capfd.readouterr().out


# read-only on

@pytest.fixture
def box(machine, monkeypatch):  # noqa: F811
    monkeypatch.setattr(serverunwhole, "ROOT", machine.root, raising=False)
    (machine.root / IMAGE).parent.mkdir(parents=True)
    machine.write(IMAGE, "ours\n")
    machine.write(MARK, "closed\n")
    return machine


def refused(box, capfd, words):
    assert read_only("on") == 244
    assert capfd.readouterr() == ("", f"server-setup: here: read-only on: the network is not closed ({words}): run {OFF} first, again if it was run before: what it writes after this would be gone at the next start (to go on all the same: --network-open); nothing was changed\n")
    assert (box.calls(), (box.root / OURS).exists()) == ([], False)


@pytest.mark.parametrize("mark, file", [("being made\n", True), ("closed\n", False)])
def test_the_links_file_alone_does_not_pass_for_a_closed_network(box, capfd, mark, file):
    box.write(MARK, mark)
    if not file:
        (box.root / IMAGE).unlink()
    refused(box, capfd, "the links at the next start: not kept down in the boot image")


def test_nor_a_link_that_is_up(box, capfd):
    box.write("sys/class/net/eth0/flags", "0x1003\n")
    refused(box, capfd, "the link eth0: up, no address")


def test_nor_one_that_cannot_be_read(box, monkeypatch, capfd):
    (box.folder / "ip.code").write_text("1", encoding="utf-8")
    refused(box, capfd, "it cannot be read")


def test_a_closed_network_is_enough(box):
    assert (box.root / LINKS_FILE).exists() and read_only("on") == 0


def test_with_the_network_open_as_told_a_half_made_image_is_refused_all_the_same(box, capfd):
    box.write(MARK, "being made\n")
    assert read_only("on", "--network-open") == 244
    assert capfd.readouterr().err == f"server-setup: here: read-only on: {UNSURE}, then run read-only on again, and do not restart this machine before that; nothing was changed\n"


def test_set_already_it_asks_too_before_it_speaks_of_a_restart(box, capfd):
    """An update that failed may have come between."""
    assert read_only("on") == 0
    box.write(MARK, "being made\n")
    capfd.readouterr()
    assert read_only("on") == 0
    assert capfd.readouterr().out == f"server-setup: here: read-only on: it is set already; do NOT restart yet: {UNSURE}, then sudo reboot\n"


# update at the machine

def test_update_here_does_not_say_restart_over_a_half_made_image(here, capfd):  # noqa: F811
    whole(here, after=half(AFTER_UPGRADE))
    assert update() == 216
    heard = capfd.readouterr()
    assert heard.err == f"server-setup: here: update: upgraded, but {UNSURE}: do not restart this machine before that; the hold was put back\n" and "restart this machine now" not in heard.out


def test_nor_with_nothing_to_update(here, capfd):  # noqa: F811
    here.answers.call(1, half(nothing_new()))
    assert update("--dry-run") == 216
    assert f"update: nothing to update, but {UNSURE}: do not restart this machine before that; the hold " in capfd.readouterr().err


def test_from_the_mac_the_server_is_not_restarted_over_it(site, answers, dialog, holds, capfd):  # noqa: F811
    """reopen may have failed at it, and the machine be on a network again."""
    answers.happy()
    answers.call(1, BEFORE_OVER_SSH)
    answers.call(3, half(AFTER_UPGRADE))
    assert over_ssh(site) == 216
    there = UNSURE.replace(OFF, typed.there("server-setup", "network", "off", "--here"))
    assert f"server-setup: gex: update: upgraded, but {there}: do not restart this machine before that; the hold " in capfd.readouterr().err


def half(answer):
    """An answer of update's read, on a machine whose boot image was being made."""
    assert "@@driverversion@@" in answer
    return re.sub(r"(?m)^(@@driverversion@@.*)$", r"\1\n@@halfimage@@ yes", answer)
