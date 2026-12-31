"""Tier 1: which processes a group has, as cleanroom backup asks it before it unmounts (gardener's reading of d29290c, 29 December 2026, mend 1): what ps does not say, or says as nobody can read it, is "not known", and never
"there is nobody"; and ps is not waited for without end, as no stop is heard meanwhile."""
import os
import signal
import subprocess
from types import SimpleNamespace

import pytest

from servertools import cardjobs, cardleft, cleanroombackuprun


def ps(monkeypatch, says="", code=0):
    """ps says this; the time that it was given."""
    given = []

    def run(argv, **more):
        assert argv[0] == "ps"
        given.append(more.get("timeout"))
        return SimpleNamespace(returncode=code, stdout=says)
    monkeypatch.setattr(subprocess, "run", run)
    return given


def test_the_members_and_who_of_them_has_ended(monkeypatch):
    ps(monkeypatch, "  1     1 Ss\n 70    70 S+\n 71    70 Z\n")
    assert cardleft.members(70) == [(70, False), (71, True)]


def test_ps_has_some_seconds_and_no_more(monkeypatch):
    given = ps(monkeypatch)
    cardleft.members(70)
    assert given == [5]


def test_a_ps_that_does_not_answer_is_not_known(monkeypatch):
    def run(argv, **_more):
        raise subprocess.TimeoutExpired(argv, 5)
    monkeypatch.setattr(subprocess, "run", run)
    assert cardleft.members(70) is None


@pytest.mark.parametrize("line", ["ps: something is wrong", "70 -- S"])
def test_a_line_that_cannot_be_read_is_not_known(monkeypatch, line):
    ps(monkeypatch, f"  1     1 Ss\n{line}\n")
    assert cardleft.members(70) is None


# What cleanroom backup makes of it

CHILD = SimpleNamespace(pid=70, poll=lambda: 0)


def kernel(monkeypatch, there):
    def killpg(group, number):
        assert (group, number) == (70, 0)
        if not there:
            raise ProcessLookupError
    monkeypatch.setattr(os, "killpg", killpg)


def test_a_group_that_the_kernel_has_and_ps_does_not_show_has_not_gone(monkeypatch):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, "  1     1 Ss\n")
    assert cleanroombackuprun._left_of(CHILD) == [70]


def test_the_kernels_word_that_there_is_no_such_group_is_enough(monkeypatch):
    kernel(monkeypatch, there=False)
    ps(monkeypatch, " 70    70 S\n")          # an answer from the moment before
    assert cleanroombackuprun._left_of(CHILD) == []


def test_a_group_of_which_only_the_dead_are_left_has_gone(monkeypatch):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, " 71    70 Z\n")
    assert cleanroombackuprun._left_of(CHILD) == []


# What card makes of it at a job's end: "nobody" is the kernel's word, or that of a ps that shows only the dead (gardener's reading of fc5e797, 31 December 2026, mend 4)

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
@pytest.mark.parametrize(("says", "code"), [("", 1), ("ps: something is wrong\n 70 -- S\n", 0), ("  1     1 Ss\n", 0)], ids=["ps failed", "not to be read", "not shown"])
def test_a_group_that_ps_does_not_tell_of_is_alive_while_the_kernel_has_it(monkeypatch, says, code):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, says, code)
    assert cardleft.group_alive(70) is True


@WAITING
def test_a_group_that_the_kernel_does_not_have_is_not_alive_whatever_ps_says(monkeypatch):
    kernel(monkeypatch, there=False)
    ps(monkeypatch, " 70    70 S\n")
    assert cardleft.group_alive(70) is False


def test_a_group_of_which_only_the_dead_are_left_is_not_alive(monkeypatch):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, " 71    70 Z\n")
    assert cardleft.group_alive(70) is False


@WAITING
def test_what_a_job_left_is_killed_where_ps_never_answers(monkeypatch, capsys):
    sent = []

    def killpg(_group, number):
        if signal.SIGKILL in sent:
            raise ProcessLookupError
        if number:
            sent.append(number)
    monkeypatch.setattr(os, "killpg", killpg)
    ps(monkeypatch, code=1)
    now = [0.0]
    clock = SimpleNamespace(steady=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds))
    cardjobs.end_leftovers(SimpleNamespace(pid=70), 5, 10, clock)
    assert sent == [signal.SIGTERM, signal.SIGKILL]
    assert "job 5 left processes running" in capsys.readouterr().err
