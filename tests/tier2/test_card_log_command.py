"""Tier 2: cardstatus.command_log, the card verb `log JOB` (qiang's Request 24, round 1, finding F3; Squirrel, 21 December 2026: "3 verb for a log"): the kept output of a job,
printed on stdout whether the job waits, runs or has ended, and never waited for (card wait JOB --output waits for the end). Miao task 173; PLAN.md, open question 123."""
import argparse
import os

import pytest
from conftest import other_job, write_state

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import card, cardstatus


def ended(number, how="ended", code=0):
    return {"id": number, "who": "film", "command": ["make", "video"], "exit": code, "how": how, "started": 100, "ended": 200}


def keep(folder, number, data):
    (folder / "output").mkdir(mode=0o700, exist_ok=True)
    (folder / "output" / f"{number}.log").write_bytes(data)


def log(folder, clock, number):
    return cardstatus.command_log(card.Folder(folder), argparse.Namespace(job=number), clock)


def test_the_output_of_a_running_job_is_printed_whole_and_not_waited_for(folder, clock, stand_in_process, capfd):
    write_state(folder, jobs=[other_job(2, stand_in_process)], next_number=3)
    keep(folder, 2, b"line one\nline two\n")
    assert log(folder, clock, 2) == 0
    assert capfd.readouterr() == ("line one\nline two\n", "")


def test_the_output_of_an_ended_job_is_printed_and_its_exit_code_is_not_taken(folder, clock, capfd):
    write_state(folder, ended=[ended(1, "ended", 3)], next_number=2)
    keep(folder, 1, b"done\n")
    assert log(folder, clock, 1) == 0
    assert capfd.readouterr() == ("done\n", "")


def test_the_bytes_are_given_as_they_are(folder, clock, capfdbinary):
    write_state(folder, ended=[ended(1)], next_number=2)
    keep(folder, 1, b"\xff\xfe caf\xc3\xa9\r\nno end of line")
    assert log(folder, clock, 1) == 0
    assert capfdbinary.readouterr() == (b"\xff\xfe caf\xc3\xa9\r\nno end of line", b"")


def test_a_job_that_kept_no_output_says_so_on_stderr(folder, clock, stand_in_process, capfd):
    write_state(folder, jobs=[other_job(2, stand_in_process)], next_number=3)
    assert log(folder, clock, 2) == 0
    assert capfd.readouterr() == ("", "card: job 2 kept no output.\n")


def test_a_job_that_is_not_there_is_refused_as_wait_refuses_it(folder, clock, capfd):
    write_state(folder, ended=[ended(1)], next_number=2)
    with pytest.raises(card.CardError) as caught:
        log(folder, clock, 7)
    assert (caught.value.message, caught.value.code) == ("card: there is no job 7: card status lists the jobs waiting, running and ended lately.", 125)
    assert capfd.readouterr() == ("", "")


def test_nothing_is_written_or_changed(folder, clock, capfd):
    write_state(folder, ended=[ended(1)], next_number=2)
    keep(folder, 1, b"x\n")
    before = sorted((str(path), path.read_bytes()) for path in folder.rglob("*") if path.is_file())
    assert log(folder, clock, 1) == 0
    assert sorted((str(path), path.read_bytes()) for path in folder.rglob("*") if path.is_file()) == before
