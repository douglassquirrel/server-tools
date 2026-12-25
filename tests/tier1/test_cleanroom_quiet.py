"""Tier 1: the line that cleanroom close says when a step has taken over a minute (product-manager, 25 December 2026, 02:24Z; PLAN.md, Settled 262). The minute is made very short; a step waits for the line itself, never for a time."""
import contextlib
import importlib
import io
import os
import signal
import threading

import pytest

from servertools import cleanroomquiet
from servertools.stops import holding_stops, stopping_once

LINE = ("cleanroom: this has taken over a minute: the drive may not be answering. I go on waiting. If nothing comes for some minutes, switch the machine off and on again: "
        "nothing of the session stays on it, and c07 opens again as before\n")


class Screen(io.StringIO):
    """A screen that tells when a line is on it."""

    def __init__(self):
        super().__init__()
        self.shown = threading.Semaphore(0)

    def flush(self):
        self.shown.release()


@pytest.fixture
def screen():
    return Screen()


def watch(quiet, screen):
    """The watcher, made while this screen is the one that lines go to."""
    with contextlib.redirect_stdout(screen):
        return quiet.Quiet("c07")


@pytest.fixture
def quiet(monkeypatch):
    module = importlib.import_module("servertools.cleanroomquiet")
    monkeypatch.setattr(module, "LIMIT", 0.01)
    return module


def test_a_step_that_takes_long_is_said_once(quiet, screen):
    with watch(quiet, screen):
        assert screen.shown.acquire(timeout=10)
        assert not screen.shown.acquire(timeout=0.1)
    assert screen.getvalue() == LINE


def test_after_a_step_was_done_the_next_long_one_is_said_again(quiet, screen):
    with watch(quiet, screen) as watched:
        assert screen.shown.acquire(timeout=10)
        watched.heard()
        assert screen.shown.acquire(timeout=10)
    assert screen.getvalue() == LINE * 2


def test_quick_steps_say_nothing_and_nothing_is_left_running(quiet, screen, monkeypatch):
    monkeypatch.setattr(quiet, "LIMIT", 60)
    before = threading.active_count()
    with watch(quiet, screen) as watched:
        watched.heard()
    assert (screen.getvalue(), threading.active_count()) == ("", before)


def test_it_is_said_on_the_screen_also_while_cards_own_words_are_hidden(quiet, screen):
    with watch(quiet, screen), contextlib.redirect_stdout(io.StringIO()) as hidden:
        assert screen.shown.acquire(timeout=10)
    assert (screen.getvalue(), hidden.getvalue()) == (LINE, "")


def test_nothing_is_left_running_when_a_step_fails(quiet, screen):
    before = threading.active_count()
    with pytest.raises(KeyboardInterrupt), watch(quiet, screen):
        raise KeyboardInterrupt
    assert threading.active_count() == before


def test_the_minute_is_a_minute():
    assert importlib.import_module("servertools.cleanroomquiet").LIMIT == 60


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_is_held_during_a_step_is_not_taken_by_the_watching_thread():
    """The kernel gives a signal to any thread that does not hold it: Python would then raise it in the middle of the step, and a mount would be cut off half way."""
    whole = []
    with stopping_once(), pytest.raises(KeyboardInterrupt), cleanroomquiet.Quiet("c07"):
        with holding_stops():
            os.kill(os.getpid(), signal.SIGINT)
            for _ in range(200_000):
                pass
            whole.append(True)
    assert whole == [True]
