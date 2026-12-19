"""Tier 1: what server-setup accept makes of the facts it read, beside the values expected (qiang's Request 02, checks 1 to 6 and 8; Settled 147;
PLAN.md "server-setup accept"): one check a line, in this order, each ok, not ok or to note. What nothing was expected of is to note; a disk's
health and the kernel's errors are judged always. All values are invented."""
import copy

import pytest

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

MODULE = {"size": "64 GB", "type": "DDR5", "detail": "Synchronous Registered (Buffered)", "speed": "6400 MT/s", "configured": "5200 MT/s"}
GOOD = {"passed": True, "hours": 3, "media_errors": 0}
FACTS = {
    "cpu": "Example 9000X 24-Cores", "cores": 24, "threads": 48, "release": "Ubuntu 26.04.1 LTS", "kernel": "7.0.0-48-generic",
    "memory": 263721984, "ecc": "Multi-bit ECC", "modules": [MODULE] * 4, "edac": 1,
    "card": [{"name": "Example RTX 9 Workstation Edition", "memory": 97887, "driver": "595.112.07", "power": 600.0, "ecc": "Enabled"}],
    "cuda": "13.2", "pci": ["01:00.0 VGA compatible controller: NVIDIA Corporation Device 0000 (rev a1)"],
    "disks": [{"name": "nvme0n1", "size": 2000398934016, "model": "Example SSD 9 2TB", "smart": GOOD},
              {"name": "nvme1n1", "size": 4000787030016, "model": "Example SSD 9 4TB", "smart": {**GOOD, "hours": 4}}],
    "errors": [], "links": [("lo", "UNKNOWN", ["127.0.0.1/8"]), ("wlp3s0", "UP", ["192.168.1.20/24"]), ("enp4s0", "DOWN", [])],
    "radios": [{"name": "phy0", "type": "wlan", "soft": False, "hard": False}, {"name": "hci0", "type": "bluetooth", "soft": True,
                                                                             "hard": False}]}
EXPECTED = {"processor": "Example 9000X", "release": "26.04", "driver": "595", "cuda": (13, 2),
            "card": "Example RTX 9 Workstation Edition", "card_memory": 95, "card_power": 600, "memory": 250, "modules": (4, 64),
            "disks": [(2.0, "Example SSD 9"), (4.0, "Example SSD 9")], "disk_hours": 50}


def judge(expected=None, **changes):
    from servertools import serveraccept
    facts = copy.deepcopy(FACTS)
    facts.update(changes)
    return [tuple(check) for check in serveraccept.judge(facts, EXPECTED if expected is None else expected)]


def found(looked, expected=None, **changes):
    """The check or checks whose name is this: (expected, found, verdict) each."""
    return [check[1:] for check in judge(expected, **changes) if check[0] == looked]


def test_the_whole_box_as_expected():
    assert judge() == [
        ("the processor", "Example 9000X", "Example 9000X 24-Cores, 24 cores, 48 threads", "ok"),
        ("the release", "26.04", "Ubuntu 26.04.1 LTS", "ok"),
        ("the kernel", "", "7.0.0-48-generic", "to note"),
        ("the card", "one Example RTX 9 Workstation Edition", "Example RTX 9 Workstation Edition", "ok"),
        ("the card's memory", "at least 95 GiB", "95.6 GiB", "ok"),
        ("the card's power limit", "600 W", "600 W", "ok"),
        ("the card's driver", "595", "595.112.07", "ok"),
        ("the driver's CUDA", "at least 13.2", "13.2", "ok"),
        ("the card's error correction", "", "Enabled", "to note"),
        ("the memory", "at least 250 GiB", "251.5 GiB", "ok"),
        ("the memory modules", "4 of 64 GB", "4 of 64 GB, DDR5, Synchronous Registered (Buffered), 6400 MT/s, running at 5200 MT/s", "ok"),
        ("the memory's error correction", "", "Multi-bit ECC; 1 memory controller reports errors to the kernel", "to note"),
        ("a disk of 2 TB", "Example SSD 9", "nvme0n1, 2.0 TB, Example SSD 9 2TB", "ok"),
        ("a disk of 4 TB", "Example SSD 9", "nvme1n1, 4.0 TB, Example SSD 9 4TB", "ok"),
        ("the health of nvme0n1", "passed, no media errors, at most 50 hours on", "passed, 0 media errors, 3 hours on", "ok"),
        ("the health of nvme1n1", "passed, no media errors, at most 50 hours on", "passed, 0 media errors, 4 hours on", "ok"),
        ("hardware errors in the kernel's log", "none", "none", "ok"),
        ("the network links", "", "wlp3s0 up 192.168.1.20/24; enp4s0 down", "to note"),
        ("the radios", "", "phy0 (wlan) on; hci0 (bluetooth) blocked", "to note")]


def test_with_nothing_expected_only_health_and_errors_are_judged():
    checks = judge({"disks": []})
    assert {check[0]: check[3] for check in checks if check[3] != "to note"} == {
        "the health of nvme0n1": "ok", "the health of nvme1n1": "ok", "hardware errors in the kernel's log": "ok"}
    assert [check[1] for check in checks if check[3] == "to note"] == [""] * (len(checks) - 3)
    assert ("another disk", "", "nvme0n1, 2.0 TB, Example SSD 9 2TB", "to note") in checks


@pytest.mark.parametrize("change, looked, words", [
    ({"cpu": "Example 7000 16-Core", "cores": 16, "threads": 32}, "the processor", "Example 7000 16-Core, 16 cores, 32 threads"),
    ({"release": "Ubuntu 24.04.3 LTS"}, "the release", "Ubuntu 24.04.3 LTS"),
    ({"cuda": "13.0"}, "the driver's CUDA", "13.0"), ({"cuda": "12.10"}, "the driver's CUDA", "12.10"),
    ({"memory": 197132288}, "the memory", "188.0 GiB"), ({"memory": None}, "the memory", "not said"),
    ({"modules": [MODULE] * 3}, "the memory modules",
     "3 of 64 GB, DDR5, Synchronous Registered (Buffered), 6400 MT/s, running at 5200 MT/s"),
    ({"modules": [MODULE] * 3 + [{**MODULE, "size": "32 GB"}]}, "the memory modules",
     ("3 of 64 GB, DDR5, Synchronous Registered (Buffered), 6400 MT/s, running at 5200 MT/s; 1 of 32 GB, DDR5, Synchronous Registered "
      "(Buffered), 6400 MT/s, running at 5200 MT/s")),
    ({"errors": ["kernel: one", "kernel: two"]}, "hardware errors in the kernel's log", "2: kernel: one; kernel: two")])
def test_what_is_not_as_expected_is_not_ok(change, looked, words):
    [(_, text, verdict)] = found(looked, **change)
    assert (text, verdict) == (words, "not ok")


def test_a_newer_cuda_is_ok():
    assert found("the driver's CUDA", cuda="13.10") == [("at least 13.2", "13.10", "ok")]


# The card

def card(**changes):
    return [{**FACTS["card"][0], **changes}]


def test_a_card_held_to_300_w_is_the_wrong_card():
    assert found("the card's power limit", card=card(power=300.0)) == [("600 W", "300 W", "not ok")]


def test_another_card_or_two_cards_are_not_ok():
    assert found("the card", card=card(name="Example RTX 9 Server Edition")) == [
        ("one Example RTX 9 Workstation Edition", "Example RTX 9 Server Edition", "not ok")]
    assert found("the card", card=card() * 2) == [
        ("one Example RTX 9 Workstation Edition", "2 cards: Example RTX 9 Workstation Edition; Example RTX 9 Workstation Edition", "not ok")]


def test_a_card_with_too_little_memory_or_another_driver():
    assert found("the card's memory", card=card(memory=49152)) == [("at least 95 GiB", "48.0 GiB", "not ok")]
    assert found("the card's driver", card=card(driver="620.10.01")) == [("595", "620.10.01", "not ok")]


def test_what_the_card_does_not_say_is_to_note():
    change = card(memory=None, power=None)
    assert found("the card's memory", card=change) + found("the card's power limit", card=change) == [
        ("at least 95 GiB", "not said", "to note"), ("600 W", "not said", "to note")]


def test_with_no_driver_the_card_is_to_note_and_nothing_more_is_asked_of_it():
    checks = judge(card=[], cuda="")
    assert [check for check in checks if "card" in check[0] or "CUDA" in check[0]] == [
        ("the card", "one Example RTX 9 Workstation Edition",
         ("no driver answers yet, so only seen on the bus: 01:00.0 VGA compatible controller: NVIDIA Corporation Device 0000 (rev a1); run "
          "this again once the driver is installed"), "to note")]


def test_no_card_at_all_is_not_ok_when_one_is_expected():
    assert found("the card", card=[], cuda="", pci=[]) == [("one Example RTX 9 Workstation Edition", "none seen", "not ok")]
    assert found("the card", {"disks": []}, card=[], cuda="", pci=[]) == [("", "none seen", "to note")]


# Memory, disks, network

def test_modules_and_error_correction_not_said():
    assert found("the memory modules", modules=[]) == [("4 of 64 GB", "not said", "to note")]
    assert found("the memory's error correction", ecc="", edac=0) == [
        ("", "not said; no memory controller reports errors to the kernel", "to note")]


def test_a_disk_missing_and_one_not_expected():
    disks = [FACTS["disks"][0], {"name": "sda", "size": 500107862016, "model": "Other Disk", "smart": GOOD}]
    checks = judge(disks=disks)
    assert [check for check in checks if check[0] in ("a disk of 2 TB", "a disk of 4 TB", "another disk")] == [
        ("a disk of 2 TB", "Example SSD 9", "nvme0n1, 2.0 TB, Example SSD 9 2TB", "ok"),
        ("a disk of 4 TB", "Example SSD 9", "none seen", "not ok"), ("another disk", "", "sda, 0.5 TB, Other Disk", "to note")]


def test_two_disks_expected_alike_need_two_disks():
    expected = {"disks": [(2.0, "Example SSD 9"), (2.0, "Example SSD 9")]}
    assert [check[2] for check in found("a disk of 2 TB", expected)] == ["ok", "not ok"]


def test_the_size_of_a_disk_counts_within_a_tenth():
    assert [check[2] for check in found("a disk of 1.8 TB", {"disks": [(1.8, "Example")]}, disks=FACTS["disks"][:1])] == ["not ok"]
    assert [check[2] for check in found("a disk of 1.9 TB", {"disks": [(1.9, "Example")]}, disks=FACTS["disks"][:1])] == ["ok"]


@pytest.mark.parametrize("smart, words, verdict", [
    ({**GOOD, "passed": False}, "FAILED, 0 media errors, 3 hours on", "not ok"),
    ({**GOOD, "media_errors": 2}, "passed, 2 media errors, 3 hours on", "not ok"),
    ({**GOOD, "hours": 51}, "passed, 0 media errors, 51 hours on", "not ok"),
    ({**GOOD, "hours": 50}, "passed, 0 media errors, 50 hours on", "ok"),
    ({"passed": True, "hours": None, "media_errors": None}, "passed, media errors not said, hours not said", "ok"),
    ({"passed": None, "hours": 3, "media_errors": 0}, "its verdict not said, 0 media errors, 3 hours on", "to note"),
    (None, "not looked at: smartctl is not here, or cannot read this disk", "to note")])
def test_a_disk_s_health(smart, words, verdict):
    checks = found("the health of nvme0n1", disks=[{**FACTS["disks"][0], "smart": smart}])
    assert checks == [("passed, no media errors, at most 50 hours on", words, verdict)]


def test_hours_count_only_when_a_most_is_given():
    disks = [{**FACTS["disks"][0], "smart": {**GOOD, "hours": 9000}}]
    assert found("the health of nvme0n1", {"disks": []}, disks=disks) == [
        ("passed, no media errors", "passed, 0 media errors, 9000 hours on", "ok")]


def test_no_links_and_no_radios():
    assert found("the network links", links=[("lo", "UNKNOWN", ["127.0.0.1/8"])]) + found("the radios", radios=[]) == [
        ("", "none seen", "to note"), ("", "none seen", "to note")]


# Found reading the first version (19 December 2026)

def test_of_two_cards_the_first_is_still_judged():
    two = card(power=300.0) + card()
    assert found("the card's power limit", card=two) + found("the card's driver", card=two) == [
        ("600 W", "300 W", "not ok"), ("595", "595.112.07", "ok")]
    assert found("the driver's CUDA", card=two) == [("at least 13.2", "13.2", "ok")]


def test_a_cuda_that_is_no_version_is_not_ok():
    assert found("the driver's CUDA", cuda="13") == [("at least 13.2", "13", "not ok")]


def test_a_little_too_little_is_too_little_though_it_is_shown_rounded():
    assert found("the memory", memory=int(249.96 * 1024 ** 2)) == [("at least 250 GiB", "250.0 GiB", "not ok")]
    assert found("the card's memory", card=card(memory=97279)) == [("at least 95 GiB", "95.0 GiB", "not ok")]


def test_a_disk_whose_size_is_not_said_is_no_expected_disk():
    disks = [{**FACTS["disks"][0], "size": None}]
    assert found("another disk", disks=disks) == [("", "nvme0n1, size not said, Example SSD 9 2TB", "to note")]
    assert [check[2] for check in found("a disk of 2 TB", disks=disks)] == ["not ok"]
