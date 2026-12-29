"""Tier 2: what is typed at a passphrase that is not asked for any more reaches no shell, and no log (gardener's second reading of 29 December 2026, M1; PLAN.md, Settled 370). cryptsetup asks three times and ends, or `open` refuses while the person types already: the shell got the
words then, Ubuntu's bash handed them to a program that looks for commands, and the command log, on a disk that is not encrypted, wrote that program's words down. The terminal is a real one (a pty)."""
import os
import pty
import select
import sys
import termios

import pytest
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_open import cleanroom, ready  # noqa: F401
from test_server_no_traces import BASHRC, BEGIN, END, machine, no_traces  # noqa: F401

from servertools import cleanroom as command
from servertools import cleanroombackuprun, servernotraces

HELD = "unset HISTFILE\nunset -f command_not_found_handle\n"
NO_MORE = "cleanroom: the passphrase is not asked for any more: what you type from now on goes to the shell, so look before you type"


@pytest.fixture
def terminal(monkeypatch):
    """A terminal, ours at its far end: what a person types is written to .person."""
    from servertools import cleanroomtyped
    person, ours = pty.openpty()
    monkeypatch.setattr(cleanroomtyped, "QUIET", 0.05)
    monkeypatch.setattr(sys, "stdin", os.fdopen(ours, "r", closefd=False))

    class Seat:
        def types(self, text):
            os.write(person, text)

        def echoes(self):
            return bool(termios.tcgetattr(ours)[3] & termios.ECHO)

        def shell_gets(self):
            """What the next program at this terminal would read."""
            os.write(person, b"\n")
            return os.read(ours, 1000).rstrip(b"\n")
    yield Seat()
    os.close(person)
    os.close(ours)


def work(monkeypatch, code, typed=lambda: None, raising=None):
    def do(_args):
        typed()
        if raising:
            raise raising
        return code
    monkeypatch.setattr(command, "at_a_terminal", lambda: True)
    monkeypatch.setattr(command, "do_open", do)
    monkeypatch.setattr(command, "do_backup", do)
    monkeypatch.setattr(command.cleanroomlock, "only_one", lambda: __import__("contextlib").nullcontext())
    monkeypatch.setattr(os, "geteuid", lambda: 0)


@pytest.mark.parametrize("words, code", [(("open", "c07"), 3), (("open", "c07"), 4), (("backup", "c07", "c08"), 0)], ids=["refused", "not locked", "a backup that is made"])
@pytest.mark.parametrize("text", [b"copper lantern\n", b"copper lan"], ids=["whole", "half way"])
def test_what_was_typed_ahead_is_thrown_away_and_the_terminal_is_as_before(terminal, monkeypatch, words, code, text):
    work(monkeypatch, code, lambda: terminal.types(text))
    assert command.main(list(words)) == code
    assert terminal.shell_gets() == b"" and terminal.echoes()


def test_nothing_that_is_typed_is_shown_meanwhile(terminal, monkeypatch):
    """The terminal's recording keeps what it shows."""
    seen = []
    work(monkeypatch, 3, lambda: seen.append(terminal.echoes()))
    command.main(["open", "c07"])
    assert seen == [False]


def test_a_drive_that_is_open_leaves_what_was_typed_for_the_shell(terminal, monkeypatch):
    work(monkeypatch, 0, lambda: terminal.types(b"ls\n"))
    assert command.main(["open", "c07"]) == 0
    assert terminal.shell_gets() == b"ls" and terminal.echoes()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_question_shows_what_is_answered_and_takes_nothing_that_was_typed_before_it(terminal, monkeypatch):
    """`backup` asks for the last word before a drive is written over: it was asked blind, and a line typed too early was its answer."""
    seen = []

    def asked(_question):
        seen.append((terminal.echoes(), select.select([sys.stdin], [], [], 0)[0]))
        return "yes"
    monkeypatch.setattr("builtins.input", asked)
    work(monkeypatch, 0, lambda: (terminal.types(b"copper\n"), seen.append(cleanroombackuprun.ask("Copy? Type yes: ")), seen.append(terminal.echoes())))
    assert command.main(["backup", "c07", "c08"]) == 0
    assert seen == [(True, []), "yes", False] and terminal.echoes()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_terminal_that_not_all_goes_through_is_left_alone(terminal, monkeypatch):
    """With a pipe behind it sudo runs us in the background, where setting the terminal stops a program: it stood still where it was refused in words."""
    seen = []
    work(monkeypatch, 3, lambda: seen.append(terminal.echoes()))
    monkeypatch.setattr(command, "at_a_terminal", lambda: False)
    assert command.main(["open", "c07"]) == 3 and seen == [True]


def test_a_fault_of_ours_throws_it_away_too(terminal, monkeypatch, capfd):
    work(monkeypatch, 0, lambda: terminal.types(b"copper lantern\n"), RuntimeError("a fault"))
    assert command.main(["open", "c07"]) == 6
    assert terminal.shell_gets() == b"" and "do not unplug anything" in capfd.readouterr().err


def test_whoever_types_on_is_waited_for(monkeypatch, terminal):
    """The words come in pieces: until nobody has typed for a while."""
    from servertools import cleanroomtyped
    real, left = cleanroomtyped.select.select, [b"cop", b"per lan", b"tern\n"]

    def and_more(*words):
        if left:
            terminal.types(left.pop(0))
        return real(*words)
    monkeypatch.setattr(cleanroomtyped.select, "select", and_more)
    work(monkeypatch, 3)
    command.main(["open", "c07"])
    assert left == [] and terminal.shell_gets() == b""


def test_after_a_passphrase_that_failed_it_is_said(ready, capfd):  # noqa: F811
    (ready.folder / "fails").write_text("cryptsetup open\n", encoding="utf-8")
    assert cleanroom("open", "c07") == 3
    assert NO_MORE in capfd.readouterr().out.splitlines()


# The shell itself: bash hands a word that is no command to nobody

def test_no_traces_takes_the_shells_helper_away_too(machine):  # noqa: F811
    assert no_traces("on") == 0
    assert machine.read(BASHRC).endswith(f"{BEGIN}{HELD}{END}")


def test_a_machine_that_has_only_the_older_line_is_not_set_and_gets_the_new_one(machine, capfd):  # noqa: F811
    assert no_traces("on") == 0
    held = machine.read(BASHRC)
    machine.write(BASHRC, held.replace(HELD, "unset HISTFILE\n"))
    assert not servernotraces._Disk().is_set(servernotraces.HISTORY)
    capfd.readouterr()
    assert no_traces("on") == 0
    assert machine.read(BASHRC) == held
