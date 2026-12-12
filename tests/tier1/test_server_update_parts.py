"""Tier 1: server-setup update's pure parts: reading the server's answer and the fixed commands (Miao task 66a;
PLAN.md "server-setup", "Phase 2", 2c). The answers are invented, in the form seen on aws and on the Lima machine on
12 December 2026."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverupdate

SIM = ["Inst libapt-pkg7.0 [3.2.1ubuntu0.1] (3.2.2ubuntu0.1 Ubuntu:26.04/resolute-updates [amd64])",
       "Inst linux-image-7.0.0-48-generic (7.0.0-48.48 Ubuntu:26.04/resolute-updates [arm64])",
       "Inst linux-virtual [7.0.0-44.44] (7.0.0-48.48 Ubuntu:26.04/resolute-updates [arm64]) []",
       "Remv old-thing [1.0-1]",
       "Conf libapt-pkg7.0 (3.2.2ubuntu0.1 Ubuntu:26.04/resolute-updates [amd64])"]
HELDNEW = ["linux-aws 7.0.0-1021.22 7.0.0-1024.25", ("nvidia-utils-595-server 595.112.07-0ubuntu0.26.04.1 "
           "595.112.07-0ubuntu0.26.04.1"), "linux-image-aws 7.0.0-1021.22 (none)"]


def answer(boot="8f0b40c2-b7e7-4344-a077-f84b6949a72a", kernel_now="7.0.0-1018-aws", sim=tuple(SIM),
           heldnew=tuple(HELDNEW), next_module="595.112.07", driver_version="595.112.07", rest="@@tool@@ yes\n"):
    text = f"@@boot@@ {boot}\n@@kernel_now@@ {kernel_now}\n@@sim@@\n" + "".join(f"{s}\n" for s in sim)
    text += "@@heldnew@@\n" + "".join(f"{h}\n" for h in heldnew)
    return text + f"@@nextmodule@@ {next_module}\n@@driverversion@@ {driver_version}\n" + rest


def test_reads_each_part():
    facts = serverupdate.read_update(answer())
    assert facts == {
        "boot": "8f0b40c2-b7e7-4344-a077-f84b6949a72a",
        "kernel_now": "7.0.0-1018-aws",
        "changes": [("Inst", "libapt-pkg7.0", "3.2.1ubuntu0.1", "3.2.2ubuntu0.1"),
                    ("Inst", "linux-image-7.0.0-48-generic", "", "7.0.0-48.48"),
                    ("Inst", "linux-virtual", "7.0.0-44.44", "7.0.0-48.48"),
                    ("Remv", "old-thing", "1.0-1", "")],
        "held_newer": [("linux-aws", "7.0.0-1021.22", "7.0.0-1024.25")],
        "next_module": "595.112.07",
        "driver_version": "595.112.07"}


def test_empty_parts():
    facts = serverupdate.read_update(answer(sim=(), heldnew=(), next_module="", driver_version=""))
    assert facts["changes"] == [] and facts["held_newer"] == []
    assert facts["next_module"] == "" and facts["driver_version"] == ""


def test_lines_after_drivers_read_are_never_taken_for_changes():
    facts = serverupdate.read_update(answer(rest="@@tool@@ yes\nInst sneaky [1] (2 x)\n@@next@@ x\nlinux-aws 1 2\n"))
    assert [c[1] for c in facts["changes"]] == ["libapt-pkg7.0", "linux-image-7.0.0-48-generic", "linux-virtual",
                                               "old-thing"]
    assert facts["held_newer"] == [("linux-aws", "7.0.0-1021.22", "7.0.0-1024.25")]


@pytest.mark.parametrize("line", ["Inst $(reboot) [1] (2 x)", "Inst Upper [1] (2 x)", "Inst", "Remv", "Inst x"])
def test_a_change_line_not_of_a_package_name_or_cut_short_is_left_out(line):
    facts = serverupdate.read_update(answer(sim=[line]))
    assert facts["changes"] == []


def test_the_read_reads_only_and_ends_with_drivers_read():
    read = serverupdate.READ
    for part in ("@@boot@@", "@@kernel_now@@", "@@sim@@", "@@heldnew@@", "@@nextmodule@@", "@@driverversion@@",
                 "/proc/sys/kernel/random/boot_id", "apt-get -s", "apt-mark showhold", "apt-cache policy",
                 "modinfo -k"):
        assert part in read
    assert read.endswith("; " + serverupdate.serverdriver.READ)
    own = read[:-len(serverupdate.serverdriver.READ)]
    for change in ("apt-get update", "apt-get -y", "apt-mark hold", "apt-mark unhold", "reboot", "rm ", " > "):
        assert change not in own


def test_the_constants():
    assert serverupdate.BOOT_READ == "cat /proc/sys/kernel/random/boot_id"
    assert (serverupdate.TIME_LIMIT, serverupdate.UPGRADE_TIME_LIMIT) == (120, 1800)
    assert (serverupdate.POLL, serverupdate.BACK_WITHIN) == (15, 600)
    assert serverupdate.UPGRADE == ("DEBIAN_FRONTEND=noninteractive apt-get update -q && DEBIAN_FRONTEND=noninteractive "
                                    "apt-get -y -q -o Dpkg::Options::=--force-confold dist-upgrade")
    assert serverupdate.REBOOT == "nohup sh -c 'sleep 2; systemctl reboot' >/dev/null 2>&1 &\n"
