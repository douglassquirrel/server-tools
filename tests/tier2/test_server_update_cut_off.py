"""Tier 2: `server-setup update --here --packages FOLDER` stopped by hand in its half hour, and the update after one that was cut off or failed (gardener's reading of 27 December 2026, points 6 and 7).
The signals are real ones, sent to this process while the upgrade's stand-in runs; the stand-ins and the answers are test_server_update_here.py's."""
import signal
import subprocess
import sys

import pytest
from test_cleanroom_stops import STOPS, stop
from test_server_update import answers, dialog, holds  # noqa: F401
from test_server_update import read_answer as answer_over_ssh
from test_server_update import update as over_ssh
from test_server_update_here import (  # noqa: F401
    ALONE,
    DONE,
    HOLD_ON_SCRIPT,
    here,
    nothing_new,
    said,
    update,
    whole,
    words_of,
)

from servertools import servers, serverupdate

LONG = "update: this can take up to 30 minutes, and nothing is shown meanwhile. A stop (Ctrl-C, a closed window) is heard once it has ended and the hold is back"
HEARD = "server-setup: here: update: a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended\n"


def during_the_upgrade(monkeypatch, act):
    """Something happens while the upgrade runs; how each program after it was started."""
    real, how = servers.run_ssh, []

    def run(argv, limit, **given):
        if limit == serverupdate.UPGRADE_TIME_LIMIT:
            act()
            how.clear()
        how.append({key: value for key, value in given.items() if key != "input"})
        return real(argv, limit, **given)
    monkeypatch.setattr(servers, "run_ssh", run)
    return how


def to_its_end():
    """The update; a stop that it does not hear itself is a failed test, not the end of pytest."""
    try:
        return update()
    except KeyboardInterrupt:
        raise AssertionError("the stop cut it off") from None



# Stopped by hand

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_says_before_it_begins_that_it_takes_long_and_when_a_stop_is_heard(here, capfd):  # noqa: F811
    whole(here)
    assert update() == 0
    lines = capfd.readouterr().out.splitlines()
    assert lines.index(said(LONG).strip()) + 1 == lines.index(said(f"update: upgraded {ALONE}").strip())


@pytest.mark.parametrize("number", STOPS)
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_during_the_upgrade_is_heard_once_the_hold_is_back(here, capfd, monkeypatch, number):  # noqa: F811
    before = [signal.getsignal(one) for one in STOPS]
    whole(here)
    during_the_upgrade(monkeypatch, lambda: stop(number))
    assert to_its_end() == 0
    out, err = capfd.readouterr()
    assert out.endswith(said(DONE)) and err == HEARD
    assert here.answers.sent(5) == HOLD_ON_SCRIPT and len(words_of(here)) == 6
    assert [signal.getsignal(one) for one in STOPS] == before


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_during_an_upgrade_that_fails_puts_the_hold_back_too(here, capfd, monkeypatch):  # noqa: F811
    whole(here)
    here.answers.call(3, "", err="E: dpkg was interrupted\n", code=100)
    during_the_upgrade(monkeypatch, stop)
    assert to_its_end() == 215
    err = capfd.readouterr().err
    assert "the upgrade failed (exit 100): E: dpkg was interrupted; the hold was put back" in err and err.endswith(HEARD)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_ctrl_c_does_not_reach_apt_nor_what_puts_the_hold_back(here, monkeypatch):  # noqa: F811
    """The terminal sends it to all programs of its session: these have one of their own."""
    whole(here)
    how = during_the_upgrade(monkeypatch, lambda: None)
    assert update() == 0
    assert how == [{"start_new_session": True}] * 4


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_terminal_that_is_gone_does_not_keep_the_hold_from_coming_back(here, monkeypatch):  # noqa: F811
    gone = []

    class Screen:
        encoding = "utf-8"

        def write(self, text):
            if gone:
                raise OSError(5, "Input/output error")
            return len(text)

        def flush(self):
            self.write("")
    whole(here)
    monkeypatch.setattr(sys, "stdout", Screen())
    monkeypatch.setattr(sys, "stderr", Screen())

    def closed():
        gone.append(True)
        stop(signal.SIGHUP)
    during_the_upgrade(monkeypatch, closed)
    assert to_its_end() == 0
    assert here.answers.sent(5) == HOLD_ON_SCRIPT


# After an upgrade that was cut off or failed

UNWHOLE = "@@unwhole@@\niU  nvidia-headless-no-dkms-595-server-open\niF  linux-image-7.0.0-1024-aws\n"
CUT_OFF = ("update: nothing to update, but 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws): an upgrade before this one failed or was cut off. "
           "Do not restart this machine: sudo dpkg --configure -a, then run this update again")


@pytest.mark.parametrize("more", [(), ("--dry-run",)])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_to_update_beside_packages_that_are_not_whole_is_215(here, capfd, more):  # noqa: F811
    here.answers.call(1, nothing_new(driver_version="").replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert update(*more) == 215
    assert capfd.readouterr() == ("", f"server-setup: here: {CUT_OFF}; the hold is on\n")
    assert len(words_of(here)) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_hold_that_the_update_before_it_left_off_is_put_back_beside_them(here, capfd):  # noqa: F811
    here.answers.call(1, nothing_new(held=(), file=None).replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    here.answers.call(2)
    here.answers.call(3, answer_over_ssh(sim=(), next_kernel="7.0.0-1021-aws"))
    assert update() == 215
    assert capfd.readouterr().err == f"server-setup: here: {CUT_OFF}; the hold was put back\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_dpkg_says_of_each_package_is_read(tmp_path):
    """Whole is: installed, taken away, or its settings left; and never one that must be installed again."""
    found = tmp_path / "dpkg-query"
    found.write_text("#!/bin/sh\ncase \"$*\" in *Status-Abbrev*Package*) printf '%s\\n' 'ii  bash' 'hi  linux-aws' 'rc  old' 'un  never' 'iU  a' 'iF  b' 'iHR c' 'iiR d' 'it  e' 'iW  f' ;; esac\n", encoding="utf-8")
    found.chmod(0o755)
    part = serverupdate.UNWHOLE_READ
    assert part in serverupdate.READ
    done = subprocess.run(["sh", "-c", part], capture_output=True, text=True, check=False, env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert serverupdate.read_update(done.stdout)["unwhole"] == ["a", "b", "c", "d", "e", "f"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dpkg_that_does_not_answer_is_not_taken_for_whole(tmp_path):
    (tmp_path / "dpkg-query").write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
    (tmp_path / "dpkg-query").chmod(0o755)
    done = subprocess.run(["sh", "-c", serverupdate.UNWHOLE_READ], capture_output=True, text=True, check=False, env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert serverupdate.read_update(done.stdout)["unwhole"] == ["dpkg's record cannot be read"]


# Over ssh the same words

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_update_over_ssh_says_so_too(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, answer_over_ssh(sim=(), kernel_now="7.0.0-1021-aws").replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert over_ssh(site) == 215
    assert capfd.readouterr() == ("", f"server-setup: gex: {CUT_OFF}\n")
    assert len(site.ssh_calls()) == 1 and holds.asked == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_many_are_counted_and_the_first_named():
    assert serverupdate.unwhole_words([f"p{number}" for number in range(9)]).startswith("nothing to update, but 9 packages are not set up whole (p0, p1, p2, p3, p4 and 4 more): ")
    assert serverupdate.unwhole_words(["p0"]).startswith("nothing to update, but 1 package is not set up whole (p0): ")
