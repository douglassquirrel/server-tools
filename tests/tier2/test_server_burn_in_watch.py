"""Tier 2: accept's burn-in keeps its watch of the card, and the card's load ends without us (gardener's reading of 87f6c41, 26 December 2026, 22:26Z, five to mend; PLAN.md, Settled 311): Ctrl-Z and Ctrl-\\, a clock that somebody sets, a Ctrl-C while the last
loads are being stopped, and an end of the load's own. As root the card's load runs no more. The machine is that of test_server_burn_in.py."""
import os
import pwd
import signal
import time

import pytest
from conftest import STUBS
from test_server_burn_in import ME, box, burn_in, has, said, scratch  # noqa: F401
from test_server_burn_in_stops import APPS, LOAD, busy  # noqa: F401

from servertools import serverburnload


@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
@pytest.mark.parametrize("name", ["root", "another name of root's"])
def test_the_cards_load_never_runs_as_root(box, capfd, monkeypatch, name, dry_run):  # noqa: F811
    real = pwd.getpwnam
    monkeypatch.setattr(pwd, "getpwnam", lambda asked: real("root" if asked == name else asked))
    assert burn_in("card", "--time", "60s", "--card-load", "/opt/lab/burn", "--card-load-as", name, *dry_run) == 237
    assert capfd.readouterr().err == (f"server-setup: here: accept: --card-load-as {name}: the card's load never runs as root: name an account that may use the card, "
                                      "such as the one whose program it is; nothing was started\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_load_has_an_end_of_its_own_a_minute_after_its_time(busy, monkeypatch):  # noqa: F811
    """Were our own process killed, or held by a disk that hangs, the card would be under load for ever. A shell of root's stands before the account's program, so that the account cannot take it away."""
    started = []
    real = serverburnload.subprocess.Popen
    monkeypatch.setattr(serverburnload.subprocess, "Popen", lambda argv, **more: started.append(argv) or real(argv, **more))
    assert burn_in("card", *LOAD, "--time", "90s") == 0
    argv = next(argv for argv in started if argv[-1] == "card-load")
    assert (argv[:2], argv[3:5]) == (["sh", "-c"], ["sh", "150"]) and os.path.basename(argv[5]) == "setpriv" and argv[-3:-1] == ["sh", "-c"]


@pytest.fixture
def load(monkeypatch):
    """A card's load of the tests' own account, that ends anyhow a second after its time of none; real processes."""
    monkeypatch.setattr(serverburnload, "ENDS_ANYHOW", 1)
    monkeypatch.setattr("servertools.cardapart.SETPRIV", str(STUBS / "setpriv" / "setpriv"))
    made = []

    def start(command):
        made.append(serverburnload.Card(command, 0, pwd.getpwnam(ME), dict))
        made[0].start()
        return made[0]
    yield start
    for one in made:
        one.stop()


def gone(number, within):
    """Whether nothing of this group is left within so many seconds."""
    end = time.monotonic() + within
    while time.monotonic() < end:
        try:
            os.killpg(number, 0)
        except (ProcessLookupError, PermissionError):
            return True
        time.sleep(0.05)
    return False


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("command", ["sleep 44", "trap '' TERM; sleep 44; sleep 44", "(trap '' TERM; sleep 44) & sleep 44; true"])
def test_nobody_need_be_there_for_that_end_and_nothing_of_the_group_outlives_it(load, command):
    """Seen on a real machine: `timeout` asks first and then watches only the program that it started, and one of its two makes ends no more than that one with KILL."""
    child = load(command).child
    child.poll()          # nobody else looks at it
    time.sleep(0.5)
    os.killpg(child.pid, 0)
    child.wait(10)
    assert gone(child.pid, 5)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_load_that_ends_by_itself_ends_with_its_own_exit(load):
    child = load("exit 7").child
    assert child.wait(10) == 7


def test_ctrl_z_does_not_pause_the_watch(busy):  # noqa: F811
    seen = []
    busy.clock.at(30, lambda: seen.append(signal.getsignal(signal.SIGTSTP)))
    before = signal.getsignal(signal.SIGTSTP)
    assert burn_in("card", *LOAD, "--time", "60s") == 0
    assert (seen, signal.getsignal(signal.SIGTSTP)) == ([signal.SIG_IGN], before)


def test_ctrl_backslash_stops_it_as_ctrl_c_does(busy, capfd):  # noqa: F811
    def pressed():
        assert callable(signal.getsignal(signal.SIGQUIT))          # else the signal would end the tests
        os.kill(os.getpid(), signal.SIGQUIT)
    busy.clock.at(30, pressed)
    assert burn_in("card", *LOAD, "--time", "60s") == 236
    assert said(capfd)[1].endswith("stopped by hand: nothing was judged\n") and (busy.programs / "card-load.stopped").exists()


@pytest.mark.parametrize("by", [-3600, 3600])
def test_a_clock_that_somebody_sets_changes_neither_the_looks_nor_the_time(busy, monkeypatch, capfd, by):  # noqa: F811
    from servertools import serverburnin
    looks, ended = [], []
    real_look, real_stop = serverburnin._Seen.look, serverburnload.Card.stop
    monkeypatch.setattr(serverburnin._Seen, "look", lambda self: looks.append(busy.clock.time) or real_look(self))
    monkeypatch.setattr(serverburnload.Card, "stop", lambda self: ended.append(busy.clock.time) or real_stop(self))
    begun = busy.clock.time
    busy.clock.at(20, lambda: setattr(busy.clock, "set_by", by))
    assert burn_in("card", *LOAD, "--time", "10m") == 0
    assert 600 <= ended[0] - begun < 610 and len(looks) > 80


def test_the_kernels_errors_are_read_from_where_its_log_stood_at_the_start(box, capfd):  # noqa: F811
    """Not from a time: a clock that is set back stamps them earlier than the start."""
    box.holds_memory()
    box.put("journalctl.--show-cursor.out", "-- No entries --\n-- cursor: s=6b29;i=1ea73;b=5dd2\n")
    box.put("journalctl.--after-cursor.out", "2027-01-15T07:00:30+0000 box kernel: NVRM: Xid (PCI:0000:01:00): 79\n")
    assert burn_in("memory", "--time", "60s") == 236
    assert has(said(capfd)[0], "NOT OK: hardware errors in the kernel's log during it: #: ####-##-##T##:##:##+#### box kernel: NVRM: Xid (PCI:####:##:##): ## (expected none)")
    assert box.args("journalctl") == [["--show-cursor", "-k", "-n", "0", "--no-pager"], ["--after-cursor=s=6b29;i=1ea73;b=5dd2", "-k", "--no-pager", "-o", "short-iso"]]


def test_what_stays_on_the_card_is_said_though_ctrl_c_comes_while_a_disk_is_waited_for(busy, scratch, monkeypatch, capfd):  # noqa: F811
    real, pressed = serverburnload.Disk.stop, []

    def stop(self):
        if not pressed:
            pressed.append(True)
            raise KeyboardInterrupt
        real(self)
    monkeypatch.setattr(serverburnload.Disk, "stop", stop)
    busy.holds_memory()
    busy.put(APPS, "")
    busy.clock.at(20, lambda: busy.put(APPS, "4711, /opt/lab/burn\n"))
    assert burn_in("all", "--scratch", scratch, *LOAD, "--time", "60s") == 236
    lines, err = said(capfd)
    assert pressed and err.endswith("stopped by hand: nothing was judged\n")
    assert len([line for line in lines if line.startswith("NOT OK: what the load left on the card: still there: 4711 /opt/lab/burn: ")]) == 1
