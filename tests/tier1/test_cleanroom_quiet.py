"""Tier 1: the line that cleanroom close says when a step has taken over a minute (product-manager, 25 December 2026, 02:24Z; PLAN.md, Settled 262). The minute is made very short; a step waits for the line itself, never for a time."""
import contextlib
import importlib
import io
import sys
import threading

import pytest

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
def screen(monkeypatch):
    found = Screen()
    monkeypatch.setattr(sys, "stdout", found)
    return found


@pytest.fixture
def quiet(monkeypatch):
    module = importlib.import_module("servertools.cleanroomquiet")
    monkeypatch.setattr(module, "LIMIT", 0.01)
    return module


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_step_that_takes_long_is_said_once(quiet, screen):
    with quiet.Quiet("c07"):
        assert screen.shown.acquire(timeout=10)
        assert not screen.shown.acquire(timeout=0.1)
    assert screen.getvalue() == LINE


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_a_step_was_done_the_next_long_one_is_said_again(quiet, screen):
    with quiet.Quiet("c07") as watched:
        assert screen.shown.acquire(timeout=10)
        watched.heard()
        assert screen.shown.acquire(timeout=10)
    assert screen.getvalue() == LINE * 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_quick_steps_say_nothing_and_nothing_is_left_running(quiet, screen, monkeypatch):
    monkeypatch.setattr(quiet, "LIMIT", 60)
    before = threading.active_count()
    with quiet.Quiet("c07") as watched:
        watched.heard()
    assert (screen.getvalue(), threading.active_count()) == ("", before)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_is_said_on_the_screen_also_while_cards_own_words_are_hidden(quiet, screen):
    with quiet.Quiet("c07"), contextlib.redirect_stdout(io.StringIO()) as hidden:
        assert screen.shown.acquire(timeout=10)
    assert (screen.getvalue(), hidden.getvalue()) == (LINE, "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_is_left_running_when_a_step_fails(quiet, screen):
    before = threading.active_count()
    with pytest.raises(KeyboardInterrupt), quiet.Quiet("c07"):
        raise KeyboardInterrupt
    assert threading.active_count() == before


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_minute_is_a_minute():
    assert importlib.import_module("servertools.cleanroomquiet").LIMIT == 60
