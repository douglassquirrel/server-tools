"""Tier 1: what server-setup says at a place is written at once (PLAN.md, "Four small mends", 3; CLAUDE.md L7). Python holds back what goes to a
file or a pipe, so in a log of a long run (`COMMAND >> LOG 2>&1`) a refusal's line on stderr came before the lines said earlier on stdout. `say`
flushes each line; `fail` writes to stderr, which Python does not hold back."""
import io
import sys

import pytest

from servertools import serverplace

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


class Kept(io.StringIO):
    """A stream that keeps what it held at each flush."""

    def __init__(self):
        super().__init__()
        self.flushed = []

    def flush(self):
        self.flushed.append(self.getvalue())
        super().flush()


@WAITING
def test_each_line_said_is_flushed_as_it_is_said(monkeypatch):
    out = Kept()
    monkeypatch.setattr(sys, "stdout", out)
    place = serverplace.Place("gex")
    place.say("first-boot: one")
    place.say("first-boot: two")
    assert out.flushed == ["server-setup: gex: first-boot: one\n", "server-setup: gex: first-boot: one\nserver-setup: gex: first-boot: two\n"]


@WAITING
def test_what_was_said_is_in_the_file_before_a_failure_is(monkeypatch):
    """Both streams into one file, as `>> LOG 2>&1` does: the order they were written in is the order they are read in."""
    out = Kept()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    place = serverplace.Place("gex")
    place.say("accept: ok: the release")
    assert place.fail("accept: the report could not be written", 235) == 235
    assert out.flushed[:1] == ["server-setup: gex: accept: ok: the release\n"]
    assert sys.stderr.getvalue() == "server-setup: gex: accept: the report could not be written\n"


def test_the_words_said_are_as_before(capsys):
    serverplace.Place("here").say("log-folders: done")
    assert capsys.readouterr() == ("server-setup: here: log-folders: done\n", "")
