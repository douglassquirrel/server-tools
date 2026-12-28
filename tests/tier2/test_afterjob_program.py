"""Tier 2: after-job started as a program, as a user starts it (a few tests; the rest call main)."""
import os
import shlex
import signal
import subprocess
import threading
import time

import pytest
from conftest import COSTING, STUBS, ended_job, other_job, set_setting

from servertools import afterjob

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


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_a_kill_or_a_closed_window_is_said_as_ctrl_c_is_on_the_screen_and_in_the_log(site, stand_in_process, number):
    program = waiting(site, other_job(7, stand_in_process))
    program.send_signal(number)
    out, err = program.communicate(timeout=30)
    assert (program.returncode, err) == (130, "")
    assert out.splitlines()[-1].endswith("gex: not stopped: interrupted." + COSTING)
    assert next((site.project / "server log").glob("*.log")).read_text(encoding="utf-8").splitlines()[-1].endswith("gex: not stopped: interrupted." + COSTING)
    assert not site.stopped.exists()


def test_under_nohup_a_closed_window_is_not_heard_and_a_kill_is(site, stand_in_process):
    program = waiting(site, other_job(7, stand_in_process), "sh", "-c", 'trap "" HUP; exec "$@"', "sh")
    program.send_signal(signal.SIGHUP)
    time.sleep(0.3)
    assert program.poll() is None
    program.send_signal(signal.SIGTERM)
    program.communicate(timeout=30)
    assert program.returncode == 130


waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


def in_the_stop_command(site, monkeypatch, tmp_path, no_groups, command, *under):
    """after-job as a program, once its stop command (sh's words, with $T a folder of the test's) has written $T/begun; the program and that folder."""
    monkeypatch.setenv("AFTER_TEST_CGROUPS", str(no_groups))
    monkeypatch.setenv("T", str(tmp_path / "told"))
    (tmp_path / "told").mkdir()
    set_setting(site.settings, "stop", "sh -c " + shlex.quote(command))
    site.card_state(ended=[ended_job(7)])
    program = subprocess.Popen([*under, AFTER_JOB, "gex", "--card-job", "7", "--stop"], cwd=site.project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for _ in range(1000):
        if (tmp_path / "told" / "begun").exists():
            break
        time.sleep(0.01)
    return program, tmp_path / "told"


@waits
def test_a_kill_of_after_job_alone_is_handed_on_to_the_stop_command_whose_end_is_waited_for(site, monkeypatch, tmp_path, _no_groups):
    """It was killed a quarter of a second after, in the midst of its own end: ning-server's key stayed in the temporary folder."""
    program, told = in_the_stop_command(site, monkeypatch, tmp_path, _no_groups,
                                        'trap "sleep 1; echo the key is gone; : > \\"$T/let go\\"; exit 130" TERM; : > "$T/begun"; while :; do sleep 0.1; done')
    program.send_signal(signal.SIGTERM)
    out, err = program.communicate(timeout=30)
    assert (program.returncode, err) == (130, "") and (told / "let go").exists()
    assert out.splitlines()[-2].endswith("gex: stop: the key is gone")
    assert out.splitlines()[-1].endswith("gex: the stop command was begun, and it is not known whether gex stops: interrupted." + COSTING)


def test_the_stop_command_too_does_not_hear_a_closed_window_under_nohup(site, monkeypatch, tmp_path, _no_groups):
    program, told = in_the_stop_command(site, monkeypatch, tmp_path, _no_groups, ': > "$T/begun"; kill -HUP $$; : > "$T/lived"', "sh", "-c", 'trap "" HUP; exec "$@"', "sh")
    program.communicate(timeout=30)
    assert program.returncode == 0 and (told / "lived").exists()


@waits
def test_a_stop_command_that_does_not_end_when_asked_is_left_to_itself_after_a_while(site, monkeypatch, tmp_path, clock, capsys):
    monkeypatch.setattr(afterjob, "STOP_MAY_END", 0.3)
    monkeypatch.setenv("T", str(tmp_path))
    set_setting(site.settings, "stop", "sh -c " + shlex.quote('trap "" TERM; : > "$T/begun"; sleep 3; : > "$T/went on"'))
    site.card_state(ended=[ended_job(7)])

    def end():
        while not (tmp_path / "begun").exists():
            time.sleep(0.01)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=end).start()
    begun = time.monotonic()
    assert afterjob.main(["gex", "--card-job", "7", "--stop"], clock=clock) == 130
    assert time.monotonic() - begun < 2.5
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2].endswith("gex: stop: it was asked to end, and has not yet: it goes on by itself.")
    assert lines[-1].endswith("gex: the stop command was begun, and it is not known whether gex stops: interrupted." + COSTING)
    time.sleep(3)
    assert (tmp_path / "went on").exists()
