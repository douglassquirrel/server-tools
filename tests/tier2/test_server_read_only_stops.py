"""Tier 2: no stop cuts `read-only on` or `off` off between our file and GRUB's settings, and `off` that was cut off all the same, by a power cut, is done to its end the next time (gardener, 29 December 2026, 08:13Z, point 3; PLAN.md, Settled 362).
The file was gone then and the settings had rd.overlay: each `off` ended at "cannot be taken away: No such file or directory" from then on, and `on` said "nothing to do". The invented machine is that of the read-only tests."""
import signal

import pytest
from test_server_read_only import CONFIG, OURS, REAL, machine, read_only, said  # noqa: F401

from servertools import serverreadonly

STOPPED = "a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended"
waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


class PowerCut(BaseException):
    """The machine is off: nothing of the run comes after it."""


def before_grub(monkeypatch, action, after=False):
    """Have this done just before GRUB's settings are made, or just after."""
    run = serverreadonly.run

    def also(*argv, **more):
        grub = "update-grub" in argv
        if grub and not after:
            action()
        answer = run(*argv, **more)
        if grub and after:
            action()
        return answer
    monkeypatch.setattr(serverreadonly, "run", also)


def cut_the_power():
    raise PowerCut


@waiting
@pytest.mark.parametrize("layered", [True, False], ids=["under the layer", "before the restart"])
def test_off_that_was_cut_off_is_done_to_its_end_the_next_time(machine, monkeypatch, capfd, layered):  # noqa: F811
    if layered:
        machine.layered()
    else:
        assert read_only("on") == 0
    with monkeypatch.context() as patched:
        before_grub(patched, cut_the_power)
        with pytest.raises(PowerCut):
            read_only("off")
    ours = f"{REAL}/{OURS}" if layered else OURS
    assert not (machine.root / ours).exists() and "rd.overlay" in machine.read(CONFIG)
    capfd.readouterr()
    assert read_only("off") == 0
    out, err = capfd.readouterr()
    assert err == "" and f"took away /{OURS}, and made GRUB's settings anew" in out and "rd.overlay" not in machine.read(CONFIG)


@waiting
def test_and_where_grub_fails_that_time_the_file_is_there_again(machine, capfd):  # noqa: F811
    machine.layered()
    (machine.root / REAL / "etc/default/grub.d").chmod(0o755)
    (machine.root / REAL / OURS).unlink()
    machine.fails("chroot", "update-grub: no space left")
    assert read_only("off") == 245
    assert "our file was put back, so the system disk stays read-only" in capfd.readouterr().err
    assert machine.read(f"{REAL}/{OURS}").startswith("# server-tools' server-setup read-only on: ")


def code_of(*words):
    """The verb's exit code; a stop that cuts it off fails the test, and not pytest itself."""
    try:
        return read_only(*words)
    except KeyboardInterrupt:
        pytest.fail("it was cut off")


@waiting
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP], ids=["Ctrl-C", "TERM", "the window closed"])
@pytest.mark.parametrize("after", [False, True])
def test_a_stop_cuts_neither_off_and_is_answered(machine, monkeypatch, capfd, number, after):  # noqa: F811
    old = signal.signal(number, signal.default_int_handler)          # as Python has it for Ctrl-C: the other two would end the tests themselves
    try:
        before_grub(monkeypatch, lambda: signal.raise_signal(number), after)
        assert code_of("on") == 0 and "rd.overlay" in machine.read(CONFIG)
        assert capfd.readouterr().err == said(STOPPED, verb="on")
        assert code_of("off") == 0 and "rd.overlay" not in machine.read(CONFIG) and not (machine.root / OURS).exists()
        assert capfd.readouterr().err == said(STOPPED, verb="off")
    finally:
        signal.signal(number, old)


@waiting
def test_the_terminals_ctrl_c_does_not_reach_what_they_start(machine, monkeypatch):  # noqa: F811
    machine.layered()
    seen, real = [], serverreadonly.subprocess.run

    def also(argv, **more):
        seen.append((argv[0], more.get("start_new_session")))
        return real(argv, **more)
    monkeypatch.setattr(serverreadonly.subprocess, "run", also)
    assert read_only("off") == 0
    assert {name for name, _ in seen} == {"mount", "chroot", "umount"} and all(apart for _, apart in seen)


@waiting
def test_on_after_an_off_that_was_cut_off_does_not_say_that_there_is_nothing_to_do(machine, capfd):  # noqa: F811
    """GRUB's settings have rd.overlay still, and nothing that would keep it there: the next kernel would start without the layer."""
    assert read_only("on") == 0
    (machine.root / OURS).unlink()
    capfd.readouterr()
    assert read_only("on") == 0
    assert (machine.root / OURS).exists() and f"wrote /{OURS}" in capfd.readouterr().out


@waiting
def test_and_under_the_layer_it_says_to_finish_off_first(machine, capfd):  # noqa: F811
    machine.layered()
    (machine.root / REAL / "etc/default/grub.d").chmod(0o755)
    (machine.root / REAL / OURS).unlink()
    assert read_only("on") == 244
    assert capfd.readouterr().err == said("read-only off was begun and cut off: run it again, and restart, before this; nothing was changed", verb="on")
