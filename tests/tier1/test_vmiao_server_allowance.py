"""Tier 1: an OK given ahead for one stop: its time window, and the signature that proves vmiao-server wrote it."""
import argparse
import json

import pytest

from servertools import awsserver

KEY = b"12345678901234567890"
NOW = 1_800_000_000.0


@pytest.mark.parametrize("text, seconds", [("90m", 5400), ("12h", 43200), ("24h", 86400), ("1h", 3600),
                                           ("1440m", 86400)])
def test_reads_a_window_in_minutes_or_hours(text, seconds):
    assert awsserver.within(text) == seconds


@pytest.mark.parametrize("text", ["25h", "1441m", "0m", "0h", "", "12", "h", "1.5h", "-1h", "12 h", "1d"])
def test_refuses_a_window_that_is_not_one_up_to_24_hours(text):
    with pytest.raises(argparse.ArgumentTypeError) as caught:
        awsserver.within(text)
    assert str(caught.value) == f"'{text}' is not a time up to 24 hours: give a number and m or h, such as 90m or 12h"


def allowance(**changes):
    given = {"server": "aws", "given": NOW, "until": NOW + 3600, "reason": "night queue", "how": "dialog"}
    given.update(changes)
    return given


def test_an_ok_signed_with_the_seed_is_taken():
    text = json.dumps(awsserver.signed(allowance(), KEY))
    assert awsserver.check_allowance(text, KEY, "aws", NOW + 60) == allowance()


@pytest.mark.parametrize("change", [{"until": NOW + 7200}, {"server": "other"}, {"reason": "day"},
                                    {"given": NOW - 1}])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_ok_changed_after_it_was_signed_is_refused(change):
    record = awsserver.signed(allowance(), KEY)
    record.update(change)
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.check_allowance(json.dumps(record), KEY, "aws", NOW + 60)
    assert (caught.value.code, caught.value.reason) == (173, "not signed by vmiao-server")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_ok_signed_with_another_seed_is_refused():
    text = json.dumps(awsserver.signed(allowance(), b"another seed, not ours"))
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.check_allowance(text, KEY, "aws", NOW + 60)
    assert caught.value.reason == "not signed by vmiao-server"


@pytest.mark.parametrize("text", ["", "not json", "[]", "{}", json.dumps(allowance())])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_ok_not_in_its_form_is_refused(text):
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.check_allowance(text, KEY, "aws", NOW + 60)
    assert caught.value.reason == "not signed by vmiao-server"


def test_an_ok_for_another_server_is_refused():
    text = json.dumps(awsserver.signed(allowance(server="desk"), KEY))
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.check_allowance(text, KEY, "aws", NOW + 60)
    assert caught.value.reason == "given for server desk"


def test_an_ok_past_its_time_is_refused():
    text = json.dumps(awsserver.signed(allowance(), KEY))
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.check_allowance(text, KEY, "aws", NOW + 3600)
    assert (caught.value.code, caught.value.reason) == (173, "past its time, 2027-01-15T09:00Z")
