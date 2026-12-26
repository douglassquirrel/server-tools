"""Tier 1: what server-hours reads out of the server's answer (hoursread.py; the invented record is tests/hours_example.py)."""
import json
import os
import subprocess

import pytest
from hours_example import (
    BOOTS,
    EARLIER,
    FOLDER,
    NOW,
    RUNNING,
    USES,
    answer_text,
    at,
    boots_json,
    example,
    state_json,
    usage_text,
)

from servertools import hoursread


def refusal(text):
    with pytest.raises(hoursread.Unreadable) as raised:
        hoursread.read_answer(text, FOLDER)
    return str(raised.value)


def test_the_whole_answer():
    assert hoursread.read_answer(answer_text(), FOLDER) == example()


def test_the_starts_are_put_in_order():
    assert hoursread.read_answer(answer_text(boots=boots_json(list(reversed(BOOTS)))), FOLDER)["boots"] == BOOTS


def test_no_job_running():
    waiting = dict(RUNNING, state="waiting", started=None)
    assert hoursread.read_answer(answer_text(state=state_json(waiting)), FOLDER)["running"] is None
    assert hoursread.read_answer(answer_text(state=state_json()), FOLDER)["running"] is None


def test_a_running_job_queued_by_an_older_card_has_no_taken():
    old = {key: value for key, value in RUNNING.items() if key != "taken"}
    running = hoursread.read_answer(answer_text(state=state_json(old)), FOLDER)["running"]
    assert "taken" not in running
    assert (running["id"], running["from"], running["to"], running["uses"]) == (5, at("15 07:00"), NOW, [])


def test_a_job_that_ended_between_the_two_reads_is_counted_once():
    ended = dict(USES[0], id=5, who="voices", **{"from": RUNNING["started"], "to": NOW})
    answer = hoursread.read_answer(answer_text(usage=usage_text(*USES, ended)), FOLDER)
    assert answer["running"] is None
    assert answer["uses"][-1] == ended


def test_an_earlier_run_of_the_job_running_now_does_not_hide_it():
    earlier = dict(USES[0], id=5, who="voices")
    assert hoursread.read_answer(answer_text(usage=usage_text(earlier)), FOLDER)["running"] is not None


def test_a_card_that_has_never_run_a_job_has_no_state_and_no_log():
    answer = hoursread.read_answer(answer_text(state="", usage=""), FOLDER)
    assert (answer["uses"], answer["running"], answer["unread"]) == ([], None, 0)


@pytest.mark.parametrize("bad", ['{"kind": "job", "who": "fi', "[]", "7", '{"kind": "job", "who": "film", "id": 9}',
                                 '{"kind": "job", "who": "film", "id": 9, "from": "noon", "to": 5}',
                                 '{"kind": "job", "who": "film", "from": 3, "to": 5}'])
def test_a_line_that_cannot_be_read_is_left_out_and_counted(bad):
    answer = hoursread.read_answer(answer_text(usage=usage_text(USES[0]) + bad + "\n" + usage_text(USES[1])), FOLDER)
    assert (answer["uses"], answer["unread"]) == ([USES[0], USES[1]], 1)


def test_an_answer_cut_short_is_refused():
    whole = answer_text()
    assert refusal(answer_text(end="")) == "its answer is cut short"
    assert refusal(whole[:len(whole) // 2]) == "its answer is cut short"
    assert refusal("") == "its answer is cut short"


def test_no_card_folder_is_refused():
    assert refusal(answer_text(folder="missing", state="", usage="")) == f"it has no folder {FOLDER}, where card's record should be"


def test_a_card_folder_or_log_that_cannot_be_read_is_refused():
    said = f"this user may not read card's record in {FOLDER} there"
    assert refusal(answer_text(folder="closed", state="", usage="")) == said
    assert refusal(answer_text(usage="@@unreadable@@\n")) == said
    assert refusal(answer_text(state="@@unreadable@@")) == said


@pytest.mark.parametrize("boots", ["", "[]", "No journal files were found.", '[{"index": 0}]', '[{"first_entry": "x", "last_entry": 5}]'])
def test_a_journal_that_lists_no_start_is_refused(boots):
    assert refusal(answer_text(boots=boots)) == "its journal lists no start of the machine: may this user read the journal there?"


@pytest.mark.parametrize("state", ["{", "[]", '{"next": 4}'])
def test_a_state_that_cannot_be_read_is_refused(state):
    assert refusal(answer_text(state=state)) == f"card's state in {FOLDER} there cannot be read"


# the spans up

def test_a_short_gap_is_a_restart_and_a_longer_one_a_stop():
    assert hoursread.up_spans(BOOTS, NOW) == ([(at("13 22:00"), at("14 03:00")), (at("14 04:00"), NOW)], [(at("14 03:00"), at("14 04:00"))])


def test_a_gap_of_just_five_minutes_is_a_restart():
    boots = [(0, 1000), (1300, 2000), (2301, 2500)]
    assert hoursread.up_spans(boots, 3000) == ([(0, 2000), (2301, 3000)], [(2000, 2301)])


def test_one_start_lasts_until_now():
    assert hoursread.up_spans([(100, 150)], 900) == ([(100, 900)], [])


def test_the_list_given_is_left_as_it_was():
    boots = list(BOOTS)
    hoursread.up_spans(boots, NOW)
    assert boots == BOOTS


# the question

def test_the_question_names_the_folder_quoted_and_nothing_that_writes():
    asked = hoursread.question("/data/it's a queue")
    assert "'/data/it'\"'\"'s a queue'" in asked
    assert "/data/it's a queue" not in asked
    assert ">" not in asked.replace("2>/dev/null", "")
    assert json.dumps(asked)     # one text, with nothing in it that cannot be sent


@pytest.mark.parametrize("name", ["state.json", "usage.log"])
def test_the_server_s_own_words_about_a_file_it_cannot_read_are_not_passed_on(tmp_path, name):
    (tmp_path / name).mkdir()       # `cat` of a folder fails, as it does without the permission
    done = subprocess.run(["sh", "-c", hoursread.question(str(tmp_path))], capture_output=True, text=True, check=False)
    assert "@@unreadable@@" in done.stdout.splitlines()
    assert done.stderr == ""


# a job left "running" by a crash

def test_a_job_of_an_earlier_start_is_not_running_and_its_end_is_not_known():
    answer = hoursread.read_answer(answer_text(state=state_json(dict(RUNNING, boot=EARLIER))), FOLDER)
    assert answer["running"] is None
    assert answer["unended"] == {"id": 5, "who": "voices", "from": at("15 07:00")}


def test_the_job_running_now_is_found_behind_one_of_an_earlier_start():
    left = dict(RUNNING, id=4, who="film", boot=EARLIER, started=at("14 05:00"))
    answer = hoursread.read_answer(answer_text(state=state_json(left, RUNNING)), FOLDER)
    assert answer["running"]["id"] == 5
    assert answer["unended"] == {"id": 4, "who": "film", "from": at("14 05:00")}


@pytest.mark.parametrize("job, start", [({key: value for key, value in RUNNING.items() if key != "boot"}, None), (dict(RUNNING, boot=None), None), (RUNNING, "")])
def test_with_no_start_to_compare_the_job_is_running_as_card_itself_takes_it(job, start):
    text = answer_text(state=state_json(job)) if start is None else answer_text(state=state_json(job), start=start)
    answer = hoursread.read_answer(text, FOLDER)
    assert (answer["running"]["id"], answer["unended"]) == (5, None)


def test_a_job_of_an_earlier_start_whose_end_is_in_the_log_is_not_named():
    ended = dict(USES[0], id=5, who="voices", **{"from": RUNNING["started"], "to": NOW - 60})
    answer = hoursread.read_answer(answer_text(state=state_json(dict(RUNNING, boot=EARLIER)), usage=usage_text(ended)), FOLDER)
    assert (answer["running"], answer["unended"]) == (None, None)


def test_the_question_asks_which_start_this_is():
    asked = hoursread.question(FOLDER).splitlines()
    assert asked[asked.index("echo @@start@@") + 1] == "cat /proc/sys/kernel/random/boot_id 2>/dev/null"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_pipe_in_a_files_place_is_not_waited_at(tmp_path):
    """Finding 15 of the table of what runs as root: cat would wait at it, and the question with it."""
    os.mkfifo(tmp_path / "usage.log")
    done = subprocess.run(["sh", "-c", hoursread.question(str(tmp_path))], capture_output=True, text=True, check=False, timeout=3)
    assert "@@no-file@@" in done.stdout.splitlines() and done.stdout.splitlines()[-1] == "@@end@@"


NO_FILE = "there is a link, a pipe or a folder in the place of card's {name} in " + FOLDER + ": take it away, and card makes its own"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("name", ["state.json", "usage.log"])
def test_a_link_in_a_files_place_is_not_followed_and_said_as_what_it_is(tmp_path, name):
    """gardener's M2 of its reading of 76beb6e, 26 December 2026: root's cat read what lay behind it."""
    other = tmp_path / "of the machine"
    other.write_text("a secret\n", encoding="utf-8")
    (tmp_path / name).symlink_to(other)
    done = subprocess.run(["sh", "-c", hoursread.question(str(tmp_path))], capture_output=True, text=True, check=False, timeout=3)
    assert "a secret" not in done.stdout and done.stdout.splitlines().count("@@no-file@@") == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_link_that_leads_nowhere_is_no_file_that_is_not_there(tmp_path):
    (tmp_path / "usage.log").symlink_to(tmp_path / "gone")
    done = subprocess.run(["sh", "-c", hoursread.question(str(tmp_path))], capture_output=True, text=True, check=False, timeout=3)
    assert "@@no-file@@" in done.stdout.splitlines()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("more, name", [({"state": "@@no-file@@"}, "state.json"), ({"usage": "@@no-file@@\n"}, "usage.log")])
def test_what_is_no_plain_file_is_said_and_not_that_this_user_may_not_read_it(more, name):
    with pytest.raises(hoursread.Unreadable) as caught:
        hoursread.read_answer(answer_text(**more), FOLDER)
    assert str(caught.value) == NO_FILE.format(name=name)
