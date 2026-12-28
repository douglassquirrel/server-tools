"""Tier 2: after-job started as a program, as a user starts it (a few tests; the rest call main)."""
import os
import signal
import subprocess
import time

import pytest
from conftest import COSTING, STUBS, ended_job, other_job

AFTER_JOB = str(STUBS.parent.parent / "after-job")


def test_help_names_every_way_of_waiting_and_every_exit_code(tmp_path):
    done = subprocess.run([AFTER_JOB, "--help"], cwd=tmp_path, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0
    for word in ("--card-job", "--tmux", "--copy", "--stop", "--dry-run", "servers.conf"):
        assert word in done.stdout
    for code in (*range(120, 128), 130):
        assert f"{code} " in done.stdout, f"--help does not name exit code {code}"


def test_runs_as_a_program_from_the_project_folder(site):
    site.card_state(ended=[ended_job(7)])
    done = subprocess.run([AFTER_JOB, "gex", "--card-job", "7"], cwd=site.project,
                          capture_output=True, text=True, check=False, timeout=60)
    assert done.returncode == 0
    assert done.stdout.splitlines()[-1].endswith(
        "gex: done: job 7 ended as expected; nothing stopped (no --stop).")


def test_ctrl_c_to_the_program_stops_nothing_and_is_exit_130(site, stand_in_process):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")])
    program = subprocess.Popen([AFTER_JOB, "gex", "--card-job", "7", "--stop"], cwd=site.project,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    log_folder = site.project / "server log"
    for _ in range(500):
        logs = list(log_folder.glob("*.log")) if log_folder.exists() else []
        if logs and len(site.ssh_calls()) >= 1:
            break
        time.sleep(0.01)
    time.sleep(0.2)
    program.send_signal(signal.SIGINT)
    out, _err = program.communicate(timeout=30)
    assert program.returncode == 130
    assert out.splitlines()[-1].endswith("gex: not stopped: interrupted." + COSTING)
    assert not site.stopped.exists()


def test_a_screen_that_is_gone_changes_neither_the_stop_nor_the_exit_code(site, monkeypatch, _no_groups):
    monkeypatch.setenv("AFTER_TEST_CGROUPS", str(_no_groups))
    site.card_state(ended=[ended_job(7)])
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        done = subprocess.run([AFTER_JOB, "gex", "--card-job", "7", "--stop"], cwd=site.project,
                              stdout=write_end, stderr=subprocess.PIPE, text=True, check=False, timeout=60)
    finally:
        os.close(write_end)
    assert site.stopped.exists()
    assert (done.returncode, done.stderr) == (0, "")
    log = next((site.project / "server log").glob("*.log")).read_text(encoding="utf-8")
    assert log.splitlines()[-1].endswith("gex: stopped gex after job 7.")


waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


def waiting(site, job, *under):
    """after-job as a program, once it waits for this job."""
    site.card_state([job])
    program = subprocess.Popen([*under, AFTER_JOB, "gex", "--card-job", "7", "--stop"], cwd=site.project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    log_folder = site.project / "server log"
    for _ in range(1000):
        if log_folder.exists() and any(log_folder.glob("*.log")) and site.ssh_calls():
            break
        time.sleep(0.01)
    time.sleep(0.2)
    return program


@waits
@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_a_kill_or_a_closed_window_is_said_as_ctrl_c_is_on_the_screen_and_in_the_log(site, stand_in_process, number):
    program = waiting(site, other_job(7, stand_in_process))
    program.send_signal(number)
    out, err = program.communicate(timeout=30)
    assert (program.returncode, err) == (130, "")
    assert out.splitlines()[-1].endswith("gex: not stopped: interrupted." + COSTING)
    assert next((site.project / "server log").glob("*.log")).read_text(encoding="utf-8").splitlines()[-1].endswith("gex: not stopped: interrupted." + COSTING)
    assert not site.stopped.exists()


@waits
def test_under_nohup_a_closed_window_is_not_heard_and_a_kill_is(site, stand_in_process):
    program = waiting(site, other_job(7, stand_in_process), "sh", "-c", 'trap "" HUP; exec "$@"', "sh")
    program.send_signal(signal.SIGHUP)
    time.sleep(0.3)
    assert program.poll() is None
    program.send_signal(signal.SIGTERM)
    program.communicate(timeout=30)
    assert program.returncode == 130
