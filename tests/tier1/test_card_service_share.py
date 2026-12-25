"""Tier 1: `SHARE=N` in a service file: how many jobs may use the service at once (PLAN.md, "card run --shares SERVICE"; Settled 267)."""
import pytest

from servertools import cardservices
from servertools.cardbase import CardError

WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
FILE = "START=a\nSTOP=b\nHEALTH=c\nMAINTAINER=film\n"


@WAITS
@pytest.mark.parametrize("given, number", [("1", 1), ("7", 7), ('"12"', 12)])
def test_the_number_is_read(given, number):
    assert cardservices.parse_service(f"{FILE}SHARE={given}\n", "flash")["share"] == number


def test_a_file_without_it_says_nothing_of_it():
    assert "share" not in cardservices.parse_service(FILE, "flash")


@WAITS
@pytest.mark.parametrize("given", ["0", "-1", "1.5", "many", "7 jobs", "٧"])
def test_what_is_no_number_of_jobs_is_refused(given):
    with pytest.raises(CardError) as refused:
        cardservices.parse_service(f"{FILE}SHARE={given}\n", "flash")
    assert (refused.value.code, refused.value.message) == (
        129, f"card: service flash: flash.conf line 5: SHARE: '{given}' is not a number of jobs: give how many may use it at once, such as 7")


@WAITS
def test_the_part_about_services_says_that_a_job_shares():
    assert cardservices.services_part({"uses": ["flash"], "shares": "flash", "share_most": 7, "keeps": ["voice"]}) == "shares flash (at most 7 at once); keeps voice"
