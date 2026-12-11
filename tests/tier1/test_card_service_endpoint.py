"""Tier 1: a service file's three optional lines ENDPOINT, MODEL and CONTEXT, where a service answers, the name a request
sends and the context in tokens it was started with (Miao task 42; Settled 76; PLAN.md, "card services: ENDPOINT, MODEL
and CONTEXT")."""
import os

import pytest

from servertools import card

GOOD = """\
# an invented service, for the tests
START=sh -c 'echo up'
STOP=/bin/echo down
HEALTH="/bin/echo" ok
MAINTAINER=model-manager-tools
NEEDS=56G
"""
LINES = "ENDPOINT=http://127.0.0.1:8000/v1/chat/completions\nMODEL=Qwen/Qwen-27B FP8 é\nCONTEXT=131072\n"


def refusal(text):
    with pytest.raises(card.CardError) as caught:
        card.parse_service(text, "alpha")
    return caught.value.code, caught.value.message


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_reads_the_three_lines():
    service = card.parse_service(GOOD + LINES, "alpha")
    assert (service["endpoint"], service["model"], service["context"]) == (
        "http://127.0.0.1:8000/v1/chat/completions", "Qwen/Qwen-27B FP8 é", 131072)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_each_is_optional_and_none_when_not_given():
    service = card.parse_service(GOOD, "alpha")
    assert (service["endpoint"], service["model"], service["context"]) == (None, None, None)
    assert card.parse_service(GOOD + "MODEL=m\n", "alpha")["endpoint"] is None


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_values_are_unquoted_as_the_other_lines_are():
    service = card.parse_service(GOOD + "ENDPOINT=\"https://example.test/v1\"\nMODEL='a model'\n", "alpha")
    assert (service["endpoint"], service["model"]) == ("https://example.test/v1", "a model")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
@pytest.mark.parametrize("given", ["lots", "0", "-5", "131072.5", "128k", "1e5", "0x100", "+5", "²", "١٢٣"])
def test_refuses_a_context_that_is_not_a_whole_number_of_tokens_naming_the_line(given):
    assert refusal(GOOD + f"CONTEXT={given}\n") == (
        129, (f"card: service alpha: alpha.conf line 7: CONTEXT: '{given}' is not a whole number of tokens: give one "
             "such as 131072"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
@pytest.mark.parametrize("given", ["127.0.0.1:8000/v1", "ftp://example.test/", "http//example.test", "HTTP:",
                                   "http://a b", "\"http://a\tb\""])
def test_refuses_an_endpoint_that_is_not_a_url_naming_the_line(given):
    value = given.strip('"')
    assert refusal(GOOD + f"ENDPOINT={given}\n") == (
        129, (f"card: service alpha: alpha.conf line 7: ENDPOINT: '{value}' is not a URL: give one beginning http:// "
             "or https://"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
@pytest.mark.parametrize("line", ["ENDPOINT=", "MODEL=  ", "CONTEXT="])
def test_refuses_an_empty_value(line):
    key = line.split("=")[0]
    assert refusal(GOOD + line + "\n") == (129, f"card: service alpha: alpha.conf: {key} is empty")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_an_unknown_setting_names_all_nine():
    assert refusal(GOOD.replace("NEEDS=56G", "COLOUR=red")) == (
        129, ("card: service alpha: alpha.conf line 6: unknown setting 'COLOUR': a service file has START, STOP, "
              "HEALTH, MAINTAINER, NEEDS, WAIT, ENDPOINT, MODEL and CONTEXT"))
