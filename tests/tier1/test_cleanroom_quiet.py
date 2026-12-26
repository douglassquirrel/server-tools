"""Tier 1: the line that cleanroom close says when a step has taken over a minute (product-manager, 25 December 2026, 02:24Z; PLAN.md, Settled 262). The minute is made very short; a step waits for the line itself, never for a time."""
import contextlib
import importlib
import io
import signal
import threading

import pytest

from servertools import cleanroomquiet, serversensors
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


@pytest.mark.parametrize("encoding, words, shown", [("utf-8", "caf\udce9.txt", "caf\\udce9.txt"), ("utf-8", "café, 茶.txt", "café, 茶.txt"), ("ascii", "café.txt", "caf\\xe9.txt"), ("utf-8", "a\nb\x1b[2J", "a\\nb\\x1b[2J")])
def test_a_line_is_written_whole_with_what_cannot_be_shown_written_out(encoding, words, shown):
    """Whole: so that the lines of two threads do not run into each other."""
    screen = Strict(encoding)
    cleanroomquiet.put(f"cleanroom: {words}", screen)
    assert screen.parts == [f"cleanroom: {shown}\n"] and screen.buffer.getvalue() == f"cleanroom: {shown}\n".encode()


def test_while_the_drive_is_written_out_nobody_is_told_to_switch_off_at_once(quiet, screen):
    with watch(quiet, screen) as watched:
        with watched.writing():
            assert screen.shown.acquire(timeout=10)
        assert screen.shown.acquire(timeout=10)
    assert screen.getvalue().splitlines()[-1] + "\n" == LINE
    assert ("cleanroom: this has taken over a minute: not all that was written may be on c07 yet, and a slow drive takes long: do not switch the machine off, and do not unplug it. "
            "If nothing comes for an hour, it does not answer: switch the machine off then, and look at its files when it is open again\n") in screen.getvalue()


# How much still waits in memory while a drive is written out

FIRST = ("cleanroom: this has taken over a minute: not all that was written may be on c07 yet, and a slow drive takes long: do not switch the machine off, and do not unplug it. "
         "3.0 GiB wait in the machine's memory to be written, to this drive or another: every 5 minutes I say how much is left. If it has not gone down for an hour, the drive does not answer: "
         "switch the machine off then, and look at its files when it is open again")


not_built = pytest.mark.xfail(strict=True, reason="waiting for the code")


def waiting(monkeypatch, *amounts):
    """The machine says these amounts one after the other, and the last from then on."""
    left = list(amounts)
    monkeypatch.setattr(serversensors, "unwritten", lambda _root: left.pop(0) if len(left) > 1 else left[0], raising=False)


def watch_writing(quiet, screen):
    """The watcher of a drive that is being written out from its beginning."""
    watched = watch(quiet, screen)
    watched.until_written_out()
    return watched


@not_built
def test_while_a_drive_is_written_out_what_still_waits_is_said_again_and_again(quiet, screen, monkeypatch):
    waiting(monkeypatch, 3 * 1024 ** 3, 2 * 1024 ** 3 + 512 * 1024 ** 2, 700 * 1024 ** 2)
    monkeypatch.setattr(quiet, "AGAIN", 0.01, raising=False)
    with watch_writing(quiet, screen):
        for _ in range(3):
            assert screen.shown.acquire(timeout=10)
    assert screen.getvalue().splitlines()[:3] == [
        FIRST,
        "cleanroom: 2.5 GiB still wait in memory to be written (3.0 GiB the last time): as long as it goes down, the drive takes it: go on waiting",
        "cleanroom: 700.0 MiB still wait in memory to be written (2.5 GiB the last time): as long as it goes down, the drive takes it: go on waiting"]


@not_built
def test_a_new_step_begins_with_the_whole_line_again(quiet, screen, monkeypatch):
    waiting(monkeypatch, 3 * 1024 ** 3)
    monkeypatch.setattr(quiet, "AGAIN", 60, raising=False)
    with watch_writing(quiet, screen) as watched:
        assert screen.shown.acquire(timeout=10)
        watched.heard()
        assert screen.shown.acquire(timeout=10)
    assert screen.getvalue().splitlines() == [FIRST, FIRST]


@not_built
def test_a_machine_that_stops_saying_how_much_waits_is_not_asked_again(quiet, screen, monkeypatch):
    waiting(monkeypatch, 3 * 1024 ** 3, None)
    monkeypatch.setattr(quiet, "AGAIN", 0.01, raising=False)
    with watch_writing(quiet, screen):
        assert screen.shown.acquire(timeout=10)
        assert not screen.shown.acquire(timeout=0.1)
    assert screen.getvalue().splitlines() == [FIRST]


def test_what_waits_is_no_matter_of_the_other_steps(quiet, screen, monkeypatch):
    waiting(monkeypatch, 3 * 1024 ** 3)
    monkeypatch.setattr(quiet, "AGAIN", 0.01, raising=False)
    with watch(quiet, screen):
        assert screen.shown.acquire(timeout=10)
        assert not screen.shown.acquire(timeout=0.1)
    assert screen.getvalue() == LINE


@not_built
def test_it_is_said_every_five_minutes():
    assert cleanroomquiet.AGAIN == 300
