"""Tier 1: what server-setup accept read on the machine, as facts (Settled 147; PLAN.md "server-setup accept"). The answer's shape is what the
read gave on the Lima machine on 19 December 2026 (no card there); nvidia-smi's lines are in the shape virtual Miao's gave on 12 December, and
smartctl's JSON has the fields smartctl 7 writes for an NVMe disk. All values are invented."""
import json

import pytest

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

MODULE = "Size: 64 GB\nType: DDR5\nType Detail: Synchronous Registered (Buffered)\nSpeed: 6400 MT/s\nConfigured Memory Speed: 5200 MT/s\n"
EMPTY_SLOT = "Size: No Module Installed\nType: Unknown\nType Detail: Unknown\nSpeed: Unknown\nConfigured Memory Speed: Unknown\n"


def smart(passed=True, hours=3, media_errors=0):
    return json.dumps({"smart_status": {"passed": passed, "nvme": {"value": 0}},
                       "nvme_smart_health_information_log": {"critical_warning": 0, "percentage_used": 0, "media_errors": media_errors},
                       "power_on_time": {"hours": hours}}, indent=2) + "\n"


def answer(**parts):
    """The read's answer for the example box; each part can be given otherwise."""
    texts = {
        "cpu": "Example 9000X 24-Cores", "cores": "24", "threads": "48", "release": "Ubuntu 26.04.1 LTS", "kernel": "7.0.0-48-generic",
        "memory": "263721984", "modules": f"\nError Correction Type: Multi-bit ECC\n{MODULE * 4}{EMPTY_SLOT * 4}", "edac": "1",
        "card": "\nExample RTX 9 Workstation Edition, 97887 MiB, 595.112.07, 600.00 W, Enabled\n", "cuda": "13.2",
        "pci": "\n01:00.0 VGA compatible controller: NVIDIA Corporation Device 0000 (rev a1)\n",
        "disks": ("\nnvme0n1 2000398934016 disk Example SSD 9 2TB\nnvme1n1 4000787030016 disk Example SSD 9 4TB\n"
                  "loop0 4096 loop \nsr0 1073741312 rom Example DVD\n"),
        "smart0": f"nvme0n1\n{smart(hours=3)}", "smart1": f"nvme1n1\n{smart(hours=4)}", "errors": "\n",
        "links": "\nlo UNKNOWN 127.0.0.1/8 ::1/128 \nwlp3s0 UP 192.168.1.20/24 fe80::1/64 \nenp4s0 DOWN \n",
        "radios": "\nphy0 wlan soft=0 hard=0\nhci0 bluetooth soft=1 hard=0\n", "end": ""}
    texts.update(parts)
    return "".join(f"@@{name.rstrip('01')}@@ {text}".rstrip("\n ") + "\n" for name, text in texts.items() if text is not None)


def read(text):
    from servertools import serveraccept
    return serveraccept.read_accept(text)


def test_the_machine():
    facts = read(answer())
    assert {key: facts[key] for key in ("cpu", "cores", "threads", "release", "kernel", "memory", "edac", "ecc")} == {
        "cpu": "Example 9000X 24-Cores", "cores": 24, "threads": 48, "release": "Ubuntu 26.04.1 LTS", "kernel": "7.0.0-48-generic",
        "memory": 263721984, "edac": 1, "ecc": "Multi-bit ECC"}


def test_the_memory_modules_without_the_empty_slots():
    assert read(answer())["modules"] == [{"size": "64 GB", "type": "DDR5", "detail": "Synchronous Registered (Buffered)",
                                          "speed": "6400 MT/s", "configured": "5200 MT/s"}] * 4


def test_the_card():
    facts = read(answer())
    assert (facts["card"], facts["cuda"], facts["pci"]) == (
        [{"name": "Example RTX 9 Workstation Edition", "memory": 97887, "driver": "595.112.07", "power": 600.0, "ecc": "Enabled"}], "13.2",
        ["01:00.0 VGA compatible controller: NVIDIA Corporation Device 0000 (rev a1)"])


def test_a_card_that_does_not_say_its_power_or_memory():
    facts = read(answer(card="\nExample RTX 9, [N/A], 595.112.07, [N/A], [N/A]\n"))
    assert facts["card"] == [{"name": "Example RTX 9", "memory": None, "driver": "595.112.07", "power": None, "ecc": "[N/A]"}]


def test_no_driver_yet():
    facts = read(answer(card="\n", cuda=""))
    assert (facts["card"], facts["cuda"], len(facts["pci"])) == ([], "", 1)


def test_nvidia_smi_saying_there_is_no_card_is_no_card():
    assert read(answer(card="\nNo devices were found\n"))["card"] == []


def test_the_disks_and_their_health():
    assert read(answer())["disks"] == [
        {"name": "nvme0n1", "size": 2000398934016, "model": "Example SSD 9 2TB", "smart": {"passed": True, "hours": 3, "media_errors": 0}},
        {"name": "nvme1n1", "size": 4000787030016, "model": "Example SSD 9 4TB", "smart": {"passed": True, "hours": 4, "media_errors": 0}}]


@pytest.mark.parametrize("text", ["", "smartctl: not JSON\n", '{"smartctl": {"exit_status": 2}}\n', "[1, 2]\n"])
def test_a_disk_whose_health_is_not_said(text):
    disks = read(answer(smart0=f"nvme0n1\n{text}"))["disks"]
    assert (disks[0]["smart"], disks[1]["smart"]["passed"]) == (None, True)


def test_a_disk_health_with_parts_missing():
    disks = read(answer(smart0='nvme0n1\n{"smart_status": {"passed": false}}\n'))["disks"]
    assert disks[0]["smart"] == {"passed": False, "hours": None, "media_errors": None}


def test_a_disk_with_no_model():
    assert read(answer(disks="\nvda 8589934592 disk \n", smart0=None, smart1=None))["disks"] == [
        {"name": "vda", "size": 8589934592, "model": "", "smart": None}]


def test_the_kernel_s_errors_links_and_radios():
    error = "2027-01-15T08:00:00+0000 box kernel: NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus."
    facts = read(answer(errors=f"\n{error}\n"))
    assert (facts["errors"], facts["links"], facts["radios"]) == (
        [error],
        [("lo", "UNKNOWN", ["127.0.0.1/8", "::1/128"]), ("wlp3s0", "UP", ["192.168.1.20/24", "fe80::1/64"]), ("enp4s0", "DOWN", [])],
        [{"name": "phy0", "type": "wlan", "soft": False, "hard": False}, {"name": "hci0", "type": "bluetooth", "soft": True, "hard": False}])


def test_a_machine_that_says_little():
    facts = read("@@cpu@@ -\n@@cores@@ 2\n@@threads@@ 2\n@@release@@ \n@@kernel@@ \n@@memory@@ \n@@modules@@\n@@edac@@ 0\n@@card@@\n@@cuda@@ \n"
                 "@@pci@@\n@@disks@@\n@@errors@@\n@@links@@\n@@radios@@\n@@end@@\n")
    assert facts == {"cpu": "-", "cores": 2, "threads": 2, "release": "", "kernel": "", "memory": None, "ecc": "", "modules": [],
                     "edac": 0, "card": [], "cuda": "", "pci": [], "disks": [], "errors": [], "links": [], "radios": []}


@pytest.mark.parametrize("text", ["", "@@cpu@@ Example\n", answer(end=None)])
def test_a_read_cut_short_is_none(text):
    assert read(text) is None
