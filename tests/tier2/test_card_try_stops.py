"""Tier 2: `card-try` when its window is closed or nobody hears it any more (gardener's readings of 5138ef8 and 0eef736, 26 December 2026; PLAN.md, Settled 305, 307, 310): the command is ended, and no more is done. The jobs are real, short programs
of the invented queue's real card."""
import errno
import os
import pty
import signal
import subprocess
import time

import pytest
from test_card_try import PROGRAM, heard_until, started, trying  # noqa: F401

LONG = ("HEAD", "--", "sh", "-c", "echo begun; exec sleep 40")


def begun(trying, *words):  # noqa: F811
    """A try whose command runs."""
    child = started(trying, *words, *LONG)
    heard_until(child, "runs on gex without the card" if "--no-card" in words else "starts:")
    time.sleep(0.5)
    return child


def typed(line, folder):
    """What a line of ours does, typed in another folder with nothing set."""
    done = subprocess.run(line, shell=True, cwd=folder, capture_output=True, text=True, check=False)
    return done.returncode


def left(trying):  # noqa: F811
    """The jobs that go on, and whether the folder is there."""
    return trying.state()["jobs"], trying.folder.exists()


def in_a_window(trying, *words):  # noqa: F811
    """card-try in a terminal of its own: (its process, the window's end of it)."""
    process, window = pty.fork()
    if process == 0:
        os.execv(str(PROGRAM), [str(PROGRAM), *trying.words, *words])
    return process, window


def shown_until(window, words):
    said = b""
    while words not in said:
        said += os.read(window, 4096)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_second_hangup_does_not_keep_the_command_from_being_ended(trying):  # noqa: F811
    child = begun(trying)
    child.send_signal(signal.SIGHUP)
    heard_until(child, "is being ended")
    child.send_signal(signal.SIGHUP)
    said = child.stderr.read().splitlines()[-1]
    assert child.wait() == 226 and left(trying) == ([], True)
    assert said.startswith(f"card-try: the command was ended, but the window was closed before all was done. What there is of it stays in {trying.folder} on gex. ")          # card has said that it stopped the job


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_when_nobody_hears_it_any_more_the_command_is_ended(trying):  # noqa: F811
    """Its standard error was a pipe whose reader has gone, as where a window held `2>&1 | tee` too."""
    child = started(trying, "HEAD", "--", "sh", "-c", "sleep 1; while echo said >&2; do sleep 0.1; done")
    heard_until(child, "starts:")
    child.stderr.close()
    assert child.wait() == 226
    assert left(trying) == ([], True) and trying.state()["ended"][-1]["how"] == "stopped by card stop"


@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_an_ssh_that_cannot_be_started_after_the_sending_is_said_with_what_stays(trying, monkeypatch, capfd, words):  # noqa: F811
    real, begun = subprocess.Popen, []

    def only_two(argv, *args, **more):          # the look and the sending
        begun.extend([argv] if os.path.basename(argv[0]) == "ssh" else [])
        if len(begun) > 2:
            raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
        return real(argv, *args, **more)
    monkeypatch.setattr(subprocess, "Popen", only_two)
    assert trying.shell("exit 3", *words) == 227
    err = capfd.readouterr().err
    assert "Traceback" not in err and "Resource temporarily unavailable" in err.splitlines()[-1] and f"What there is of it stays in {trying.folder} on gex. " in err.splitlines()[-1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_under_nohup_a_closed_window_ends_nothing(trying):  # noqa: F811
    """Whoever types nohup asks for just that."""
    child = subprocess.Popen(["nohup", str(PROGRAM), *trying.words, "HEAD", "--", "sh", "-c", "echo begun; sleep 2; exit 3"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    heard_until(child, "starts:")
    child.send_signal(signal.SIGHUP)
    child.stderr.read()
    assert child.wait() == 3 and left(trying) == ([], False)
