"""Tier 2: `server-setup update --here --packages FOLDER` stopped by hand in its half hour, and the update after one that was cut off or failed (gardener's reading of 27 December 2026, points 6 and 7).
The signals are real ones, sent to this process while the upgrade's stand-in runs; the stand-ins and the answers are test_server_update_here.py's."""
import signal
import subprocess
import sys
import time

import pytest
from conftest import STUBS
from test_cleanroom_stops import STOPS, stop
from test_server_update import AFTER_UPGRADE as AFTER_OVER_SSH
from test_server_update import BEFORE as BEFORE_OVER_SSH
from test_server_update import answers, dialog, holds  # noqa: F401
from test_server_update import read_answer as answer_over_ssh
from test_server_update import update as over_ssh
from test_server_update_here import (  # noqa: F401
    ALONE,
    BEFORE,
    DONE,
    FOLDER,
    HOLD_ON_SCRIPT,
    LONG,
    here,
    nothing_new,
    said,
    update,
    whole,
    words_of,
)

from servertools import servers, serverunwhole, serverupdate, serverupdatehere

HEARD = "server-setup: here: update: a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended\n"


def during_the_upgrade(monkeypatch, act):
    """Something happens while the upgrade runs; how each program after it was started."""
    real, how = servers.run_ssh, []

    def run(argv, limit, **given):
        if limit is None:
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

def test_it_says_before_it_begins_that_it_takes_long_and_when_a_stop_is_heard(here, capfd):  # noqa: F811
    whole(here)
    assert update() == 0
    lines = capfd.readouterr().out.splitlines()
    assert lines.index(said(LONG).strip()) + 1 == lines.index(said(f"update: upgraded {ALONE}").strip())


@pytest.mark.parametrize("number", STOPS)
def test_a_stop_during_the_upgrade_is_heard_once_the_hold_is_back(here, capfd, monkeypatch, number):  # noqa: F811
    before = [signal.getsignal(one) for one in STOPS]
    whole(here)
    during_the_upgrade(monkeypatch, lambda: stop(number))
    assert to_its_end() == 0
    out, err = capfd.readouterr()
    assert out.endswith(said(DONE)) and err == HEARD
    assert here.answers.sent(5) == HOLD_ON_SCRIPT and len(words_of(here)) == 6
    assert [signal.getsignal(one) for one in STOPS] == before


def test_a_stop_during_an_upgrade_that_fails_puts_the_hold_back_too(here, capfd, monkeypatch):  # noqa: F811
    whole(here)
    here.answers.call(3, "", err="E: dpkg was interrupted\n", code=100)
    during_the_upgrade(monkeypatch, stop)
    assert to_its_end() == 215
    err = capfd.readouterr().err
    assert "the upgrade failed (exit 100): E: dpkg was interrupted; the hold was put back" in err and err.endswith(HEARD)


def test_ctrl_c_does_not_reach_apt_nor_what_puts_the_hold_back(here, monkeypatch):  # noqa: F811
    """The terminal sends it to all programs of its session: these have one of their own."""
    whole(here)
    how = during_the_upgrade(monkeypatch, lambda: None)
    assert update() == 0
    assert how == [{"start_new_session": True}] * 4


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
CONFIGURE = "sudo dpkg --configure -a (if it says that a package is missing: {}, then the same again)"
FROM_FOLDER, FROM_NETWORK = CONFIGURE.format(f"sudo dpkg -i its .deb from {FOLDER}"), CONFIGURE.format("sudo apt-get -f install")
CUT_OFF_WORDS = ("update: nothing to update, but 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws): an upgrade before this one failed or was cut off. "
                 "Do not restart this machine: {}, then run this update again")
CUT_OFF = CUT_OFF_WORDS.format(FROM_FOLDER)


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


def unwhole(tmp_path):
    """What this part of the read finds, run by the real sh with the stand-in for dpkg-query."""
    done = subprocess.run(["sh", "-c", serverunwhole.READ], capture_output=True, text=True, check=False,
                          env={"PATH": f"{STUBS / 'dpkg'}:/usr/bin:/bin", "DPKG_TEST_SAYS": str(tmp_path / "says")})
    return serverupdate.read_update(done.stdout)["unwhole"]


def test_what_dpkg_says_of_each_package_is_read(tmp_path):
    """Whole is: installed, taken away, or its settings left; and never one that must be installed again."""
    (tmp_path / "says").write_text("ii  bash\nhi  linux-aws\nrc  old\nun  never\niU  a\niF  b\niHR c\niiR d\nit  e\niW  f\n", encoding="utf-8")
    assert serverunwhole.READ in serverupdate.READ and unwhole(tmp_path) == ["a", "b", "c", "d", "e", "f"]


def test_a_dpkg_that_does_not_answer_is_not_taken_for_whole(tmp_path):
    assert unwhole(tmp_path) == ["dpkg's record cannot be read"]


# Over ssh the same words

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_update_over_ssh_says_so_too(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, answer_over_ssh(sim=(), kernel_now="7.0.0-1021-aws").replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert over_ssh(site) == 215
    assert capfd.readouterr() == ("", f"server-setup: gex: {CUT_OFF_WORDS.format(FROM_NETWORK)}; the hold is on\n")
    assert len(site.ssh_calls()) == 1 and holds.asked == []


BESIDE = "update: 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws): an upgrade before this one failed or was cut off, and this one is to finish it: do not restart gex before it has"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("dry_run", [False, True])
def test_over_ssh_they_are_said_too_where_there_is_something_to_change(site, answers, dialog, holds, capfd, dry_run):  # noqa: F811
    answers.happy()
    answers.call(1, BEFORE_OVER_SSH.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert over_ssh(site, dry_run) == 0
    assert capfd.readouterr().out.startswith(f"server-setup: gex: {BESIDE}\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_restart_follows_an_upgrade_that_leaves_them(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.happy()
    answers.call(3, AFTER_OVER_SSH.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert over_ssh(site) == 215
    assert capfd.readouterr().err == f"server-setup: gex: {LEFT_BY_IT.format(FROM_NETWORK)}; the hold was put back\n"
    assert len(site.ssh_calls()) == 3 and holds.asked == ["on"]


LEFT_BY_IT = ("update: upgraded, but 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws). "
              "Do not restart this machine: {}, then run this update again")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_is_one_at_the_machine_called_done(here, capfd):  # noqa: F811
    whole(here, after=AFTER_OVER_SSH.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert update() == 215
    assert capfd.readouterr().err == f"server-setup: here: {LEFT_BY_IT.format(FROM_FOLDER)}; the hold was put back\n"


def test_many_are_counted_and_the_first_named():
    assert serverunwhole.words({"unwhole": [f"p{number}" for number in range(9)], "anew": []}).startswith("nothing to update, but 9 packages are not set up whole (p0, p1, p2, p3, p4 and 4 more): ")
    assert serverunwhole.words({"unwhole": ["p0"], "anew": []}).startswith("nothing to update, but 1 package is not set up whole (p0): ")


# gardener's three of a791c72 (27 December 2026)



def test_the_upgrade_has_no_limit_of_its_own_and_says_from_time_to_time_that_it_runs(here, capfd, monkeypatch):  # noqa: F811
    """Past a limit only the shell that started apt was killed: apt went on out of reach, held dpkg's lock, and the hold could not come back."""
    monkeypatch.setattr(serverupdatehere, "SAY_AGAIN", 0.05)
    whole(here)
    limits, real = [], servers.run_ssh

    def run(argv, limit, **given):
        limits.append(limit)
        if len(limits) == 3:
            time.sleep(0.3)
        return real(argv, limit, **given)
    monkeypatch.setattr(servers, "run_ssh", run)
    assert update() == 0
    assert limits[2] is None and None not in limits[:2] + limits[3:]
    lines = capfd.readouterr().out.splitlines()
    still = [line for line in lines if "the upgrade still runs" in line]
    assert still and still[0] == "server-setup: here: update: the upgrade still runs, 0 minutes by now: do not restart this machine, and do not switch it off or pull the drive out"
    assert lines.index(still[-1]) < lines.index(said(f"update: upgraded {ALONE}").strip())


def test_after_an_upgrade_that_failed_it_says_not_to_restart(here, capfd):  # noqa: F811
    whole(here)
    here.answers.call(3, "", err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    assert update() == 215
    assert capfd.readouterr().err == ("server-setup: here: update: the upgrade failed (exit 100): E: Sub-process /usr/bin/dpkg returned an error code (1); the hold was put back. "
                                      "Do not restart this machine: run this update again\n")


def test_the_packages_that_are_not_whole_are_looked_for_before_apt_is_asked_anything():
    assert serverupdate.READ.index(serverunwhole.READ) < serverupdate.READ.index("@@sim@@")


BROKEN = "server-setup: {}: update: apt cannot say what an update would change (E: Unmet dependencies.), and 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws): an upgrade before this one failed or was cut off. "


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_apt_that_refuses_beside_them_is_said_with_them_and_not_with_its_own_advice(here, capfd):  # noqa: F811
    here.answers.call(1, UNWHOLE, err="You might want to run 'apt --fix-broken install'\nE: Unmet dependencies.\n", code=1)
    assert update() == 215
    assert capfd.readouterr() == ("", BROKEN.format("here") + f"Do not restart this machine: {FROM_FOLDER}, then run this update again\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_so_it_is_over_ssh(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, UNWHOLE, "E: Unmet dependencies.\n", 1)
    assert over_ssh(site) == 215
    assert capfd.readouterr() == ("", BROKEN.format("gex") + f"Do not restart this machine: {FROM_NETWORK}, then run this update again\n")


@pytest.mark.parametrize("state", ["iH ", "iHR", "iiR"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_that_dpkg_cannot_set_up_is_to_be_installed_anew(here, capfd, state):  # noqa: F811
    here.answers.call(1, nothing_new().replace("@@nextmodule@@", f"@@unwhole@@\n{state} libc6\n@@nextmodule@@"))
    assert update() == 215
    assert capfd.readouterr().err == (
        "server-setup: here: update: nothing to update, but 1 package is not set up whole (libc6): an upgrade before this one failed or was cut off. Do not restart this machine: first install libc6 anew "
        f"from {FOLDER} (sudo dpkg -i its .deb there), then {FROM_FOLDER}, then run this update again; the hold is on\n")


def test_an_update_that_can_go_on_beside_them_says_so_first(here, capfd):  # noqa: F811
    whole(here, before=BEFORE.replace("@@nextmodule@@", UNWHOLE + "@@nextmodule@@"))
    assert update() == 0
    assert said("update: 2 packages are not set up whole (nvidia-headless-no-dkms-595-server-open, linux-image-7.0.0-1024-aws): an upgrade before this one failed or was cut off, and this one "
                "is to finish it: do not restart this machine before it has") in capfd.readouterr().out
