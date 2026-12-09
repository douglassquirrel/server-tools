"""Tier 2: a job's short name (card run --name; Settled 47), shown with its number wherever card speaks of it."""
import json
import subprocess

import pytest
from conftest import STUBS, card_main, end, other_job, write_state

CARD = str(STUBS.parent.parent / "card")


def run(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--limit", "1m", *extra, "--", "true")


def named(job, name):
    job["name"] = name
    return job


def test_a_named_job_is_spoken_of_by_its_name_from_queued_to_ended(clock, folder, capsys):
    assert run(clock, folder, "--name", "edit-video test") == 0
    err = capsys.readouterr().err
    assert 'card: job 1 "edit-video test" (film) is queued.\n' in err
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 0
    assert capsys.readouterr().out.startswith('job 1 "edit-video test" (film) ended at 08:00Z with exit 0')


def test_status_shows_the_names_of_the_job_running_and_those_waiting(clock, folder, stand_in_process, capsys):
    write_state(folder, [named(other_job(1, stand_in_process), "scene 3 render"),
                         named(other_job(2, stand_in_process, state="waiting"), "captions")], next_number=3)
    assert card_main(clock, "--dir", str(folder), "status") == 0
    out = capsys.readouterr().out
    assert 'Running: job 1 "scene 3 render" (film) since 07:59Z' in out
    assert '  job 2 "captions" (film), limit 1h' in out


def test_a_job_waiting_behind_a_named_one_says_its_name(clock, folder, stand_in_process, capsys):
    write_state(folder, [named(other_job(1, stand_in_process, who="voices"), "voices pass")], next_number=2)
    clock.at(3, lambda: end(stand_in_process))
    run(clock, folder, "--name", "captions")
    assert 'card: job 2 waits: job 1 "voices pass" (voices) is running, since 07:59Z.' in capsys.readouterr().err


@pytest.mark.parametrize("name", ["", "   ", "x" * 41, "two\nlines", "tab\there"])
def test_refuses_a_name_that_is_not_short_and_on_one_line(clock, folder, capsys, name):
    assert run(clock, folder, "--name", name) == 2
    assert capsys.readouterr().err == ("card: --name: give the job a short name, 1 to 40 characters on one line, "
                                       "such as \"edit-video test\"\n")
    assert not (folder / "state.json").exists()


def test_a_name_of_forty_characters_with_quotes_and_non_ascii_is_taken_as_given(clock, folder, capsys):
    name = "Zoë's \"take 2\" $HOME `id`" + "x" * 15
    assert len(name) == 40
    assert run(clock, folder, "--name", name) == 0
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["ended"][-1]["name"] == name


def test_help_names_the_name(tmp_path):
    done = subprocess.run([CARD, "run", "--help"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert "--name" in done.stdout


def test_stop_says_the_name_of_the_job_it_stops(clock, folder, stand_in_process, capsys):
    write_state(folder, [named(other_job(1, stand_in_process, state="waiting"), "captions")], next_number=2)
    assert card_main(clock, "--dir", str(folder), "stop", "1") == 0
    assert capsys.readouterr().out.startswith('job 1 "captions" (film) taken off at 08:00Z by card stop')




def test_a_job_without_a_name_is_refused_and_nothing_is_queued(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--limit", "1m", "--", "true") == 2
    assert capsys.readouterr().err == ('card: give the job a short name with --name, 1 to 40 characters on one line, '
                                       'such as "edit-video test": card run --who NAME --name TEXT --limit DURATION '
                                       "-- COMMAND\n")
    assert not (folder / "state.json").exists()


def test_a_dry_run_without_a_name_is_refused_too(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--limit", "1m", "--dry-run", "--",
                     "true") == 2
    assert capsys.readouterr().out == ""
