"""Tier 1: the loads of server-setup accept's burn-in and the checks after it (Settled 147; PLAN.md "server-setup accept --burn-in"): what is
started, that all of it is stopped, and how a disk's health before and after is judged."""
import os
import sys
import time

import pytest

WELL = {"passed": True, "hours": 3, "media_errors": 4}


def loads():
    from servertools import serverburnload
    return serverburnload


def burnin():
    from servertools import serverburnin
    return serverburnin


def wait_until(true, seconds=10):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


def test_a_load_s_children_are_stopped_before_it_counts_as_stopped(tmp_path):
    """The shell dies at once; the program it started takes a moment to let go, and must be waited for."""
    child = tmp_path / "child.py"
    child.write_text("import os, pathlib, signal, sys, time\n"
                     "here = pathlib.Path(sys.argv[1])\n"
                     "def stop(*_):\n    time.sleep(0.3)\n    (here / 'let go').touch()\n    os._exit(0)\n"
                     "signal.signal(signal.SIGTERM, stop)\n(here / 'ready').touch()\ntime.sleep(60)\n", encoding="utf-8")
    load = loads().Card(f"'{sys.executable}' '{child}' '{tmp_path}' & wait", 60)
    load.start()
    assert wait_until((tmp_path / "ready").exists)
    load.stop()
    assert (tmp_path / "let go").exists()


def test_a_child_that_will_not_stop_is_killed(tmp_path, monkeypatch):
    monkeypatch.setattr(loads(), "STOP_WAIT", 0.2)
    load = loads().Card(f"trap '' TERM; echo $$ > '{tmp_path}/pid'; while :; do sleep 0.05; done", 60)
    load.start()
    assert wait_until(lambda: (tmp_path / "pid").exists() and (tmp_path / "pid").read_text(encoding="utf-8").strip())
    number = int((tmp_path / "pid").read_text(encoding="utf-8"))
    load.stop()
    with pytest.raises(ProcessLookupError):
        os.kill(number, 0)


def test_a_colon_in_a_folder_s_name_does_not_part_fio_s_file_name():
    """fio takes a:b as two files; a colon in a name is written with a backslash."""
    load = loads().Disk(("fio", None), "/mnt/a:b/server-tools-burn-in", 60, 1024 ** 2)
    assert "--filename=/mnt/a\\:b/server-tools-burn-in" in load.argv


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("only_read", [False, True])
def test_fio_works_in_the_process_that_is_waited_for(only_read):
    """Without --thread its worker is a process in a session of its own: where the disk hangs, nobody would see that it does not end."""
    assert "--thread" in loads().Disk(("fio", None), "/dev/nvme1n1", 60, 1024 ** 2, only_read=only_read).argv


def test_each_pass_on_a_whole_disk_takes_the_next_stretch_and_goes_round():
    size = 1024 ** 2
    load = loads().Disk(("fio", None), "/dev/nvme1n1", 60, size, whole=2 * size + 7)
    offsets = []
    for load.passes in range(3):
        offsets += [arg for arg in load.pass_argv() if arg.startswith("--offset=")]
    assert offsets == ["--offset=0", f"--offset={size}", "--offset=0"]


@pytest.mark.parametrize("free, size", [(10 * 1000 ** 4, 100 * 1000 ** 3 // 1024 ** 2 * 1024 ** 2), (10 * 1024 ** 2, 5 * 1024 ** 2), (1024 ** 2, 0)])
def test_a_scratch_file_takes_at_most_half_the_room(free, size):
    assert loads().scratch_size("/x", free) == size


@pytest.mark.parametrize("before, after, found, verdict", [
    (WELL, WELL, "passed, no new media errors", "ok"), (WELL, {**WELL, "media_errors": 5}, "passed, 1 new media error", "not ok"),
    (WELL, {**WELL, "passed": False}, "FAILED, no new media errors", "not ok"), (WELL, None, "it no longer answers smartctl", "not ok"),
    (None, None, "not looked at: smartctl says nothing of it", "to note"), (WELL, {**WELL, "passed": None}, "not said by smartctl", "to note"),
    (WELL, {**WELL, "media_errors": None}, "passed, its media errors not said", "ok"),
    (None, {**WELL, "passed": False}, "FAILED, its media errors not said", "not ok")])
def test_a_disk_s_health_before_and_after(before, after, found, verdict):
    [check] = burnin().health_checks({"nvme0n1": before}, {"nvme0n1": after})
    assert (check.looked, check.found, check.verdict) == ("the health of nvme0n1 afterwards", found, verdict)


def test_no_disk_to_look_at_is_noted_not_passed():
    [check] = burnin().health_checks({}, {})
    assert (check.found, check.verdict) == ("not looked at: lsblk names no disk", "to note")
