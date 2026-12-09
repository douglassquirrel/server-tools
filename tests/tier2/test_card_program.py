"""Tier 2: card started as a program, as a user starts it (a few tests; the rest call main)."""
import json
import os
import signal
import subprocess
import time

from conftest import STUBS

CARD = str(STUBS.parent.parent / "card")


def start_card(args, folder, cwd, **extra):
    env = dict(os.environ, CARD_DIR=str(folder))
    env.update(extra)
    return subprocess.Popen([CARD, *args], cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def test_help_names_every_verb_and_every_exit_code(folder, tmp_path):
    done = subprocess.run([CARD, "--help"], cwd=tmp_path, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0
    for word in ("run", "status", "reserve", "release", "wait", "CARD_DIR"):
        assert word in done.stdout
    for code in range(120, 126):
        assert f"{code} " in done.stdout, f"--help does not name exit code {code}"


def test_runs_a_command_from_any_working_folder_with_card_dir(folder, tmp_path):
    record = tmp_path / "args"
    card = start_card(["run", "--name", "test job", "--who", "film", "--limit", "1m", "--", str(STUBS / "record-args"),
                       "x y"], folder, tmp_path, CARD_TEST_RECORD=str(record), CARD_TEST_EXIT="4")
    out, err = card.communicate(timeout=30)
    assert card.returncode == 4
    assert record.read_bytes() == b"x y\0"
    assert out == ""
    assert "card: job 1 ended with exit 4" in err


def test_sigterm_to_card_stops_its_job_and_exits_124(folder, tmp_path):
    card = start_card(["run", "--name", "test job", "--who", "film", "--limit", "1h", "--", "sleep", "300"], folder,
                      tmp_path)
    child = None
    for _ in range(500):
        state_file = folder / "state.json"
        if state_file.exists():
            jobs = json.loads(state_file.read_text(encoding="utf-8"))["jobs"]
            if jobs and jobs[0]["state"] == "running":
                found = subprocess.run(["pgrep", "-P", str(card.pid), "sleep"],
                                       capture_output=True, text=True, check=False).stdout.split()
                if found:
                    child = int(found[0])
                    break
        time.sleep(0.01)
    assert child, "the job never started"
    card.send_signal(signal.SIGTERM)
    _out, err = card.communicate(timeout=30)
    assert card.returncode == 124
    assert err.splitlines()[-1] == (
        "card: job 1 was stopped and taken off the queue, as card itself was stopped (SIGTERM)."
    )
    gone = subprocess.run(["kill", "-0", str(child)], capture_output=True, check=False)
    assert gone.returncode != 0
