"""Tier 2: server-boot says why a program is not running when /data/work did not mount (qiang's Request 19; Settled 175, tried on Lima on 20 December 2026): its unit
needs /data/work (RequiresMountsFor), so when data-work.mount failed systemd refuses it, "dependency failed", and `status` said it was stopped as if by a person and
`start` passed on systemctl's "A dependency job ... failed". Now both say that /data/work is not mounted. systemctl is a stand-in (tests/stubs/boot)."""
import contextlib
import io

import pytest
from test_server_boot import ENDED, RUNNING, STOPPED, added, machine  # noqa: F401

from servertools import serverboot

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
WORDS = ("/data/work is not mounted (systemd says data-work.mount failed), so this was not started: mount the disk (restart the machine), "
         "then server-boot --here start")
MOUNT = "data-work.mount"


def failed_mount(machine):  # noqa: F811
    machine.shows("ActiveState=failed\n", MOUNT)


def said(call, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = call(*args)
    return code, out.getvalue(), err.getvalue()


@WAITING
def test_status_of_a_program_that_was_refused_for_the_disk_says_so(added):  # noqa: F811
    added.shows(STOPPED)
    failed_mount(added)
    code, out, err = said(serverboot.status, "in-house-tools", "page")
    assert (code, err) == (250, "")
    assert out.splitlines()[0] == f"server-boot: status: in-house-tools/page: not running: {WORDS}"


def test_status_of_a_stopped_program_with_a_mounted_disk_is_as_before(added):  # noqa: F811
    added.shows(STOPPED)
    code, out, _ = said(serverboot.status, "in-house-tools", "page")
    assert code == 250
    assert out.splitlines()[0] == ("server-boot: status: in-house-tools/page: not running: stopped, until the machine's next start or "
                                   "server-boot --here start")


def test_status_of_a_program_that_runs_is_as_before_whatever_the_mount_says(added):  # noqa: F811
    failed_mount(added)
    code, out, _ = said(serverboot.status, "in-house-tools", "page")
    assert code == 0 and "running since" in out.splitlines()[0]


@WAITING
@pytest.mark.parametrize("verb", ["start", "restart"])
def test_a_start_that_systemd_refuses_for_the_disk_says_so(added, verb):  # noqa: F811
    added.shows(STOPPED)
    failed_mount(added)
    added.fails(verb, "A dependency job for server-boot-in-house-tools.page.service failed. See 'journalctl -xe' for details.")
    code, out, err = said(getattr(serverboot, verb), "in-house-tools", "page")
    assert (code, out) == (248, "")
    assert err == f"server-boot: {verb}: in-house-tools/page: {WORDS}\n"


@pytest.mark.parametrize("verb", ["start", "restart"])
def test_a_start_that_fails_with_the_disk_mounted_passes_systemctls_words_on(added, verb):  # noqa: F811
    added.shows(STOPPED)
    added.fails(verb, "Failed to start server-boot-in-house-tools.page.service: Unit not found.")
    code, _, err = said(getattr(serverboot, verb), "in-house-tools", "page")
    assert (code, err) == (248, f"server-boot: {verb}: in-house-tools/page: systemctl: Failed to start server-boot-in-house-tools.page.service: Unit not found.\n")
