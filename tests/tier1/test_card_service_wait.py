"""Tier 1: a service file's WAIT, how long card waits for HEALTH to answer after START (Miao task 14b, part 1;
Settled 61 (b); PLAN.md, "card services: loading around a job"). Optional, in card's durations; 10m if not given."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import card

GOOD = """\
# an invented service, for the tests
START=sh -c 'echo up'
STOP=/bin/echo down
HEALTH="/bin/echo" ok
MAINTAINER=film-director-tools
NEEDS=56G
"""


def test_wait_is_ten_minutes_when_the_file_gives_none():
    assert card.parse_service(GOOD, "alpha")["wait"] == 600


@pytest.mark.parametrize(("given", "seconds"), [("20m", 1200), ("90s", 90), ("1h", 3600), ('"45s"', 45),
                                                ("2.5m", 150)])
def test_wait_is_read_as_a_duration(given, seconds):
    assert card.parse_service(GOOD + f"WAIT={given}\n", "alpha")["wait"] == seconds


@pytest.mark.parametrize("given", ["soon", "10", "0m", "-5m", "5 minutes"])
def test_refuses_a_wait_that_is_not_a_duration_naming_its_line(given):
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + f"WAIT={given}\n", "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, (f"card: service alpha: alpha.conf line 7: WAIT: '{given}' is not a duration: give a number and s, m "
              "or h, such as 90s, 45m or 2h"))


def test_refuses_an_empty_wait():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + "WAIT=\n", "alpha")
    assert (caught.value.code, caught.value.message) == (129, "card: service alpha: alpha.conf: WAIT is empty")
