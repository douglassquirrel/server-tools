"""Tier 1: a service file's SANDBOX line, read as a pure function (model-manager's Request 49; PLAN.md, "server-boot mount, server-boot add
--sandbox, card's SANDBOX= and run --no-output"). `SANDBOX=casual` names a set (servertools/sandboxset.py); whether its file is there is a
tier-2 matter (test_card_sandbox.py). The key is in the parsed service only when the file has the line, so the services of the other tests
keep the shape they have."""
import pytest

from servertools import card

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

GOOD = """\
START=sh -c 'echo up'
STOP=/bin/echo down
HEALTH="/bin/echo" ok
MAINTAINER=film-director-tools
"""


@WAITING
def test_reads_the_sandbox_line():
    assert card.parse_service(GOOD + "SANDBOX=casual\n", "alpha")["sandbox"] == "casual"


def test_without_the_line_the_parsed_service_has_no_sandbox_key():
    assert "sandbox" not in card.parse_service(GOOD, "alpha")


@WAITING
@pytest.mark.parametrize("value", ["Casual", "-a", "a b", "a/b", "../x", "x" * 41, "a_b"])
def test_refuses_a_sandbox_that_is_no_set_name(value):
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + f"SANDBOX={value}\n", "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, (f"card: service alpha: alpha.conf line 5: SANDBOX: '{value}' is not a sandbox set name: give 1 to 40 of a-z, 0-9 and -, "
              "beginning with a letter or digit"))


@WAITING
def test_refuses_an_empty_sandbox():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + "SANDBOX=\n", "alpha")
    assert (caught.value.code, caught.value.message) == (129, "card: service alpha: alpha.conf: SANDBOX is empty")


@WAITING
def test_the_unknown_setting_message_names_sandbox_too():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + "COLOUR=red\n", "alpha")
    assert caught.value.message == ("card: service alpha: alpha.conf line 5: unknown setting 'COLOUR': a service file has START, STOP, "
                                   "HEALTH, MAINTAINER, NEEDS, WAIT, ENDPOINT, MODEL, CONTEXT and SANDBOX")
