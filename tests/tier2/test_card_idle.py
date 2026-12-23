"""Tier 2: card ends a running job that is stoppable and says it is idle, as soon as another job that may start is waiting (ning-setup's request of
23 December 2026; PLAN.md "card: an idle job gives way to a waiting one"; Settled 224). The job names the check with `card run --idle-check
COMMAND`: card runs it, without a shell, only while such a job waits; exit 0 is idle, and anything else, a check that cannot be run or one that
does not end in time, is not. An idle job is stopped as for a reservation and ended, not put back.

The job is the stand-in long-first-time, which runs until stopped; the check is the stand-in tests/stubs/idle-check, which records how it was
called and answers from a file; the waiting job is another card process's, written into the state once the job has begun."""
import json
import time

import pytest
from conftest import START, STUBS, card_main, other_job, read_state

from servertools import cardstate

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

CHECK = str(STUBS / "idle-check")
JOB = str(STUBS / "long-first-time")
STOPPED = "card: job 1 was idle and job 2 waits: it was stopped, and is not put back."


class Idle:
    """The check's answer and its calls, and the job's mark."""

    def __init__(self, tmp_path, monkeypatch):
        self.answer, self.calls_file, self.mark = tmp_path / "idle", tmp_path / "idle calls", tmp_path / "mark"
        monkeypatch.setenv("CARD_TEST_IDLE", str(self.answer))
        monkeypatch.setenv("CARD_TEST_IDLE_CALLS", str(self.calls_file))
        monkeypatch.setenv("CARD_TEST_MARK", str(self.mark))

    def says(self, answer):
        self.answer.write_text(f"{answer}\n", encoding="utf-8")

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [call.split("\0")[:-1] for call in self.calls_file.read_bytes().decode("utf-8").split("\036")[:-1]]


@pytest.fixture
def idle(tmp_path, monkeypatch):
    return Idle(tmp_path, monkeypatch)


def another_waits(clock, folder, idle, process, seen=None, who="bench"):
    """At 3s, once the job has begun, another card process's job 2 is waiting in the queue."""
    def queue_it():
        deadline = time.monotonic() + 20
        while not idle.mark.exists():
            assert time.monotonic() < deadline, "the job did not begin within the time"
            time.sleep(0.01)
        state = read_state(folder)
        if seen is not None:
            seen.update(state)
        state["jobs"].append(other_job(2, process, who=who, limit=120, state="waiting"))
        state["next"] = 3
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    clock.at(3, queue_it)


def run(clock, folder, *more, who="chat", limit="10s", check=f"{CHECK} q27-fp8", stoppable=True):
    flags = (["--stoppable"] if stoppable else []) + ([] if check is None else ["--idle-check", check])
    return card_main(clock, "--dir", str(folder), "run", "--who", who, "--name", "chat model", "--limit", limit, *flags, *more, "--", JOB)


def job_lines(capsys):
    return [line for line in capsys.readouterr().err.splitlines() if line.startswith("card: job")]


# Idle, and another job waits: stopped and ended.

@waiting
def test_an_idle_stoppable_job_is_stopped_and_ended_when_another_job_waits(clock, folder, idle, stand_in_process, capsys):
    idle.says(0)
    seen = {}
    another_waits(clock, folder, idle, stand_in_process, seen)
    assert run(clock, folder, limit="1h") == 135
    assert job_lines(capsys)[1:] == [f"card: job 1 starts: {JOB}", STOPPED]
    state = read_state(folder)
    assert [(entry["id"], entry["how"]) for entry in state["ended"]] == [(1, "stopped, idle")]
    assert [(job["id"], job["state"]) for job in state["jobs"]] == [(2, "waiting")]
    assert clock.now() < START + 60 and idle.calls() == [["q27-fp8"]]
    assert seen["jobs"][0]["idle_check"] == [CHECK, "q27-fp8"]


@waiting
def test_its_end_is_worded_in_the_jobs_record(clock, folder, idle, stand_in_process):
    idle.says(0)
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder, limit="1h") == 135
    line = cardstate.ending_line(read_state(folder)["ended"][0])
    assert "stopped at 08:00Z after " in line and ", being idle with another job waiting: " in line


@waiting
def test_the_checks_words_reach_it_as_they_are_with_no_shell(clock, folder, idle, stand_in_process):
    idle.says(0)
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder, limit="1h", check=f"{CHECK} 'q27 fp8' \"$HOME\" a\\ b ; $(touch nothing)") == 135
    assert idle.calls() == [["q27 fp8", "$HOME", "a b", ";", "$(touch", "nothing)"]]


# Not stopped: the job runs on to its limit (exit 122).

@waiting
@pytest.mark.parametrize("answer", [1, 3, 124])
def test_a_job_that_is_not_idle_or_cannot_tell_runs_on(clock, folder, idle, stand_in_process, capsys, answer):
    idle.says(answer)
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder) == 122
    assert STOPPED not in job_lines(capsys) and len(idle.calls()) >= 1
    assert [(entry["id"], entry["how"]) for entry in read_state(folder)["ended"]] == [(1, "stopped at limit")]


@waiting
def test_with_no_job_waiting_the_check_is_never_run(clock, folder, idle):
    idle.says(0)
    assert run(clock, folder) == 122
    assert idle.calls() == []


@waiting
def test_a_waiting_job_that_may_not_start_does_not_have_the_check_run(clock, folder, idle, stand_in_process):
    idle.says(0)
    assert card_main(clock, "--dir", str(folder), "reserve", "1h") == 0          # for the owner, ana, whose own job runs on
    another_waits(clock, folder, idle, stand_in_process, who="film")
    assert run(clock, folder, who="ana") == 122
    assert idle.calls() == []


@waiting
def test_a_check_that_cannot_be_run_is_not_idle_and_is_said_once(clock, folder, idle, stand_in_process, capsys):
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder, check="/nowhere/idle-check q27-fp8") == 122
    said = [line for line in job_lines(capsys) if "idle check" in line]
    assert said == ["card: job 1: its idle check cannot be run (/nowhere/idle-check: No such file or directory): the job is taken as not idle."]


@waiting
def test_a_check_that_does_not_end_in_time_is_not_idle_and_is_said_once(clock, folder, idle, stand_in_process, capsys, monkeypatch):
    monkeypatch.setattr(__import__("servertools.cardidle", fromlist=["x"]), "LIMIT", 0.3)
    idle.says("hang")
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder) == 122
    said = [line for line in job_lines(capsys) if "idle check" in line]
    assert said == ["card: job 1: its idle check cannot be run (it did not end within 0.3 seconds): the job is taken as not idle."]


def test_a_stoppable_job_with_no_check_runs_on_as_today(clock, folder, idle, stand_in_process, capsys):
    another_waits(clock, folder, idle, stand_in_process)
    assert run(clock, folder, check=None) == 122
    assert idle.calls() == [] and STOPPED not in job_lines(capsys)


# The flag.

@waiting
@pytest.mark.parametrize("check, stoppable, words", [
    (f"{CHECK} q27-fp8", False, "card: --idle-check is for a job that may be stopped: add --stoppable"),
    ("", True, "card: --idle-check needs the check's command, a program and its arguments, as one argument"),
    ("   ", True, "card: --idle-check needs the check's command, a program and its arguments, as one argument"),
    ("check 'q27", True, "card: --idle-check cannot be read as a command (No closing quotation): close its quotes")])
def test_a_check_that_cannot_be_is_refused_and_nothing_is_queued(clock, folder, idle, capsys, check, stoppable, words):
    assert run(clock, folder, check=check, stoppable=stoppable) == 2
    assert capsys.readouterr().err == f"{words}\n"
    assert not idle.mark.exists()


@waiting
def test_the_help_names_the_flag_and_the_exit_code(clock, capsys):
    assert card_main(clock, "run", "--help") == 0
    assert "--idle-check COMMAND" in capsys.readouterr().out
    assert card_main(clock, "--help") == 0
    assert "  135  the job was idle and was stopped for a waiting job (run --idle-check); it is not put back\n" in capsys.readouterr().out
