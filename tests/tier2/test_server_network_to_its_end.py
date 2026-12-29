"""Tier 2: no stop cuts `network off` or `network reopen` off once their word is given, and no file of ours is taken for proof of what is in the boot image (gardener's Request 117, point 5; its letter of 29 December 2026 on the window's record; PLAN.md,
Settled 361). A mark says "being made" before the image is touched and "closed" once it holds our file; where a power cut comes between, neither verb says that there is nothing to do. The invented machine is that of the network off tests; the power cut is
an end of the run that nothing answers."""
import os
import signal
from pathlib import Path

import pytest
from test_server_network_off import IMAGE, LINKS, MODULES, WINDOW, machine, off  # noqa: F401
from test_server_network_reopen import WORD, reopen
from test_server_network_run_again import CLOSED, OPENED, REOPENED

from servertools import servernetworkoff

MARK = "etc/server-tools/boot-image"
STOPPED = "a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended\n"


class PowerCut(BaseException):
    """The machine is off: nothing of the run comes after it."""


@pytest.fixture
def dracut(machine):  # noqa: F811
    """A machine that makes its boot image with dracut, and whose set-up window is open."""
    (machine.root / IMAGE).parent.mkdir()
    machine.write(WINDOW, OPENED)
    return machine


@pytest.fixture
def closed(dracut, capfd):
    assert off() == 0
    dracut.typed, dracut.asked = [WORD], []
    capfd.readouterr()
    return dracut


def during_the_image(monkeypatch, action):
    """Have this done while the boot image is made."""
    run = servernetworkoff._run

    def also(*argv):
        if argv[0] == "update-initramfs":
            action()
        return run(*argv)
    monkeypatch.setattr(servernetworkoff, "_run", also)


def cut_the_power():
    raise PowerCut


def links_go_down(machine):  # noqa: F811
    """The links went down with a restart, and the radios are blocked: all that a look at the machine alone can see is closed."""
    for name in ("eth0", "wlan0"):
        machine.write(f"sys/class/net/{name}/flags", "0x1002\n")
    for number in (0, 1):
        machine.write(f"sys/class/rfkill/rfkill{number}/soft", "1\n")
    for name in ("ip.addr", "ip.route", "ip.route6"):
        machine.put(name)


# What is in the boot image

def test_the_mark_says_what_is_in_the_image(dracut, monkeypatch):
    seen = []
    during_the_image(monkeypatch, lambda: seen.append(dracut.read(MARK)))
    assert off() == 0
    assert (seen, dracut.read(MARK)) == (["being made\n"], "closed\n")
    dracut.typed = [WORD]
    assert reopen() == 0
    assert seen == ["being made\n"] * 2 and not (dracut.root / MARK).exists()


def test_off_cut_off_while_the_image_is_made_is_not_taken_for_closed(dracut, monkeypatch, capfd):
    with monkeypatch.context() as patched:
        during_the_image(patched, cut_the_power)
        with pytest.raises(PowerCut):
            off()
    links_go_down(dracut)
    dracut.typed = ["off"]
    assert off() == 0
    assert "NOT OK" not in capfd.readouterr().out and dracut.calls("update-initramfs") == ["-u -k all"]
    assert dracut.read(MARK) == "closed\n" and dracut.read(WINDOW) == OPENED + CLOSED


def test_reopen_cut_off_while_the_image_is_made_is_done_to_the_end_the_next_time(closed, monkeypatch, capfd):
    with monkeypatch.context() as patched:
        during_the_image(patched, cut_the_power)
        with pytest.raises(PowerCut):
            reopen()
    for number in (0, 1):
        closed.write(f"sys/class/rfkill/rfkill{number}/soft", "0\n")
    capfd.readouterr()
    assert reopen("--dry-run") == 0
    out = capfd.readouterr().out
    assert "found: the boot image was being made when a run was cut off\n" in out and "would make the boot image anew\n" in out
    closed.typed = [WORD]
    assert reopen() == 0
    assert closed.asked[-1].startswith("This opens every network of this machine again, undoing what network off did: it makes the boot image anew. ")
    assert "made the boot image anew\n" in capfd.readouterr().out
    assert not (closed.root / MARK).exists() and closed.read(WINDOW) == OPENED + REOPENED


def test_an_image_that_an_older_release_made_is_not_proven(closed, capfd):
    """Its file is there, and no mark: `off` makes the image once more, instead of "nothing to do"."""
    (closed.root / MARK).unlink()
    assert off("--dry-run") == 0
    assert "and make the boot image anew" in capfd.readouterr().out


def test_without_dracut_no_mark_is_left(machine):  # noqa: F811
    """(A control.)"""
    assert off() == 0 and not (machine.root / MARK).exists()


def test_the_lines_of_last_resort_take_the_mark_away_too(dracut, capfd):
    off()
    [undo] = [line for line in capfd.readouterr().out.splitlines() if "to undo it" in line]
    assert f"sudo rm /{MARK} /{MODULES} /{LINKS} /{IMAGE}; " in undo


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_boot_image_that_fails_names_the_full_disk(dracut, capfd):
    """As update-initramfs said it on a real machine with /boot full: its last line names no cause."""
    dracut.put("update-initramfs.code", "1")
    dracut.put("update-initramfs.err", "cp: error writing '/boot/initrd.img-7.tmp': No space left on device\ndracut[F]: Creation of /boot/initrd.img-7.tmp failed\nupdate-initramfs: failed for /boot/initrd.img-7 with 1.\n")
    assert off() == 239
    assert "cannot be made anew: update-initramfs: cp: error writing '/boot/initrd.img-7.tmp': No space left on device; update-initramfs: failed for /boot/initrd.img-7 with 1.; the network was not cut" in capfd.readouterr().err


# A stop

def at_each_step(monkeypatch, number):
    """Ctrl-C or the like after each program that is run and each file that is written, all in one run; how many came."""
    came = []

    def and_then(real):
        def then(*words):
            answer = real(*words)
            came.append(words)
            signal.raise_signal(number)
            return answer
        return then
    for name in ("_run", "_write"):
        monkeypatch.setattr(servernetworkoff, name, and_then(getattr(servernetworkoff, name)))
    return came


def code_of(verb):
    """The verb's exit code; a stop that cuts it off fails the test, and not pytest itself."""
    try:
        return verb()
    except KeyboardInterrupt:
        pytest.fail("it was cut off")


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP], ids=["Ctrl-C", "TERM", "the window closed"])
def test_a_stop_cuts_neither_off_and_is_answered(dracut, monkeypatch, capfd, number):
    old = signal.signal(number, signal.default_int_handler)          # as Python has it for Ctrl-C: the other two would end the tests themselves
    try:
        with monkeypatch.context() as patched:
            came = at_each_step(patched, number)
            assert code_of(off) == 0
            assert len(came) >= 8 and dracut.read(WINDOW) == OPENED + CLOSED and dracut.read(MARK) == "closed\n"
            assert capfd.readouterr().err == f"server-setup: here: network off: {STOPPED}"
            dracut.typed = [WORD]
            assert code_of(reopen) == 0
            assert dracut.read(WINDOW) == OPENED + REOPENED and not (dracut.root / IMAGE).exists() and not (dracut.root / MARK).exists()
            assert capfd.readouterr().err == f"server-setup: here: network reopen: {STOPPED}"
    finally:
        signal.signal(number, old)


def test_the_terminals_ctrl_c_does_not_reach_what_they_start(dracut, monkeypatch):
    seen = []
    real = servernetworkoff.subprocess.run

    def also(argv, **more):
        seen.append((argv[0], more.get("start_new_session")))
        return real(argv, **more)
    monkeypatch.setattr(servernetworkoff.subprocess, "run", also)
    assert off() == 0
    assert ("update-initramfs", True) in seen and all(apart for _, apart in seen[1:])          # the first is the look before the question


@pytest.mark.parametrize("verb", [off, reopen])
def test_ctrl_c_at_the_question_is_a_no(closed, monkeypatch, capfd, verb):
    if verb is off:
        (closed.root / LINKS).unlink()

    def stop(_words):
        raise KeyboardInterrupt
    monkeypatch.setattr(servernetworkoff, "ask", stop)
    assert code_of(verb) == 238
    assert "not confirmed: nothing was changed" in capfd.readouterr().err


# The window's record

def test_a_record_that_cannot_be_written_stays_as_it_was(machine, monkeypatch, capfd):  # noqa: F811
    """On a full disk a file that is opened to be written is empty from then on: the opening and its limit were gone, and the next run found "nothing to do"."""
    machine.write(WINDOW, OPENED)
    real = Path.write_text

    def full(path, text, **more):
        if path.parent == machine.root / "etc/server-tools":
            real(path, "", **more)
            raise OSError(28, os.strerror(28))
        return real(path, text, **more)
    with monkeypatch.context() as patched:
        patched.setattr(Path, "write_text", full)
        assert off() == 239
    assert machine.read(WINDOW) == OPENED and "cannot be written: No space left on device" in capfd.readouterr().err
    assert os.listdir(machine.root / "etc/server-tools") == ["network-window"]
    assert off() == 0 and machine.read(WINDOW) == OPENED + CLOSED


def test_reopen_run_again_does_not_say_reopened_while_the_manager_keeps_it_off(closed, capfd):
    closed.put("systemctl.code", "0")
    closed.put("nmcli.code", "1")
    closed.put("nmcli.err", "Error: failed to set networking: not authorized\n")
    assert reopen() == 239
    capfd.readouterr()
    assert reopen() == 239 and closed.read(WINDOW) == OPENED + CLOSED
    assert capfd.readouterr().err == "server-setup: here: network reopen: nothing network off did is left in its files, but the network is not open yet: nmcli: Error: failed to set networking: not authorized: run network reopen again\n"
    closed.put("nmcli.code", "0")
    assert reopen() == 0 and closed.read(WINDOW) == OPENED + REOPENED


def test_nor_while_something_else_keeps_a_part_closed(closed, capfd):
    """A links file whose first line somebody changed is left, rightly."""
    closed.write(LINKS, "# mine now\n[Match]\nName=*\n")
    assert reopen() == 239
    capfd.readouterr()
    assert reopen() == 239 and closed.read(WINDOW) == OPENED + CLOSED
    assert "the links at the next start: kept down (expected free to come up)" in capfd.readouterr().err


