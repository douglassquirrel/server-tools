"""Tier 1: which processes a group has, as cleanroom backup asks it before it unmounts (gardener's reading of d29290c, 29 December 2026, mend 1): what ps does not say, or says as nobody can read it, is "not known", and never
"there is nobody"; and ps is not waited for without end, as no stop is heard meanwhile."""
import os
import subprocess
from types import SimpleNamespace

import pytest

from servertools import cardleft, cleanroombackuprun

waits = pytest.mark.xfail(strict=True, reason="waiting for the code")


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


@waits
def test_ps_has_some_seconds_and_no_more(monkeypatch):
    given = ps(monkeypatch)
    cardleft.members(70)
    assert given == [5]


@waits
def test_a_ps_that_does_not_answer_is_not_known(monkeypatch):
    def run(argv, **_more):
        raise subprocess.TimeoutExpired(argv, 5)
    monkeypatch.setattr(subprocess, "run", run)
    assert cardleft.members(70) is None


@waits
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


@waits
def test_a_group_that_the_kernel_has_and_ps_does_not_show_has_not_gone(monkeypatch):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, "  1     1 Ss\n")
    assert cleanroombackuprun._left_of(CHILD) == [70]


@waits
def test_the_kernels_word_that_there_is_no_such_group_is_enough(monkeypatch):
    kernel(monkeypatch, there=False)
    ps(monkeypatch, " 70    70 S\n")          # an answer from the moment before
    assert cleanroombackuprun._left_of(CHILD) == []


def test_a_group_of_which_only_the_dead_are_left_has_gone(monkeypatch):
    kernel(monkeypatch, there=True)
    ps(monkeypatch, " 71    70 Z\n")
    assert cleanroombackuprun._left_of(CHILD) == []
