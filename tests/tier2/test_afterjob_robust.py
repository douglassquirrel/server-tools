"""Tier 2: after-job across a lost network and a sleeping Mac (local-llm-trial's request of 7 December)."""
import os
import time

import pytest
from conftest import START, end, ended_job, other_job

from servertools import afterjob


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def lines(capsys):
    return capsys.readouterr().out.splitlines()


def running_job(site, stand_in_process):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")])


def job_ends(site, stand_in_process):
    end(stand_in_process)
    site.card_state(ended=[ended_job(7)])


def test_a_short_sleep_does_not_count_towards_giving_up(clock, site, stand_in_process, capsys):
    running_job(site, stand_in_process)

    def sleep_half_an_hour():
        clock.time += 30 * 60
        site.ssh_fails.write_text("1\n", encoding="utf-8")
        job_ends(site, stand_in_process)

    clock.at(120, sleep_half_an_hour)
    assert after(clock, "gex", "--card-job", "7", "--give-up", "10m") == 0
    assert lines(capsys)[1:] == [
        "08:32:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:33:00Z gex: connected after 3m without a connection.",
        "08:33:00Z gex: job 7 ended with exit 0.",
        "08:33:00Z gex: done: job 7 ended as expected; nothing stopped (no --stop).",
    ]


def test_a_sleep_longer_than_give_up_does_not_make_it_give_up_on_waking(clock, site,
                                                                        stand_in_process, capsys):
    running_job(site, stand_in_process)

    def sleep_five_hours():
        clock.time += 5 * 3600
        site.ssh_fails.write_text("2\n", encoding="utf-8")
        job_ends(site, stand_in_process)

    clock.at(120, sleep_five_hours)
    assert after(clock, "gex", "--card-job", "7", "--give-up", "1h") == 0
    assert "gave up" not in "\n".join(lines(capsys))


def test_the_job_ending_while_the_link_is_down_is_seen_when_it_returns(clock, site,
                                                                       stand_in_process, capsys):
    running_job(site, stand_in_process)

    def link_goes_and_job_ends():
        site.ssh_fails.write_text("3\n", encoding="utf-8")
        job_ends(site, stand_in_process)

    clock.at(60, link_goes_and_job_ends)
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
                 "--stop") == 0
    out = lines(capsys)
    assert "08:04:00Z gex: connected after 4m without a connection." in out
    assert out[-1] == "08:04:00Z gex: stopped gex after job 7."
    assert (site.home / "results it's" / "a.txt").exists()


@pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")
def test_a_copy_cut_off_by_a_lost_connection_is_done_again_and_only_then_the_server_stopped(
        clock, site, monkeypatch, capsys):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "/usr/bin/rsync")
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
                 "--stop") == 0
    copied = site.home / "results it's"
    assert (copied / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    assert (copied / "sub" / "b.txt").read_text(encoding="utf-8") == "beta beta\n"
    out = lines(capsys)
    assert out[2:5] == [
        "08:00:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:01:00Z gex: connected after 1m without a connection.",
        f"08:01:00Z gex: copied {site.results} to {site.home}: 3 files came, 20 bytes.",
    ]
    assert out[-1] == "08:01:00Z gex: stopped gex after job 7."


def test_a_link_lost_just_before_the_stop_is_asked_again_before_stopping(clock, site, monkeypatch,
                                                                         capsys):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "who")
    site.ssh_fails.write_text("2\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--stop") == 0
    out = lines(capsys)
    assert out[-7:] == [
        "08:00:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:01:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:02:00Z gex: connected after 2m without a connection.",
        "08:02:00Z gex: safe to stop: card is idle and nobody is logged in.",
        "08:02:00Z gex: stop: stopping the server",
        "08:02:00Z gex: state: stopped",
        "08:02:00Z gex: stopped gex after job 7.",
    ]
    assert site.stopped.exists()


def test_says_each_hour_that_it_is_still_waiting(clock, site, stand_in_process, capsys,
                                                 monkeypatch):
    monkeypatch.setattr(afterjob, "POLL", 600.0)
    running_job(site, stand_in_process)
    clock.at(2 * 3600 + 600, lambda: job_ends(site, stand_in_process))
    assert after(clock, "gex", "--card-job", "7") == 0
    out = lines(capsys)
    assert out[:4] == [
        "08:00:00Z gex: waiting for card job 7.",
        "09:00:00Z gex: still waiting for card job 7, which is running (1h so far).",
        "10:00:00Z gex: still waiting for card job 7, which is running (2h so far).",
        "10:10:00Z gex: job 7 ended with exit 0.",
    ]


def test_says_each_hour_that_it_is_still_waiting_for_a_tmux_session(clock, site, capsys, monkeypatch):
    monkeypatch.setattr(afterjob, "POLL", 600.0)
    (site.tmux / "night").write_text("", encoding="utf-8")
    (site.server / "night.log").write_text("DONE\n", encoding="utf-8")
    clock.at(3600 + 60, lambda: (site.tmux / "night").unlink())
    assert after(clock, "gex", "--tmux", "night", "--log", str(site.server / "night.log"),
                 "--marker", "DONE") == 0
    assert lines(capsys)[1] == (
        "09:00:00Z gex: still waiting for tmux session night, which is running (1h so far).")


def test_keeps_the_mac_from_idle_sleep_while_it_runs(clock, site):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7") == 0
    for _ in range(200):  # the stand-in runs in the background, as caffeinate does
        if site.caffeinate.exists() and site.caffeinate.read_text(encoding="utf-8").endswith("\n"):
            break
        time.sleep(0.01)
    assert site.caffeinate.read_text(encoding="utf-8").splitlines() == ["-i", "-w", str(os.getpid())]


def test_a_dry_run_does_not_keep_the_mac_awake(clock, site):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--dry-run") == 0
    assert not site.caffeinate.exists()


def test_runs_where_there_is_no_caffeinate(clock, site, monkeypatch):
    monkeypatch.setattr(afterjob, "KEEP_AWAKE", "no-such-caffeinate")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7") == 0


def test_a_card_too_old_for_status_json_says_so(clock, site, capsys):
    text = site.settings.read_text(encoding="utf-8").splitlines()
    text = [line for line in text if not line.startswith("card = ")]
    text.append("card = sh -c 'echo \"card: error: unrecognized arguments: --json\" >&2; exit 2' card")
    site.settings.write_text("\n".join(text) + "\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7") == 124
    assert lines(capsys)[-1] == (
        "08:00:00Z gex: not stopped: card on gex is too old for after-job (it has no status "
        "--json): bring it up to date on the server (server-tools 3959c15 or later).")


assert START
