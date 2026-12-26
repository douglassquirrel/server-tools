"""Tier 1: what accept's burn-in reads while it runs (Settled 147; PLAN.md "server-setup accept --burn-in"): memory, temperatures, the card, and a
disk's health from smartctl's JSON. The files are invented, in the shape of Linux's /proc and /sys."""
import json

import pytest


def sensors():
    from servertools import serversensors
    return serversensors


def hwmon(root, number, name, *values):
    folder = root / "sys/class/hwmon" / f"hwmon{number}"
    folder.mkdir(parents=True)
    (folder / "name").write_text(f"{name}\n", encoding="utf-8")
    for index, value in enumerate(values, 1):
        (folder / f"temp{index}_input").write_text(f"{value}\n", encoding="utf-8")


def test_the_memory_available_in_mib(tmp_path):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/meminfo").write_text("MemTotal:  4194304 kB\nMemAvailable:  2097152 kB\n", encoding="utf-8")
    assert sensors().available(tmp_path) == 2048


def test_memory_not_said_is_none(tmp_path):
    assert sensors().available(tmp_path) is None


def test_the_hottest_of_each_kind(tmp_path):
    hwmon(tmp_path, 0, "k10temp", 61250, 72000)
    hwmon(tmp_path, 1, "nvme", 41850)
    hwmon(tmp_path, 2, "nvme", 44850, "broken")
    hwmon(tmp_path, 3, "fans")
    assert sensors().temperatures(tmp_path) == {"k10temp": 72, "nvme": 45}


def test_no_sensors_are_none(tmp_path):
    assert sensors().temperatures(tmp_path) == {}


@pytest.mark.parametrize("text, found", [
    ("588.12, 71, 600.00, 14\n", {"power": 588.12, "temperature": 71, "limit": 600.0, "left": 14}),
    ("588.12, 88, 600.00, -3\n", {"power": 588.12, "temperature": 88, "limit": 600.0, "left": -3}),
    ("[N/A], 71, [N/A], [N/A]\n", {"power": None, "temperature": 71, "limit": None, "left": None}), ("", None),
    ("No devices were found\n", None)])
def test_the_card(text, found):
    assert sensors().read_card(text) == found


@pytest.mark.parametrize("text, found", [
    (json.dumps({"smart_status": {"passed": True}, "nvme_smart_health_information_log": {"media_errors": 0},
                 "power_on_time": {"hours": 3}}), {"passed": True, "hours": 3, "media_errors": 0}),
    ('{"smart_status": {"passed": false}}', {"passed": False, "hours": None, "media_errors": None}),
    ('{"smartctl": {"exit_status": 1}}', None), ("", None), ("not JSON", None), ("[1]", None)])
def test_a_disk_s_health(text, found):
    assert sensors().read_smart(text) == found


not_built = pytest.mark.xfail(strict=True, reason="waiting for the code")


@not_built
@pytest.mark.parametrize("text, amount", [("MemTotal: 9 kB\nDirty:  2048 kB\nWriteback:  1024 kB\nWritebackTmp:  512 kB\n", 3072 * 1024), ("Dirty: 0 kB\nWriteback: 0 kB\n", 0),
                                          ("Dirty: 2048 kB\n", None), ("MemTotal: 9 kB\n", None)])
def test_what_waits_in_memory_to_be_written_in_bytes(tmp_path, text, amount):
    """Dirty is what no disk was given yet, Writeback what one is taking: only both together are all."""
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/meminfo").write_text(text, encoding="utf-8")
    assert sensors().unwritten(tmp_path) == amount


@not_built
def test_what_waits_is_none_where_the_machine_does_not_say(tmp_path):
    assert sensors().unwritten(tmp_path) is None
