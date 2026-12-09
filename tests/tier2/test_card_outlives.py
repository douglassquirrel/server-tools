"""Tier 2: every card job outlives the connection that started it; card wait N [--output]; card stop N
(film-director-tools' request 02; Settled 37). Written before the code.

A job that must outlive its caller is started with card as a program and waited for with the real clock (the jobs are
quick); the rest call main in this process with the fake clock.
"""
import json
import os
import signal
import subprocess
import sys
import time

from conftest import START, STUBS, card_main, other_job, write_state

from servertools import card

CARD = str(STUBS.parent.parent / "card")


def start_run(folder, *command):
    """card run as a program, in a session of its own as an ssh connection's would be, its output on pipes.
    Under this Python (3.9, as on the server), so that coverage counts what it runs."""
    return subprocess.Popen([sys.executable, CARD, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m",
                             "--", *command],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)


def soon(condition, seconds=20):
    """Wait for a real process to make the condition true, polling; fail after seconds."""
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "not within the time"
        time.sleep(0.01)


def until_flag(flag, then):
    return ["sh", "-c", f'while [ ! -e "{flag}" ]; do sleep 0.05; done; {then}']


def wait_real(folder, number, *more):
    return card.main(["--dir", str(folder), "wait", str(number), *more])


def ended(number, how, code, started=START - 60):
    return {"id": number, "who": "film", "command": ["make", "video"], "exit": code, "how": how,
            "started": started, "ended": START - 10}


def test_a_job_goes_on_to_its_end_when_card_run_is_hung_up(folder, tmp_path, capfd):
    flag = tmp_path / "go"
    caller = start_run(folder, *until_flag(flag, "echo done; exit 5"))
    soon(lambda: card.Folder(folder).load()["jobs"])
    os.kill(caller.pid, signal.SIGHUP)
    flag.write_text("", encoding="utf-8")
    assert wait_real(folder, 1) == 5
    assert "job 1 \"test job\" (film) ended at " in capfd.readouterr().out
    assert "done\n" in (folder / "output" / "1.log").read_text(encoding="utf-8")
    caller.wait(timeout=30)


def test_a_job_goes_on_to_its_end_when_card_runs_own_output_is_gone(folder, tmp_path):
    flag = tmp_path / "go"
    caller = start_run(folder, *until_flag(flag, "i=0; while [ $i -lt 2000 ]; do echo line $i; i=$((i+1)); done"))
    soon(lambda: card.Folder(folder).load()["jobs"])
    caller.stdout.close()
    caller.stderr.close()
    flag.write_text("", encoding="utf-8")
    assert wait_real(folder, 1) == 0
    assert "line 1999\n" in (folder / "output" / "1.log").read_text(encoding="utf-8")
    caller.wait(timeout=30)


def test_every_jobs_output_and_cards_lines_are_kept_and_wait_output_prints_them(folder, clock, capfd):
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                     "sh", "-c", "echo to-out; echo to-err >&2; exit 3") == 3
    captured = capfd.readouterr()
    assert "to-out\n" in captured.out and "to-err\n" in captured.err
    assert card_main(clock, "--dir", str(folder), "wait", "1", "--output") == 3
    captured = capfd.readouterr()
    for line in ("to-out\n", "to-err\n", "card: job 1 starts: "):
        assert line in captured.out
    assert "job 1 \"test job\" (film) ended at " in captured.err
    assert oct(os.stat(folder / "output" / "1.log").st_mode & 0o777) == "0o600"
    assert oct(os.stat(folder / "output").st_mode & 0o777) == "0o700"


def test_wait_gives_the_code_run_would_have_given_for_each_ending(folder, clock, capfd):
    endings = [ended(1, "ended", 0), ended(2, "ended", 3), ended(3, "stopped at limit", -15),
               ended(4, "could not start", None), ended(5, "card stopped", -15), ended(6, "gone", None),
               ended(7, "stopped by card stop", -15)]
    write_state(folder, ended=endings, next_number=8)
    for number, code in ((1, 0), (2, 3), (3, 122), (4, 123), (5, 124), (6, 127), (7, 128)):
        assert card_main(clock, "--dir", str(folder), "wait", str(number)) == code, number
        assert capfd.readouterr().out.startswith(f"job {number} (film) "), number


def test_wait_output_for_a_job_that_kept_none_says_so(folder, clock, capfd):
    write_state(folder, ended=[ended(1, "ended", 4)], next_number=2)
    assert card_main(clock, "--dir", str(folder), "wait", "1", "--output") == 4
    assert "card: job 1 kept no output." in capfd.readouterr().err


def test_a_jobs_kept_output_goes_when_card_forgets_its_end(folder, clock):
    write_state(folder, ended=[ended(number, "ended", 0) for number in range(1, card.KEEP_ENDED + 1)],
                next_number=card.KEEP_ENDED + 1)
    (folder / "output").mkdir(mode=0o700)
    (folder / "output" / "1.log").write_text("old\n", encoding="utf-8")
    (folder / "output" / "2.log").write_text("kept\n", encoding="utf-8")
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m", "--", "true") == 0
    assert not (folder / "output" / "1.log").exists()
    assert (folder / "output" / "2.log").exists()


def test_stop_takes_a_waiting_job_off_the_queue(folder, clock, stand_in_process, capfd):
    write_state(folder, [other_job(1, stand_in_process),
                         other_job(2, stand_in_process, state="waiting")], next_number=3)
    assert card_main(clock, "--dir", str(folder), "stop", "2") == 0
    state = card.Folder(folder).load()
    assert [job["id"] for job in state["jobs"]] == [1]
    assert state["ended"][-1]["how"] == "stopped by card stop"
    assert card_main(clock, "--dir", str(folder), "wait", "2") == 128


def test_stop_stops_a_running_job_and_its_card_run_says_so(folder, tmp_path, capfd):
    caller = start_run(folder, "sleep", "300")
    soon(lambda: [job for job in card.Folder(folder).load()["jobs"] if job["state"] == "running"])
    assert card.main(["--dir", str(folder), "stop", "1"]) == 0
    assert caller.wait(timeout=30) == 128
    assert wait_real(folder, 1) == 128


def test_a_card_run_whose_waiting_job_is_stopped_says_so_and_exits_128(folder, clock, stand_in_process,
                                                                         capsys):
    write_state(folder, [other_job(1, stand_in_process, who="voices")], next_number=2)
    clock.at(3, lambda: card_main(clock, "--dir", str(folder), "stop", "2"))
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                     "true") == 128
    line = "card: job 2 was taken off the queue by card stop before it started.\n"
    assert line in capsys.readouterr().err
    assert (folder / "output" / "2.log").read_text(encoding="utf-8").endswith(line)
    assert card.Folder(folder).load()["ended"][-1]["how"] == "stopped by card stop"


def test_a_running_job_marked_by_card_stop_is_stopped_by_its_card_run(folder, clock, capsys):
    def mark():
        state = card.Folder(folder).load()
        state["jobs"][0]["stop"] = True
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    clock.at(3, mark)
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                     "sleep", "300") == 128
    assert "card: job 1 was stopped by card stop.\n" in capsys.readouterr().err
    [entry] = card.Folder(folder).load()["ended"]
    assert (entry["how"], entry["exit"]) == ("stopped by card stop", 143)


def test_stop_of_a_running_job_waits_for_its_end_and_says_how_it_ended(folder, clock, stand_in_process,
                                                                         capsys):
    write_state(folder, [other_job(1, stand_in_process)], next_number=2)

    def its_card_run_stops_it():
        state = card.Folder(folder).load()
        assert state["jobs"][0]["stop"] is True
        write_state(folder, ended=[ended(1, "stopped by card stop", -15, started=START - 30)],
                    next_number=2)

    clock.at(4, its_card_run_stops_it)
    assert card_main(clock, "--dir", str(folder), "stop", "1") == 0
    captured = capsys.readouterr()
    assert captured.err == "card: job 1 (film) is being stopped.\n"
    assert captured.out == "job 1 (film) stopped by card stop at 07:59Z after 20s: make video\n"
    assert clock.now() == START + 4


def test_stop_of_a_job_that_has_already_ended_says_so(folder, clock, capsys):
    write_state(folder, ended=[ended(1, "ended", 0)], next_number=2)
    assert card_main(clock, "--dir", str(folder), "stop", "1") == 125
    assert capsys.readouterr().err == ("card: job 1 has already ended: nothing to stop. job 1 (film) "
                                       "ended at 07:59Z with exit 0 after 50s: make video\n")


def test_stop_refuses_another_names_job_and_a_job_that_is_not_there(folder, clock, stand_in_process, capfd):
    write_state(folder, [other_job(1, stand_in_process, who="voices")], next_number=2)
    assert card_main(clock, "--dir", str(folder), "stop", "1", "--who", "film") == 121
    assert card_main(clock, "--dir", str(folder), "stop", "9") == 125
    assert [job["id"] for job in card.Folder(folder).load()["jobs"]] == [1]


def test_help_names_stop_output_and_the_new_exit_codes(folder, tmp_path):
    main_help = subprocess.run([CARD, "--help"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert "stop" in main_help.stdout and "127 " in main_help.stdout and "128 " in main_help.stdout
    wait_help = subprocess.run([CARD, "wait", "--help"], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert "--output" in wait_help.stdout


def test_once_cards_own_stderr_has_failed_it_writes_nothing_more_there(capsys):
    card.GONE.add(2)
    try:
        card.say("job 1 ended with exit 0 after 5s.")
    finally:
        card.GONE.discard(2)
    assert capsys.readouterr().err == ""
