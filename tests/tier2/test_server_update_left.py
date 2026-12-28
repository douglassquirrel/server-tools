"""Tier 2: `server-setup update` from the Mac looks at what the update before it may have left, sets the upgrade no limit, says in each ending not to restart, and answers a stop in words, as `update --here` does (gardener's Request 116, point 6)."""
import time

import pytest
from test_cleanroom_stops import STOPS, stop
from test_server_update import (  # noqa: F401
    AFTER_UPGRADE,
    BEFORE,
    answers,
    dialog,
    dialog_calls,
    holds,
    read_answer,
    said,
    update,
)

from servertools import servers, serversetup, serverupdate

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
NEWEST = "7.0.0-1021-aws"
NOTHING = "update: nothing to update, and the server runs its newest kernel"
AGAIN = "do not restart it: run this update again"


def nothing_new(**parts):
    return read_answer(sim=(), kernel_now=NEWEST, **parts)


def test_with_nothing_to_update_a_hold_that_is_off_is_put_back(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, nothing_new(held=(), file=None))
    assert update(site) == 0
    assert capfd.readouterr() == (said(f"{NOTHING}; the hold was not complete, and is put back", "(hold on)"), "")
    assert holds.asked == ["on"] and dialog_calls(dialog) == []


def test_with_nothing_to_update_a_hold_that_cannot_be_put_back_is_207(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, nothing_new(held=(), file=None))
    holds.result["code"] = 203
    assert update(site) == 207
    assert capfd.readouterr().err == said("update: the hold is not complete, as said above: run this update again")


def test_a_dry_run_says_that_the_hold_is_off_and_leaves_it(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, nothing_new(held=(), file=None))
    assert update(site, dry_run=True) == 0
    assert capfd.readouterr() == (said(f"{NOTHING}; the hold is not complete, and would be put back", "--dry-run: nothing was changed"), "")
    assert holds.asked == []


@pytest.mark.parametrize("module, named", [("595.110.01", "595.110.01"), ("", "none")])
@pytest.mark.parametrize("dry_run, held, state", [(False, True, "is on"), (False, False, "was put back"), (True, False, "is NOT complete")])
def test_with_nothing_to_update_a_module_that_is_not_the_drivers_is_216(site, answers, dialog, holds, capfd, module, named, dry_run, held, state):  # noqa: F811
    answers.call(1, nothing_new(next_module=module, **({} if held else {"held": (), "file": None})))
    assert update(site, dry_run) == 216
    assert capfd.readouterr().err == said(f"update: nothing to update, but the kernel booted next, {NEWEST}, has the NVIDIA module {named}, not 595.112.07 as the driver: "
                                          f"do not restart this machine; the hold {state}")


def test_the_upgrade_has_no_limit_and_says_from_time_to_time_that_it_runs(site, answers, dialog, holds, capfd, monkeypatch):  # noqa: F811
    """Past one only ssh was ended here: apt went on there with the hold off, and it was told as a server that had stopped answering."""
    monkeypatch.setattr(serverupdate, "SAY_AGAIN", 0.05)
    answers.happy()
    limits, real = [], servers.run_ssh

    def run(argv, limit, **given):
        limits.append(limit)
        if len(limits) == 2:
            time.sleep(0.3)
        return real(argv, limit, **given)
    monkeypatch.setattr(servers, "run_ssh", run)
    assert update(site) == 0
    assert limits[1] is None and None not in limits[:1] + limits[2:]
    still = [line for line in capfd.readouterr().out.splitlines() if "still runs" in line]
    assert still and still[0] + "\n" == said("update: the upgrade still runs, 0 minutes by now: do not restart gex")


# Each ending says not to restart

def test_an_upgrade_whose_connection_was_lost(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, BEFORE)
    answers.call(2, code=255)
    assert update(site) == 203
    assert capfd.readouterr().err == said("update: the server stopped answering during the update: apt may still be at work there, and the hold may be off: do not restart it: "
                                          "run this update again in a few minutes")


def test_an_upgrade_that_failed(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, BEFORE)
    answers.call(2, err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    assert update(site) == 215
    assert capfd.readouterr().err == said("update: the upgrade failed on the server (exit 100): E: Sub-process /usr/bin/dpkg returned an error code (1); the hold was put back as said above. "
                                          f"D{AGAIN[1:]}")


@pytest.mark.parametrize("err, code, ends, words", [("", 255, 203, "the server stopped answering before it could be read again"), ("x\n", 7, 220, "it could not be read again, as said above")])
def test_a_server_that_cannot_be_read_again(site, answers, dialog, holds, capfd, err, code, ends, words):  # noqa: F811
    answers.call(1, BEFORE)
    answers.call(3, err=err, code=code)
    assert update(site) == ends
    assert capfd.readouterr().err.splitlines()[-1] + "\n" == said(f"update: the upgrade was made, but {words}; the hold may be off: {AGAIN}")


def test_a_module_that_is_not_the_drivers_after_the_upgrade(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, BEFORE)
    answers.call(3, read_answer(sim=(), next_kernel="7.0.0-1024-aws", next_module="", held=(), file=None))
    assert update(site) == 216
    assert capfd.readouterr().err.endswith("not 595.112.07 as the driver: not rebooted, and do not restart it; the hold was put back\n")


def test_a_hold_that_did_not_come_back_after_the_upgrade(site, answers, dialog, holds, capfd):  # noqa: F811
    answers.call(1, BEFORE)
    answers.call(3, AFTER_UPGRADE)
    holds.result["code"] = 207
    assert update(site) == 207
    assert capfd.readouterr().err == said("update: upgraded, but the hold is not complete, as said above, and the server was not restarted: run this update again")


# A stop, answered in words

CHANGING = "server-setup: stopped by hand: what was begun on the server may go on there: do not restart it before you have run {} again and it has ended well\n"


@pytest.mark.parametrize("number", STOPS)
@pytest.mark.parametrize("args, words", [(("update",), CHANGING.format("update")), (("driver", "install"), CHANGING.format("driver install")),
                                         (("log", "on"), CHANGING.format("log on")), (("first-boot",), CHANGING.format("first-boot")),
                                         (("inspect",), "server-setup: stopped by hand\n"), (("update", "--dry-run"), "server-setup: stopped by hand\n")])
def test_a_stop_is_no_traceback(site, capfd, monkeypatch, args, words, number):
    monkeypatch.setattr(servers, "run_ssh", lambda *_args, **_given: stop(number))
    try:
        assert serversetup.main(list(args)) == 130
    except KeyboardInterrupt:
        raise AssertionError("a traceback") from None
    assert capfd.readouterr() == ("", words)
