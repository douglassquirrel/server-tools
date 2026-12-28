"""Tier 2: after-job waits for a card job, copies its results, and refuses before connecting."""
import os
import stat

import pytest
from conftest import COSTING, START, end, ended_job, no_line, other_job

from servertools import afterjob, copyhome, servers


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def last_line(capsys):
    return capsys.readouterr().out.splitlines()[-1]


def test_waits_for_the_card_job_to_end_then_copies_and_stops_nothing_without_stop(
        clock, site, stand_in_process, capsys):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")])

    def job_ends():
        end(stand_in_process)
        site.card_state(ended=[ended_job(7)])

    clock.at(180, job_ends)
    code = after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home))
    assert code == 0
    assert clock.now() == START + 180
    assert (site.home / "results it's" / "sub" / "b.txt").read_text(encoding="utf-8") == "beta beta\n"
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "08:00:00Z gex: waiting for card job 7."
    assert out[1] == "08:03:00Z gex: job 7 ended with exit 0."
    assert out[2] == (f"08:03:00Z gex: copied {site.results} to {site.home}: "
                      "3 files came, 20 bytes.")
    assert out[-1] == "08:03:00Z gex: done: job 7 ended as expected; nothing stopped (no --stop)."
    assert not site.stopped.exists()


def test_does_not_wait_for_a_job_that_has_already_ended(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7") == 0
    assert clock.now() == START


def test_every_ssh_call_goes_to_the_listed_server_with_its_known_hosts_and_key(clock, site):
    site.card_state(ended=[ended_job(7)])
    after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home))
    [card_call, copy_call] = site.ssh_calls()
    settings = afterjob.read_settings(site.settings)
    assert card_call[:-1] == afterjob.ssh_argv(settings, settings["servers"]["gex"], "")[1:-1]
    # The copy's ssh is rsync's -e: copyhome's options, naming links to the same key and known_hosts.
    folder = os.path.dirname(copy_call[copy_call.index("-i") + 1])
    assert copy_call[:-2] == copyhome.ssh_command(folder, {"port": 22}).split(" ")[1:]
    assert copy_call[-2] == "root@203.0.113.7"
    assert " -- /usr/bin/rsync " in copy_call[-1]          # after the question for a private drive (drivemarks.py)


def test_leaves_out_what_is_excluded(clock, site):
    site.card_state(ended=[ended_job(7)])
    after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
          "--exclude", "*.safetensors")
    copied = sorted(p.name for p in (site.home / "results it's").rglob("*") if p.is_file())
    assert copied == ["a.txt", "b.txt"]


def test_asks_again_after_a_lost_connection(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    site.ssh_fails.write_text("2\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:5] == [
        "08:00:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:01:00Z gex: no connection (ssh exit 255); asking again in 1m.",
        "08:02:00Z gex: connected after 2m without a connection.",
        "08:02:00Z gex: waiting for card job 7.",
        "08:02:00Z gex: job 7 ended with exit 0.",
    ]


def test_gives_up_with_no_connection_for_the_give_up_time_and_stops_nothing(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    site.ssh_fails.write_text("1000\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--give-up", "10m", "--stop") == 123
    assert last_line(capsys) == (
        "08:10:00Z gex: not stopped: no connection for 10m, so after-job gave up. The server may "
        "still be running, and costing: stop it by hand.")
    assert not site.stopped.exists()


def test_a_job_that_did_not_end_as_expected_is_still_copied_but_is_exit_124(clock, site, capsys):
    site.card_state(ended=[ended_job(7, code=1)])
    code = after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home))
    assert code == 124
    assert (site.home / "results it's" / "a.txt").exists()
    assert last_line(capsys) == "08:00:00Z gex: not stopped: job 7 ended with exit 1, not 0." + COSTING


def test_expect_exit_names_the_exit_code_that_counts_as_ended_well(clock, site):
    site.card_state(ended=[ended_job(7, code=3)])
    assert after(clock, "gex", "--card-job", "7", "--expect-exit", "3") == 0


def test_a_job_stopped_at_its_limit_did_not_end_as_expected(clock, site, capsys):
    site.card_state(ended=[ended_job(7, how="stopped at limit", code=143)])
    assert after(clock, "gex", "--card-job", "7") == 124
    assert last_line(capsys) == (
        "08:00:00Z gex: not stopped: job 7 did not end by itself: stopped at limit." + COSTING)


def test_a_job_card_does_not_know_is_exit_124(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "99") == 124
    assert last_line(capsys) == "08:00:00Z gex: not stopped: card on gex does not know job 99." + COSTING


def test_a_copy_that_fails_is_exit_125(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    missing = site.server / "nothing here"
    assert after(clock, "gex", "--card-job", "7", "--copy", str(missing), str(site.home)) == 125
    line = last_line(capsys)
    assert line.startswith(f"08:00:00Z gex: not stopped: the copy of {missing} from gex is not complete (rsync exit "
                           "23): ")
    assert line.endswith("; run it again to carry on." + COSTING)


def test_keeps_a_log_of_every_step_in_the_project_log_folder(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    after(clock, "gex", "--card-job", "7")
    log_folder = site.project / "server log"
    log = log_folder / "after-job-2027-01-15.log"
    assert log.read_text(encoding="utf-8") == capsys.readouterr().out.replace(
        "08:00:00Z", "2027-01-15T08:00:00Z")
    assert stat.S_IMODE(log_folder.stat().st_mode) == 0o700
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_refuses_a_server_not_in_the_settings_before_connecting(clock, site, capsys):
    assert after(clock, "gpu", "--card-job", "7") == 121
    assert capsys.readouterr().err == (
        "after-job: there is no server 'gpu' in the settings file: it has gex\n")
    assert site.ssh_calls() == []


def test_refuses_a_server_missing_from_known_hosts_before_connecting(clock, site):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAA\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7") == 121
    assert site.ssh_calls() == []


def test_refuses_a_card_job_when_the_server_has_no_card_command(clock, site, capsys):
    site.write_settings(card=False)
    assert after(clock, "gex", "--card-job", "7") == 120
    assert capsys.readouterr().err == no_line("after-job", site.settings, "card")
    assert site.ssh_calls() == []


def test_takes_the_settings_file_named(clock, site, tmp_path):
    site.card_state(ended=[ended_job(7)])
    moved = tmp_path / "other.conf"
    site.settings.rename(moved)
    assert after(clock, "gex", "--card-job", "7") == 120
    for name in ("keys", "known_hosts"):
        (site.project / name).rename(tmp_path / name)
    assert after(clock, "--settings", str(moved), "gex", "--card-job", "7") == 0


def test_refuses_both_ways_of_waiting_or_neither(clock, site, capsys):
    assert after(clock, "gex") == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "after-job: say what to wait for: --card-job N, or --tmux SESSION --log PATH --marker TEXT")
    assert after(clock, "gex", "--card-job", "7", "--tmux", "night", "--log", "x", "--marker",
                 "y") == 2
    assert after(clock, "gex", "--tmux", "night") == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "after-job: --tmux needs --log PATH and --marker TEXT too")


def test_refuses_a_bad_give_up_time(clock, site, capsys):
    assert after(clock, "gex", "--card-job", "7", "--give-up", "soon") == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "after-job: --give-up: 'soon' is not a duration: give a number and s, m or h, such as "
        "90s, 45m or 2h")


def test_takes_the_settings_file_from_server_tools_settings(clock, site, tmp_path, monkeypatch):
    site.card_state(ended=[ended_job(7)])
    shared = tmp_path / "servers"
    shared.mkdir()
    for name in ("servers.conf", "keys", "known_hosts"):
        (site.project / name).rename(shared / name)
    monkeypatch.setenv("SERVER_TOOLS_SETTINGS", str(shared / "servers.conf"))
    assert after(clock, "gex", "--card-job", "7") == 0
    assert (shared / "server log").is_dir()


def test_settings_named_on_the_command_line_win_over_server_tools_settings(clock, site,
                                                                           monkeypatch):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setenv("SERVER_TOOLS_SETTINGS", "/nowhere/servers.conf")
    assert after(clock, "--settings", str(site.settings), "gex", "--card-job", "7") == 0


# Several jobs at once on the card, by consent (gardener's Request 41): the job waited for need not be the first of them



def test_waits_for_a_job_that_runs_beside_another_copies_and_leaves_the_server_to_the_other(clock, site, stand_in_process, capsys):
    first = other_job(4, stand_in_process)
    site.card_state([first, other_job(5, stand_in_process, who="bench")])
    clock.at(180, lambda: site.card_state([first], ended=[ended_job(5)]))
    code = after(clock, "gex", "--card-job", "5", "--copy", str(site.results), str(site.home), "--stop")
    out = capsys.readouterr().out.splitlines()
    assert out[:2] == ["08:00:00Z gex: waiting for card job 5.", "08:03:00Z gex: job 5 ended with exit 0."]
    assert out[-1] == "08:03:00Z gex: not stopped: card on gex has job 4 (film) running." + COSTING
    assert code == 126 and (site.home / "results it's").is_dir() and not site.stopped.exists()


def test_questions_that_are_never_answered_count_whole_towards_the_give_up_time(clock, site, monkeypatch, capsys):
    """Each takes its five minutes and one of waiting: two of the six counted, and an hour was three."""
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setattr(servers, "run_ssh", lambda *_args, **_more: clock.sleep(afterjob.ASK_LIMIT))
    begun = clock.now()
    assert after(clock, "gex", "--card-job", "7", "--give-up", "1h", "--stop") == 123
    assert 3600 <= clock.now() - begun <= 3600 + 360


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_whose_answers_always_take_too_long_is_not_asked_for_ever(clock, site, monkeypatch, capsys):
    """An answer is stale after a minute, and all is asked again: with no end, and nothing said, where each takes half a minute."""
    site.card_state(ended=[ended_job(7)])
    ask = afterjob.Run.ask
    monkeypatch.setattr(afterjob.Run, "ask", lambda run, words, **more: (clock.sleep(30), ask(run, words, **more))[1])
    clock.at(7200, lambda: pytest.fail("it asks for ever"))
    begun = clock.now()
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1].endswith("gex: not stopped: gex takes so long to answer that who uses it cannot be told of one moment." + COSTING)
    assert [line for line in lines if line.endswith("gex: the answers of gex took 1m: asking again, for 10m.")] and len(lines) < 6
    assert 600 <= clock.now() - begun <= 900 and not site.stopped.exists()
