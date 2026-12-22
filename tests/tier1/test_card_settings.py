"""Tier 1: card's durations and its card.conf, read as pure functions."""

import pytest

from servertools import card


@pytest.mark.parametrize(
    "text, seconds",
    [("90s", 90), ("45m", 2700), ("2h", 7200), ("1h", 3600), ("0.5h", 1800)],
)
def test_reads_a_duration_as_a_number_and_a_unit(text, seconds):
    assert card.parse_duration(text) == seconds


@pytest.mark.parametrize("text", ["", "5", "5d", "-1m", "0m", "m", "2 h", "1e3s", "nans"])
def test_refuses_a_duration_that_is_not_a_positive_number_and_s_m_or_h(text):
    with pytest.raises(card.CardError) as caught:
        card.parse_duration(text)
    assert caught.value.message == (
        f"card: '{text}' is not a duration: give a number and s, m or h, such as 90s, 45m or 2h"
    )


def test_reads_the_owner_and_gives_the_defaults_for_short_and_grace():
    assert card.parse_conf("OWNER=ana\n") == {"OWNER": "ana", "SHORT": 1800, "GRACE": 60}


def test_reads_comments_blank_lines_quotes_and_given_durations():
    text = '# who comes first\n\nOWNER="Zoë Ł"\nSHORT = 10m\nGRACE=\'5s\'  \n'
    assert card.parse_conf(text) == {"OWNER": "Zoë Ł", "SHORT": 600, "GRACE": 5}


def test_refuses_a_conf_with_no_owner():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("SHORT=10m\n")
    assert (caught.value.code, caught.value.message) == (
        120,
        "card: card.conf names no OWNER: add a line OWNER=NAME, the name whose commands come first",
    )


@pytest.mark.xfail(strict=True, reason="waiting for the code: HOLDERS is a setting of card.conf (card free, Request 29)")
def test_refuses_an_unknown_setting_naming_its_line():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("OWNER=ana\nOWENR=bo\n")
    assert (caught.value.code, caught.value.message) == (
        120,
        ("card: card.conf line 2: unknown setting 'OWENR': the settings are OWNER, SHORT, GRACE, FREE, MEMORY, SHUTDOWN, "
        "SHUTDOWN_CANCEL, SERVICES, LONG_WINDOW, SCOPE, WORK_DISK and HOLDERS"),
    )


def test_refuses_a_line_that_is_not_key_equals_value():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("OWNER ana\n")
    assert caught.value.message == "card: card.conf line 1: not KEY=value: 'OWNER ana'"


def test_refuses_a_setting_whose_duration_is_wrong_naming_it():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("OWNER=ana\nGRACE=soon\n")
    assert (caught.value.code, caught.value.message) == (
        120,
        ("card: card.conf line 2: GRACE: 'soon' is not a duration: give a number and s, m or h, "
         "such as 90s, 45m or 2h"),
    )
