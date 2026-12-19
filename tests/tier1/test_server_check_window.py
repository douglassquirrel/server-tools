"""Tier 1: server-setup check says when a machine's set-up window is open, and that it is past its limit (qiang's Request 11, item 3; Settled 147, step 4;
open question 92: a reminder, not a stop). With no record of a window, or a closed one, check says what it always said."""
import subprocess

import pytest

from servertools import serverfacts

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
ANSWER = """\
@@smi@@ 0
Example RTX 9, 97887 MiB, 595.112.07, 600.00 W
@@licence@@
Dual MIT/GPL
@@packages@@
nvidia-driver-595-server-open hi
@@kernel@@
7.0.0-48-generic
595.112.07
595.112.07
@@reboot@@
"""
OPEN = "opened=2027-01-14T08:00:00Z\nlimit=2027-01-17T08:00:00Z\n"
PAST = "opened=2027-01-10T08:00:00Z\nlimit=2027-01-13T08:00:00Z\n"


def judged(record, now=NOW):
    return serverfacts.judge(serverfacts.read_check(f"{ANSWER}@@window@@\n{record}"), now=now)


def test_an_open_window_is_a_note():
    assert judged(OPEN)[4:] == [("note", "the set-up window is open since 2027-01-14T08:00:00Z, to be closed by 2027-01-17T08:00:00Z")]


def test_a_window_past_its_limit_fails_the_check():
    assert judged(PAST)[4:] == [("FAIL", "the set-up window passed its limit at 2027-01-13T08:00:00Z: close the network with network off")]


def test_the_time_now_is_the_clock_s_when_none_is_given():
    assert [judged(record, None)[4][0] for record in (PAST.replace("2027", "2001"), OPEN.replace("2027", "2999"))] == ["FAIL", "note"]


def test_a_record_with_no_limit_or_a_broken_one_fails_the_check():
    for record in ("opened=2027-01-14T08:00:00Z\n", "opened=2027-01-14T08:00:00Z\nlimit=soon\n"):
        assert judged(record)[4:] == [("FAIL", "the set-up window's record has no limit that can be read")]


def test_no_window_or_a_closed_one_adds_no_line():
    assert [len(judged(record)) for record in ("", f"{PAST}closed=2027-01-12T08:00:00Z\n")] == [4, 4]
    assert serverfacts.judge(serverfacts.read_check(ANSWER), now=NOW) == judged("")


def test_the_command_reads_the_record_last_and_does_without_it():
    command = serverfacts.COMMANDS["check"]
    assert command.endswith("echo @@window@@; cat /etc/server-tools/network-window 2>/dev/null; true")
    done = subprocess.run(["sh", "-c", command.partition("echo @@reboot@@")[2]], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout.splitlines()[-1]) == (0, "@@window@@")
