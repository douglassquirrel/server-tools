"""Tier 2 helpers: a state folder of the test's own, a fake clock, and card's main called in-process."""
import json
import os
import shlex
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
        self.real_wait = 0.005  # how long, really, a wait gives a child to end before fake time moves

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
            return child.wait(timeout=self.real_wait)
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


CARD = STUBS.parent.parent / "card"


class Site:
    """An invented project and server for after-job: settings, known_hosts, key, a card queue, results."""

    def __init__(self, root, monkeypatch):
        self.project = root / "project folder"
        self.server = root / "server's disk"
        self.queue = self.server / "card queue"
        self.home = root / "home results"
        (self.project / "keys").mkdir(parents=True)
        self.queue.mkdir(parents=True)
        (self.queue / "card.conf").write_text("OWNER=squirrel\n", encoding="utf-8")
        (self.project / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
        (self.project / "known_hosts").write_text("203.0.113.7 ssh-ed25519 AAAAexample\n",
                                                  encoding="utf-8")
        self.settings = self.project / "servers.conf"
        self.write_settings()
        self.results = self.server / "results it's"
        (self.results / "sub").mkdir(parents=True)
        (self.results / "a.txt").write_text("alpha\n", encoding="utf-8")
        (self.results / "sub" / "b.txt").write_text("beta beta\n", encoding="utf-8")
        (self.results / "model.safetensors").write_text("big\n", encoding="utf-8")
        self.ssh_log = root / "ssh calls"
        self.ssh_fails = root / "ssh fails"
        self.stopped = root / "stopped"
        self.who = root / "who"
        self.tmux = root / "tmux sessions"
        self.tmux.mkdir()
        monkeypatch.setenv("PATH", f"{STUBS}:{os.environ['PATH']}")
        monkeypatch.setenv("AFTER_TEST_SSH_LOG", str(self.ssh_log))
        monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(self.ssh_fails))
        monkeypatch.setenv("AFTER_TEST_STOPPED", str(self.stopped))
        monkeypatch.setenv("AFTER_TEST_WHO", str(self.who))
        monkeypatch.setenv("AFTER_TEST_TMUX", str(self.tmux))
        self.caffeinate = root / "caffeinate args"
        monkeypatch.setenv("AFTER_TEST_CAFFEINATE", str(self.caffeinate))
        monkeypatch.chdir(self.project)

    def write_settings(self, card=True, stop=True, state=True):
        lines = ["[project]", "log = server log", "known_hosts = known_hosts", "",
                 "[server gex]", "address = 203.0.113.7", "user = root", "key = keys/id_example"]
        if card:
            lines.append(f"card = {shlex.quote(str(CARD))} --dir {shlex.quote(str(self.queue))}")
        if stop:
            lines.append(f"stop = {shlex.quote(str(STUBS / 'stop-server'))} now")
        if state:
            lines.append(f"state = {shlex.quote(str(STUBS / 'server-state'))}")
        self.settings.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def card_state(self, jobs=(), reservation=None, ended=()):
        write_state(self.queue, jobs, reservation, ended, next_number=100)

    def ssh_calls(self):
        if not self.ssh_log.exists():
            return []
        calls = self.ssh_log.read_bytes().decode("utf-8").split("\036")[:-1]
        return [call.split("\0")[:-1] for call in calls]


def ended_job(number, who="local-llm-trial", how="ended", code=0):
    return {"id": number, "who": who, "command": ["make", "video"], "exit": code, "how": how,
            "started": START - 600, "ended": START - 60}


@pytest.fixture
def site(tmp_path, monkeypatch):
    return Site(tmp_path, monkeypatch)
