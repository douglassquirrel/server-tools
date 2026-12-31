"""Tier 2: a card job leaves nothing behind (PLAN.md, "card: a job leaves nothing behind"; step 1 of the card services
design). When a job's command ends, whatever is still running in the job's process group is ended, and card says so.
In this process, with the fake clock and real child commands that leave a real `sleep` behind.
"""
import os
import signal
import time

import pytest
from conftest import STUBS, card_main

RECORD = str(STUBS / "record-args")
LEFT = "card: job 1 left processes running in its process group; card ended them.\n"


def gone(pid, seconds=5.0):
    """Whether the process is gone (a zombie counts as gone) within seconds of real time."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        if zombie(pid):
            return True
        time.sleep(0.01)
    return False


def zombie(pid):
    try:
        return os.waitpid(pid, os.WNOHANG) != (0, 0)
    except ChildProcessError:
        return False


@pytest.fixture
def leftover(tmp_path):
    """The file a job writes its leftover's process number to; the leftover is killed afterwards, if still there."""
    path = tmp_path / "leftover.pid"
    yield path
    if path.exists():
        try:
            os.kill(int(path.read_text()), signal.SIGKILL)
        except (ProcessLookupError, ValueError):
            pass


def run(clock, folder, script, *more, limit="1h"):
    return card_main(clock, "--dir", str(folder), "run", "--name", "leaves things", "--who", "film", "--limit", limit,
                     "--", "sh", "-c", script, "sh", *more)


def test_a_process_the_job_left_running_is_ended_and_said(clock, folder, leftover, capsys):
    started = time.monotonic()
    code = run(clock, folder, 'sleep 300 & echo $! > "$1"; echo started', str(leftover))
    assert code == 0
    pid = int(leftover.read_text())
    assert gone(pid), "the job's leftover sleep was left running"
    assert LEFT in capsys.readouterr().err
    assert time.monotonic() - started < 8, "card waited on the leftover holding the job's output open"


def test_a_leftover_that_ignores_sigterm_is_killed(clock, folder, leftover, capsys):
    code = run(clock, folder, '(trap "" TERM; exec sleep 300) & echo $! > "$1"', str(leftover))
    assert code == 0
    assert gone(int(leftover.read_text())), "the leftover that ignores SIGTERM was left running"
    assert LEFT in capsys.readouterr().err


def test_the_job_s_own_exit_code_is_kept(clock, folder, leftover):
    assert run(clock, folder, 'sleep 300 & echo $! > "$1"; exit 3', str(leftover)) == 3


def test_a_job_that_leaves_nothing_says_nothing_of_it(clock, folder, record, capsys):
    code = card_main(clock, "--dir", str(folder), "run", "--name", "tidy", "--who", "film", "--limit", "1h", "--",
                     RECORD)
    assert code == 0
    assert "left processes" not in capsys.readouterr().err


def test_a_job_stopped_at_its_limit_has_its_leftover_ended_too(clock, folder, leftover, capsys):
    code = run(clock, folder, '(trap "" TERM; exec sleep 300) & echo $! > "$1"; exec sleep 300', str(leftover),
               limit="1m")
    assert code == 122   # stopped at its limit (RUN_CODES)
    assert gone(int(leftover.read_text())), "the leftover of a job stopped at its limit was left running"
    assert LEFT in capsys.readouterr().err


def path_with(tmp_path, monkeypatch, **links):
    """PATH holding only these programs: name -> the file it links to."""
    folder = tmp_path / "bin"
    folder.mkdir()
    for name, target in links.items():
        (folder / name).symlink_to(target)
    monkeypatch.setenv("PATH", str(folder))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("ps", ["fails", "none"])
def test_what_a_job_left_is_ended_also_where_ps_does_not_tell_of_it(clock, folder, leftover, tmp_path, monkeypatch, capsys, ps):
    path_with(tmp_path, monkeypatch, sh="/bin/sh", sleep="/bin/sleep", **({"ps": STUBS / "fails"} if ps == "fails" else {}))
    assert run(clock, folder, 'sleep 300 >/dev/null 2>&1 & echo $! > "$1"', str(leftover)) == 0
    err = capsys.readouterr().err
    assert "left processes running in its process group; card ended them" in err
    assert "Traceback" not in err
    assert gone(int(leftover.read_text()))


@pytest.mark.parametrize("ps", ["fails", "none"])
def test_a_job_that_left_nothing_is_not_said_to_where_ps_does_not_tell(clock, folder, tmp_path, monkeypatch, capsys, ps):
    path_with(tmp_path, monkeypatch, sh="/bin/sh", sleep="/bin/sleep", **({"ps": STUBS / "fails"} if ps == "fails" else {}))
    assert run(clock, folder, "exit 0") == 0
    assert "left processes" not in capsys.readouterr().err
