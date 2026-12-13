"""Tier 2: after-job's less common paths: Ctrl-C, a garbled card, one file, a copy cut off."""
import os

import pytest
from conftest import ended_job, other_job

from servertools import afterjob


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def interrupt():
    raise KeyboardInterrupt


def test_ctrl_c_while_waiting_stops_nothing_and_is_exit_130(clock, site, stand_in_process, capsys):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")])
    clock.at(120, interrupt)
    assert after(clock, "gex", "--card-job", "7", "--stop") == 130
    assert capsys.readouterr().out.splitlines()[-1] == "08:02:00Z gex: not stopped: interrupted."
    assert not site.stopped.exists()


def test_a_card_that_does_not_answer_with_json_is_exit_124(clock, site, capsys):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace(
        "card = ", "card = echo "), encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7") == 124
    assert capsys.readouterr().out.splitlines()[-1] == (
        "08:00:00Z gex: not stopped: card on gex did not answer as expected (exit 0).")


@pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")
def test_copies_a_single_file_and_counts_it_as_one(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results / "a.txt"),
                 str(site.home)) == 0
    assert (site.home / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    assert f"copied {site.results / 'a.txt'} to {site.home}: 1 file came, 6 bytes." in (
        capsys.readouterr().out)


@pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")
def test_a_copy_cut_off_by_a_lost_connection_is_tried_again(clock, site, monkeypatch, capsys):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "/usr/bin/rsync")
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home)) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[2] == "08:00:00Z gex: no connection (ssh exit 255); asking again in 1m."
    assert out[3] == "08:01:00Z gex: connected after 1m without a connection."
    assert out[4].startswith("08:01:00Z gex: copied ")


def test_a_dry_run_finds_its_job_among_others_that_have_ended(clock, site, stand_in_process,
                                                             capsys):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")],
                    ended=[ended_job(5), ended_job(6)])
    assert after(clock, "gex", "--card-job", "7", "--dry-run") == 0
    assert capsys.readouterr().out.splitlines()[1] == "dry run: job 7 (local-llm-trial) is running."


def test_a_card_that_fails_is_exit_124(clock, site, capsys):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace(
        "card = ", "card = false "), encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7") == 124
    assert capsys.readouterr().out.splitlines()[-1] == (
        "08:00:00Z gex: not stopped: card on gex did not answer as expected (exit 1).")


def test_help_is_exit_0(clock, capsys):
    assert after(clock, "--help") == 0
    assert "usage: after-job" in capsys.readouterr().out
