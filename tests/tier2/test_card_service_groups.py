"""Tier 2: a service's START, STOP or HEALTH that outruns its limit is stopped with everything it started, its whole
process group, not only its own process, so nothing it started is left holding the card (Miao task 46; Settled 78;
model-manager-tools' report of 11 December 2026: a START killed at its limit left its vLLM engine with 62 GB of the
card). A command that ends in time leaves what it started running, as a START that starts a server must.

The stand-in `tests/stubs/with-child` starts a child that sleeps, writes both process ids to a file, and hangs or
returns. The limits are shortened; the processes are real, so whether they are gone is polled for a few seconds, never
waited for with a fixed sleep. Anything left over is killed when each test ends."""
import os
import shlex
import signal
import subprocess
import time

import pytest
from conftest import STUBS, write_state

from servertools import card, cardload


def alive(pid):
    """True if the process is there and is no zombie."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False)
    return bool(state.stdout.strip()) and not state.stdout.strip().startswith("Z")


def gone_soon(pid, seconds=3.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not alive(pid):
            return True
        time.sleep(0.02)
    return not alive(pid)


@pytest.fixture
def pids(tmp_path):
    """The file the stand-in writes its process ids to; whatever is left is killed at the end."""
    path = tmp_path / "pids"
    yield path
    if path.exists():
        for pid in path.read_text(encoding="utf-8").split():
            try:
                os.kill(int(pid), signal.SIGKILL)
            except (ProcessLookupError, ValueError):
                pass


def read_pids(path):
    deadline = time.monotonic() + 5
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    return [int(pid) for pid in path.read_text(encoding="utf-8").split()]


def with_child(pids, how):
    return f"{shlex.quote(str(STUBS / 'with-child'))} {shlex.quote(str(pids))} {how}"


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


def install_service(folder, marks, start=None, stop=None, health=None):
    """alpha, in a SERVICES folder named in card.conf; HEALTH answers while marks/alpha.up is there."""
    q = shlex.quote
    mark = q(str(marks / "alpha.up"))
    start = start or "true"
    stop = stop or f"rm -f {mark}"
    health = health or f"test -e {mark}"
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    text = f"START={start}\nSTOP={stop}\nHEALTH={health}\nMAINTAINER=model-manager-tools\n"
    (path / "alpha.conf").write_text(text, encoding="utf-8")
    os.chmod(path / "alpha.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def job(uses=()):
    return {"id": 5, "who": "model-manager-tools", "uses": list(uses), "keeps": []}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 46)")
def test_a_start_that_outruns_its_limit_is_stopped_with_all_it_started(clock, folder, marks, pids, monkeypatch):
    install_service(folder, marks, start=with_child(pids, "hang"))
    monkeypatch.setattr(cardload, "START_LIMIT", 0.5)
    with pytest.raises(card.CardError) as caught:
        cardload.start_used(card.Folder(str(folder)), job(uses=["alpha"]), clock)
    assert (caught.value.code, caught.value.message) == (
        130, "card: job 5: alpha's START did not end within 0s: the job is not run.")
    start, child = read_pids(pids)
    assert gone_soon(start)
    assert gone_soon(child)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 46)")
def test_a_stop_that_outruns_its_limit_is_stopped_with_all_it_started(clock, folder, marks, pids, monkeypatch):
    install_service(folder, marks, stop=with_child(pids, "hang"))
    (marks / "alpha.up").touch()
    monkeypatch.setattr(cardload, "STOP_LIMIT", 0.5)
    with pytest.raises(card.CardError) as caught:
        cardload.stop_unused(card.Folder(str(folder)), job(), clock)
    assert (caught.value.code, caught.value.message) == (
        130, "card: job 5: alpha's STOP did not end within 0s: the card may not be empty, so the job is not run.")
    stop, child = read_pids(pids)
    assert gone_soon(stop)
    assert gone_soon(child)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 46)")
def test_a_health_that_outruns_its_limit_is_stopped_with_all_it_started(clock, folder, marks, pids, monkeypatch):
    install_service(folder, marks, health=with_child(pids, "hang"))
    monkeypatch.setattr(cardload, "HEALTH_LIMIT", 0.5)
    assert cardload.stop_unused(card.Folder(str(folder)), job(), clock) == []
    health, child = read_pids(pids)
    assert gone_soon(health)
    assert gone_soon(child)


def test_a_start_that_ends_in_time_leaves_what_it_started_running(clock, folder, marks, pids, monkeypatch):
    install_service(folder, marks, start=with_child(pids, "return"))
    clock.at(2, lambda: (marks / "alpha.up").touch())   # HEALTH answers only once START has run
    assert cardload.start_used(card.Folder(str(folder)), job(uses=["alpha"]), clock) == ["alpha"]
    start, child = read_pids(pids)
    assert gone_soon(start)
    assert alive(child)


def test_the_stand_in_is_a_file_of_the_repository():
    assert os.access(STUBS / "with-child", os.X_OK)
