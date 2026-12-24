"""Tier 1: trying again after a lost connection (reconnect.py): the pauses, the giving up, a Mac that slept, and the words. PLAN.md, "Request 17"."""
import pytest

from servertools import reconnect

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
FIREWALL = (" If this Mac has changed networks, the server's firewall may be keeping it out (vmiao-server let-me-in, for a server on AWS; for any other, "
            "a rule for the Mac's new address).")


class Clock:
    """A clock that moves only when it is slept on, or put forward by a test."""

    def __init__(self):
        self.time, self.slept = 1000.0, []

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.time += seconds


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def said():
    return []


@pytest.fixture
def link(clock, said):
    return reconnect.Link("server-card", "ning", clock, said.append)


def lose(link, times):
    return [link.lost() for _ in range(times)]


def test_the_pauses_grow_and_then_stay(link, clock):
    assert lose(link, 6) == [True] * 6
    assert clock.slept == [5, 10, 20, 30, 30, 30]


def test_the_first_loss_is_said_and_the_second_names_the_firewall(link, said):
    lose(link, 2)
    assert said == ["server-card: the connection to ning was lost: trying again in 5s.",
                    "server-card: ning does not answer yet, after 5s: trying again in 10s." + FIREWALL]


def test_after_the_second_only_each_tenth_try_is_said(link, said):
    lose(link, 21)
    assert len(said) == 4
    assert said[2] == "server-card: ning does not answer yet, after 3m: trying again in 30s."      # the 10th: 5+10+20+30*6 = 215 s
    assert said[3] == "server-card: ning does not answer yet, after 8m: trying again in 30s."      # the 20th: 515 s


def test_the_time_a_try_itself_takes_counts(link, clock, said):
    link.lost()
    clock.time += 30          # ssh gave up connecting after 30 s
    link.lost()
    assert said[1].startswith("server-card: ning does not answer yet, after 35s: ")


def test_giving_up_after_half_an_hour_with_no_pause_first(link, clock, said):
    answers = []
    while not answers or answers[-1]:
        answers.append(link.lost())
    assert 1800 <= link.down_for < 1830
    assert clock.time - 1000 == link.down_for          # the last answer, False, came with no sleep after it
    assert said[-1] == "server-card: no connection to ning for 30m: giving up."
    assert answers.count(False) == 1


def test_a_mac_that_slept_does_not_give_up_for_it(link, clock):
    link.lost()
    clock.time += 7 * 3600
    assert link.lost() is True
    assert link.down_for == 120


def test_back_says_how_long_it_was_gone_and_begins_afresh(link, clock, said):
    lose(link, 3)
    clock.time += 1
    link.back()
    assert said[-1] == "server-card: connected to ning again, after 36s."
    assert (link.down_for, link.tries) == (None, 0)
    assert link.lost() is True
    assert clock.slept[-1] == 5
    assert said[-1] == "server-card: the connection to ning was lost: trying again in 5s."


def test_back_with_nothing_lost_says_nothing(link, said):
    link.back()
    link.back()
    assert said == []


def test_a_long_time_connected_does_not_count_as_down(link, clock):
    link.back()
    clock.time += 5000
    link.lost()
    assert link.down_for == 0
