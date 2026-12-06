"""Tier 2 helpers: a state folder of the test's own, a fake clock, and card's main called in-process."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from servertools import card

STUBS = Path(__file__).resolve().parent.parent / "stubs"
START = 1_800_000_000.0  # 2027-01-15T08:00:00Z


class FakeClock:
    """A clock that moves only when card waits. `at(t, action)` runs action once the clock reaches t."""

    def __init__(self):
        self.time = START
        self.actions = []

    def now(self):
        return self.time

    def at(self, seconds_after_start, action):
        self.actions.append((START + seconds_after_start, action))

    def sleep(self, seconds):
        self.time += seconds
        due = [entry for entry in self.actions if entry[0] <= self.time]
        for entry in due:
            self.actions.remove(entry)
            entry[1]()

    def wait_for(self, child, seconds):
        """As the real wait: back at once when the child ends, else after `seconds` (of fake time)."""
        try:
            return child.wait(timeout=0.005)
        except subprocess.TimeoutExpired:
            self.sleep(seconds)
            return None


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "card state"
    path.mkdir()
    (path / "card.conf").write_text("OWNER=ana\nGRACE=5s\n", encoding="utf-8")
    return path


@pytest.fixture
def record(tmp_path, monkeypatch):
    path = tmp_path / "args"
    monkeypatch.setenv("CARD_TEST_RECORD", str(path))
    return path


def card_main(clock, *args):
    """card's main, in this process, with the fake clock."""
    return card.main(list(args), clock=clock)


def read_state(folder):
    return json.loads((folder / "state.json").read_text(encoding="utf-8"))


def write_state(folder, jobs=(), reservation=None, ended=(), next_number=None):
    state = {"next": next_number or len(jobs) + 1, "jobs": list(jobs), "reservation": reservation,
             "ended": list(ended)}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def other_job(number, process, who="film", limit=3600, state="running", stoppable=False):
    """A job of another card process, which `process` (a real child of the test) stands in for."""
    return {"id": number, "who": who, "command": ["make", "video"], "limit": limit,
            "stoppable": stoppable, "added": START - 60, "state": state, "pid": process.pid,
            "started": START - 30 if state == "running" else None, "requeued": False}


@pytest.fixture
def stand_in_process():
    """A real process standing in for another card process; ended with end()."""
    process = subprocess.Popen(["sleep", "300"])
    yield process
    if process.poll() is None:
        process.kill()
        process.wait()


def end(process):
    process.kill()
    process.wait()


assert os.access(STUBS / "record-args", os.X_OK)
