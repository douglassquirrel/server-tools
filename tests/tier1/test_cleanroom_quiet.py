"""Tier 1: the line that cleanroom close says when a step has taken over a minute (product-manager, 25 December 2026, 02:24Z; PLAN.md, Settled 262). The minute is made very short; a step waits for the line itself, never for a time."""
import contextlib
import importlib
import io
import signal
import threading

import pytest

from servertools import cleanroomquiet
from servertools.stops import STOPS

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


def test_the_watching_thread_holds_every_stop_so_that_none_is_heard_in_the_middle_of_a_step(monkeypatch):
    """Linux gives a signal to any thread that does not hold it. Python would then raise it in the middle of a step whose own thread holds it, and a mount would be cut off half way."""
    held = []
    monkeypatch.setattr(cleanroomquiet.Quiet, "_watch", lambda _self: held.extend(signal.pthread_sigmask(signal.SIG_BLOCK, [])))
    with cleanroomquiet.Quiet("c07"):
        pass
    assert set(STOPS) <= set(held)
    assert not set(STOPS) & set(signal.pthread_sigmask(signal.SIG_BLOCK, []))


# How a line goes to the screen

class Strict(io.TextIOWrapper):
    """A screen that takes no more than its encoding has, as Python's own is in a locale such as en_GB.UTF-8; it counts what is written to it."""

    def __init__(self, encoding):
        super().__init__(io.BytesIO(), encoding=encoding, errors="strict", write_through=True)
        self.parts = []

    def write(self, text):
        self.parts.append(text)
        return super().write(text)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("encoding, words, shown", [("utf-8", "caf\udce9.txt", "caf\\udce9.txt"), ("utf-8", "café, 茶.txt", "café, 茶.txt"), ("ascii", "café.txt", "caf\\xe9.txt"), ("utf-8", "a\nb\x1b[2J", "a\\nb\\x1b[2J")])
def test_a_line_is_written_whole_with_what_cannot_be_shown_written_out(encoding, words, shown):
    """Whole: so that the lines of two threads do not run into each other."""
    screen = Strict(encoding)
    cleanroomquiet.put(f"cleanroom: {words}", screen)
    assert screen.parts == [f"cleanroom: {shown}\n"] and screen.buffer.getvalue() == f"cleanroom: {shown}\n".encode()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_while_the_drive_is_written_out_nobody_is_told_to_switch_off_at_once(quiet, screen):
    with watch(quiet, screen) as watched:
        with watched.writing():
            assert screen.shown.acquire(timeout=10)
        assert screen.shown.acquire(timeout=10)
    assert screen.getvalue().splitlines()[-1] + "\n" == LINE
    assert ("cleanroom: this has taken over a minute: c07 is still being written out, which takes long on a slow drive: do not switch the machine off, and do not unplug it. "
            "If nothing comes for an hour, it does not answer: switch the machine off then, and look at its files when it is open again\n") in screen.getvalue()
