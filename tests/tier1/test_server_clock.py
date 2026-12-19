"""Tier 1: the box's clock as one line to note (qiang's mail of 19 December 2026, 12:14Z; Settled 163): the time in UTC, the time zone and whether
network time is on, read from one answer. Never ok or not ok: the box's clock is set by hand, so the line is for the person to read."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverclock
from servertools.serverreport import Check


def answer(time="2026-12-19 12:23:15", settings=("Timezone=UTC", "NTP=no"), end=True):
    """An answer to serverclock.READ inside the longer text of another command's."""
    lines = ["@@cpu@@ some cpu", "@@clock@@", time, "@@clockset@@", *settings]
    if end:
        lines.append("@@clock_end@@")
    return "\n".join(lines) + "\n@@other@@\nsomething else\n"


def test_the_read_asks_for_the_time_and_the_settings_and_ends_with_its_own_marker():
    for word in ("@@clock@@", "date -u", "@@clockset@@", "timedatectl show -p Timezone -p NTP", "@@clock_end@@"):
        assert word in serverclock.READ


def test_the_answer_is_read_into_facts():
    assert serverclock.read_clock(answer()) == {"time": "2026-12-19 12:23:15", "timezone": "UTC", "ntp": "no"}


def test_an_answer_cut_short_is_no_facts():
    assert serverclock.read_clock(answer(end=False)) is None
    assert serverclock.read_clock("") is None


def test_what_cannot_be_read_is_empty_in_the_facts():
    assert serverclock.read_clock(answer(time="", settings=())) == {"time": "", "timezone": "", "ntp": ""}


def test_the_line_says_the_time_the_zone_and_network_time_off():
    assert serverclock.clock_checks(serverclock.read_clock(answer())) == [
        Check("the time (UTC)", "", "2026-12-19 12:23:15 UTC; time zone UTC; network time off", "to note")]


def test_network_time_on_and_another_zone_are_said_as_they_are():
    facts = serverclock.read_clock(answer(settings=("Timezone=Europe/London", "NTP=yes")))
    assert serverclock.clock_checks(facts)[0].found == "2026-12-19 12:23:15 UTC; time zone Europe/London; network time on"


def test_what_is_not_known_is_said_not_known():
    facts = serverclock.read_clock(answer(settings=()))
    assert serverclock.clock_checks(facts)[0].found == "2026-12-19 12:23:15 UTC; time zone not known; network time not known"


def test_a_clock_that_could_not_be_read_is_said_so_and_is_still_only_noted():
    facts = serverclock.read_clock(answer(time="", settings=()))
    assert serverclock.clock_checks(facts) == [Check("the time (UTC)", "", "not known: the clock could not be read", "to note")]
