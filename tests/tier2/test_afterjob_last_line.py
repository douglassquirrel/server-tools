"""Tier 2: after-job always ends with its last line, and every end that is not a stop says that the server may still be running, and costing."""
import errno
import json
import shlex
import subprocess
import sys

import pytest
from conftest import ended_job, other_job, set_setting

from servertools import afterjob, copyhome

COSTING = " The server may still be running, and costing."
FULL = "No space left on device"


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def said(capsys):
    return capsys.readouterr().out.splitlines()


def raises(error):
    """A function that ends in this error, whatever it is given."""
    def ends(*_args, **_more):
        raise error
    return ends


# --- every end that is not a stop

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


@waiting
@pytest.mark.parametrize("stop", [[], ["--stop"]])
def test_a_job_that_failed_leaves_the_server_running_and_the_last_line_says_so(clock, site, capsys, stop):
    site.card_state(ended=[ended_job(7, code=1)])
    assert after(clock, "gex", "--card-job", "7", *stop) == 124
    assert said(capsys)[-1] == f"08:00:00Z gex: not stopped: job 7 ended with exit 1, not 0.{COSTING}"


@waiting
def test_a_stop_that_would_not_be_safe_says_that_the_server_costs(clock, site, capsys, stand_in_process):
    site.card_state([other_job(8, stand_in_process, who="film")], ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert said(capsys)[-1] == f"08:00:00Z gex: not stopped: card on gex has job 8 (film) running.{COSTING}"


@waiting
def test_a_stop_command_that_failed_says_that_the_server_costs(clock, site, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "3")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 127
    assert said(capsys)[-1] == f"08:00:00Z gex: the stop command failed (exit 3).{COSTING}"


def test_a_run_that_was_not_to_stop_the_server_and_went_well_ends_as_before(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7") == 0
    assert said(capsys)[-1] == "08:00:00Z gex: done: job 7 ended as expected; nothing stopped (no --stop)."


# --- the copy's folder

@waiting
def test_a_folder_for_the_copy_that_cannot_be_made_is_said(clock, site, capsys, tmp_path):
    volumes = tmp_path / "Volumes"
    volumes.mkdir(mode=0o555)
    local = volumes / "T7" / "films"
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(local), "--stop") == 125
    assert said(capsys)[-1] == (f"08:00:00Z gex: not stopped: the folder {local} cannot be made on this Mac (Permission denied): "
                                f"if it is on a drive, is the drive in?{COSTING}")
    assert not site.stopped.exists()


@waiting
def test_a_copy_that_cannot_be_begun_is_said(clock, site, capsys, monkeypatch):
    monkeypatch.setattr(copyhome, "bring", raises(OSError(errno.ENOSPC, FULL)))
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home), "--stop") == 125
    assert said(capsys)[-1] == f"08:00:00Z gex: not stopped: {site.results} could not be copied to {site.home} ({FULL}).{COSTING}"


@waiting
def test_a_file_name_that_is_not_utf_8_does_not_end_the_run(clock, site, capsys, monkeypatch, tmp_path):
    rsync = tmp_path / "rsync"
    rsync.write_text("#!/bin/sh\nprintf '>f+++++++ film \\377.mp4\\nNumber of files: 1\\nTotal transferred file size: 5 B\\n'\n", encoding="utf-8")
    rsync.chmod(0o755)
    monkeypatch.setattr(copyhome, "RSYNC", str(rsync))
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home), "--stop") == 0
    assert f"08:00:00Z gex: copied {site.results} to {site.home}: 1 file came, 5 bytes." in said(capsys)
    assert site.stopped.exists()


# --- the log

@waiting
def test_a_log_that_cannot_be_opened_is_said_once_and_the_run_goes_on_to_the_stop(clock, site, capsys):
    (site.project / "server log").write_text("a file stands where the log folder should be\n", encoding="utf-8")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    lines = said(capsys)
    assert lines[:2] == ["08:00:00Z gex: waiting for card job 7.",
                         f"08:00:00Z gex: the log in {site.project / 'server log'} cannot be written (File exists): this run goes on without it."]
    assert len([line for line in lines if "cannot be written" in line]) == 1
    assert lines[-1] == "08:00:00Z gex: stopped gex after job 7." and site.stopped.exists()


@waiting
def test_a_disk_that_is_full_at_the_logs_second_line_does_not_end_the_run(clock, site, capsys, monkeypatch):
    real, written = afterjob.write_lines, []

    def full_at_the_second(descriptor, lines):
        written.append(lines)
        if len(written) == 2:
            raise OSError(errno.ENOSPC, FULL)
        real(descriptor, lines)

    monkeypatch.setattr(afterjob, "write_lines", full_at_the_second)
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    lines = said(capsys)
    assert len([line for line in lines if f"cannot be written ({FULL}): this run goes on without it." in line]) == 1
    assert lines[-1] == "08:00:00Z gex: stopped gex after job 7." and site.stopped.exists()
    assert len(written) == 2, "a log that failed is left alone"


@waiting
def test_a_screen_that_takes_nothing_does_not_end_the_run(clock, site, monkeypatch):
    class Full:
        def write(self, _text):
            raise OSError(errno.ENOSPC, FULL)

        def flush(self):
            raise OSError(errno.ENOSPC, FULL)

    site.card_state(ended=[ended_job(7)])
    with monkeypatch.context() as patched:
        patched.setattr(sys, "stdout", Full())
        code = after(clock, "gex", "--card-job", "7", "--stop")
    assert code == 0 and site.stopped.exists()


# --- answers

@waiting
def test_bytes_that_are_no_utf_8_at_the_end_of_the_jobs_log_do_not_end_the_run(clock, site, capsys):
    log = site.server / "night.log"
    log.write_bytes(b"film \xff\xfe\nDONE\n")
    assert after(clock, "gex", "--tmux", "night", "--log", str(log), "--marker", "DONE", "--stop") == 0
    assert said(capsys)[-1] == "08:00:00Z gex: stopped gex after tmux session night."


@waiting
def test_bytes_that_are_no_utf_8_from_the_stop_command_do_not_end_the_run(clock, site, capsys):
    set_setting(site.settings, "stop", "sh -c 'printf \"stopping \\377\\n\"'")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    assert said(capsys)[-1] == "08:00:00Z gex: stopped gex after job 7."


WELL = {"running": None, "waiting": [], "reservation": None, "ended": [ended_job(7)]}


@waiting
@pytest.mark.parametrize("answer", [
    [],
    {},
    {key: value for key, value in WELL.items() if key != "ended"},
    {key: value for key, value in WELL.items() if key != "waiting"},
    {key: value for key, value in WELL.items() if key != "reservation"},
    dict(WELL, ended=[{"id": 7}]),
    dict(WELL, ended=[{"id": 7, "who": "film", "how": "ended"}]),
    dict(WELL, waiting=[{"number": 9}]),
    dict(WELL, waiting=None),
    dict(WELL, running={"id": 9}),
    dict(WELL, reservation={"who": "film"}),
    dict(WELL, holds=[{"id": 1}]),
])
def test_an_answer_of_cards_in_another_form_is_said(clock, site, capsys, answer):
    set_setting(site.settings, "card", f"sh -c {shlex.quote('printf %s ' + shlex.quote(json.dumps(answer)))} card")
    assert after(clock, "gex", "--card-job", "7", "--stop") == 124
    assert said(capsys)[-1] == (f"08:00:00Z gex: not stopped: card on gex answered in a form that after-job does not know: bring server-tools "
                                f"up to date there and on this Mac.{COSTING}")
    assert not site.stopped.exists()


@waiting
def test_an_ssh_that_cannot_be_started_is_tried_again(clock, site, capsys, ssh_starts):
    ssh_starts(0, fails=2)
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    lines = said(capsys)
    assert lines[:3] == ["08:00:00Z gex: no connection (ssh cannot be started (Resource temporarily unavailable)); asking again in 1m.",
                         "08:01:00Z gex: no connection (ssh cannot be started (Resource temporarily unavailable)); asking again in 1m.",
                         "08:02:00Z gex: connected after 2m without a connection."]
    assert lines[-1] == "08:02:00Z gex: stopped gex after job 7."


@waiting
def test_a_question_that_is_never_answered_counts_as_no_connection(clock, site, capsys, monkeypatch):
    monkeypatch.setattr(afterjob, "ASK_LIMIT", 0.2)
    monkeypatch.setenv("AFTER_TEST_SSH_HANG", "yes")
    assert after(clock, "gex", "--card-job", "7", "--give-up", "1m", "--stop") == 123
    lines = said(capsys)
    assert lines[0].startswith("08:00:00Z gex: no connection (no answer in ")
    assert lines[-1] == ("08:01:00Z gex: not stopped: no connection for 1m, so after-job gave up. The server may still be running, and costing: "
                         "stop it by hand.")


# --- what nobody expected

@waiting
def test_an_error_that_nobody_expected_ends_with_the_last_line_too(clock, site, capsys, monkeypatch):
    monkeypatch.setattr(afterjob, "why_unsafe", raises(RuntimeError("an odd thing")))
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 128
    assert said(capsys)[-1] == f"08:00:00Z gex: not stopped: after-job itself failed (RuntimeError: an odd thing).{COSTING}"


@waiting
@pytest.mark.parametrize(("error", "code", "why"), [
    (RuntimeError("an odd thing"), 128, "after-job itself failed (RuntimeError: an odd thing)"),
    (KeyboardInterrupt(), 130, "interrupted"),
])
def test_once_the_stop_was_asked_for_no_end_says_not_stopped(clock, site, capsys, monkeypatch, error, code, why):
    real = subprocess.run

    def run(argv, *args, **more):
        done = real(argv, *args, **more)
        if argv[0].endswith("stop-server"):
            raise error
        return done

    monkeypatch.setattr(subprocess, "run", run)
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == code
    assert said(capsys)[-1] == f"08:00:00Z gex: the stop command was begun, and it is not known whether gex stops: {why}.{COSTING}"


@waiting
def test_a_mac_that_cannot_be_kept_awake_is_no_reason_to_end(clock, site, capsys, monkeypatch, tmp_path):
    broken = tmp_path / "caffeinate"
    broken.write_text("no program\n", encoding="utf-8")
    broken.chmod(0o755)
    monkeypatch.setattr(afterjob, "KEEP_AWAKE", str(broken))
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    assert said(capsys)[-1] == "08:00:00Z gex: stopped gex after job 7."
