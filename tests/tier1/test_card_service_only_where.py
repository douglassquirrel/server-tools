"""Tier 1: a service file's ONLY_WHERE line, read as a pure function (model-manager-tools' Request 52; PLAN.md, "card services:
`ONLY_WHERE=PATH`, a service offered only where a path is there"). The line names a whole path; whether anything is at it is a tier-2
matter (test_card_only_where.py). The key is in the parsed service only when the file has the line, as `sandbox` is, so the services of
the other tests keep the shape they have."""
import pytest

from servertools import card

GOOD = """\
START=sh -c 'echo up'
STOP=/bin/echo down
HEALTH="/bin/echo" ok
MAINTAINER=model-manager-tools
"""

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


@waiting
def test_reads_the_line_as_a_whole_path():
    assert card.parse_service(GOOD + "ONLY_WHERE=/data/hf/models--Qwen--Q25-72B\n", "alpha")["only_where"] == (
        "/data/hf/models--Qwen--Q25-72B")


def test_without_the_line_the_parsed_service_has_no_only_where_key():
    assert "only_where" not in card.parse_service(GOOD, "alpha")


@waiting
@pytest.mark.parametrize("path", ["/data/my models/q 25", "/data/$HOME/$(id)/`id`", "/data/it's/a \"model\"", "/data/modèle/模型",
                                  "/data/a;b&c|d", "/"])
def test_keeps_the_path_as_text_whatever_is_in_it(path):
    assert card.parse_service(GOOD + f"ONLY_WHERE={path}\n", "alpha")["only_where"] == path


@waiting
def test_takes_one_pair_of_quotes_off_as_for_the_other_lines():
    assert card.parse_service(GOOD + 'ONLY_WHERE="/data/my models/q25"\n', "alpha")["only_where"] == "/data/my models/q25"


@waiting
@pytest.mark.parametrize("value", ["models/q25", "./models", "../models", "~/models", "data/hf/", "$HOME/models"])
def test_refuses_a_value_that_is_not_a_whole_path(value):
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + f"ONLY_WHERE={value}\n", "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, f"card: service alpha: alpha.conf line 5: ONLY_WHERE: '{value}' is not a whole path: give one beginning /")


@waiting
@pytest.mark.parametrize("line", ["ONLY_WHERE=", "ONLY_WHERE=   ", 'ONLY_WHERE=""'])
def test_refuses_an_empty_value(line):
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + line + "\n", "alpha")
    assert (caught.value.code, caught.value.message) == (129, "card: service alpha: alpha.conf: ONLY_WHERE is empty")


@waiting
def test_the_unknown_setting_message_names_only_where_too():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + "COLOUR=red\n", "alpha")
    assert caught.value.message == ("card: service alpha: alpha.conf line 5: unknown setting 'COLOUR': a service file has START, STOP, "
                                   "HEALTH, MAINTAINER, NEEDS, WAIT, ENDPOINT, MODEL, CONTEXT, SANDBOX and ONLY_WHERE")
