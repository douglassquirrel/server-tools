"""Tier 1: how long the machine has been up, read from /proc/uptime (Miao task 87a; PLAN.md, "card: a record of what is
loaded that does not outlive the machine"). card uses it to tell that a service its record says was loaded before the last
boot cannot be running now. The file's first number is the seconds since boot."""
import pytest

from servertools import cardstate


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_machine_uptime_is_the_first_number_of_the_file(tmp_path):
    path = tmp_path / "uptime"
    path.write_text("12345.67 90123.45\n", encoding="utf-8")
    assert cardstate.machine_uptime(path) == 12345.67


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("text", ["", "\n", "up\n", "-5.0 1.0\n", "nan 1.0\n", "inf 1.0\n"])
def test_machine_uptime_is_none_when_the_file_says_nothing_usable(tmp_path, text):
    path = tmp_path / "uptime"
    path.write_text(text, encoding="utf-8")
    assert cardstate.machine_uptime(path) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_machine_uptime_is_none_when_the_file_is_missing(tmp_path):
    assert cardstate.machine_uptime(tmp_path / "no such file") is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_machine_uptime_is_none_when_the_file_cannot_be_decoded(tmp_path):
    path = tmp_path / "uptime"
    path.write_bytes(b"\xff\xfe\x00 1.0\n")
    assert cardstate.machine_uptime(path) is None
