"""Tier 1: a service file, read as a pure function (Miao task 12; PLAN.md, "card services: service files")."""
import ast
import os
from pathlib import Path

import pytest

from servertools import card

GOOD = """\
# an invented service, for the tests
START=sh -c 'echo up'
STOP=/bin/echo down
HEALTH="/bin/echo" ok
MAINTAINER=film-director-tools
NEEDS=56G
"""




@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_reads_a_service_file():
    assert card.parse_service(GOOD, "alpha") == {
        "name": "alpha", "start": ["sh", "-c", "echo up"], "stop": ["/bin/echo", "down"], "health": ["/bin/echo", "ok"],
        "maintainer": "film-director-tools", "needs": "56G", "wait": 600, "endpoint": None, "model": None,
        "context": None}


def test_needs_is_optional():
    assert card.parse_service(GOOD.replace("NEEDS=56G\n", ""), "alpha")["needs"] is None


@pytest.mark.parametrize("key", ["START", "STOP", "HEALTH", "MAINTAINER"])
def test_refuses_a_file_without_one_of_the_four(key):
    text = "".join(line + "\n" for line in GOOD.splitlines() if not line.startswith(key + "="))
    with pytest.raises(card.CardError) as caught:
        card.parse_service(text, "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, f"card: service alpha: alpha.conf has no {key}: a service file needs START, STOP, HEALTH and MAINTAINER")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_refuses_an_unknown_key_naming_its_line():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD.replace("NEEDS=56G", "COLOUR=red"), "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, ("card: service alpha: alpha.conf line 6: unknown setting 'COLOUR': a service file has START, STOP, "
             "HEALTH, MAINTAINER, NEEDS, WAIT, ENDPOINT, MODEL and CONTEXT"))


def test_refuses_a_line_that_is_not_key_and_value():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD + "just words\n", "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, "card: service alpha: alpha.conf line 7: not KEY=value: 'just words'")


@pytest.mark.parametrize("line", ["START=", "STOP=  ", "MAINTAINER="])
def test_refuses_an_empty_value(line):
    key = line.split("=")[0]
    text = "".join((line if raw.startswith(key + "=") else raw) + "\n" for raw in GOOD.splitlines())
    with pytest.raises(card.CardError) as caught:
        card.parse_service(text, "alpha")
    assert (caught.value.code, caught.value.message) == (129, f"card: service alpha: alpha.conf: {key} is empty")


def test_refuses_a_command_that_cannot_be_split_into_words():
    with pytest.raises(card.CardError) as caught:
        card.parse_service(GOOD.replace("STOP=/bin/echo down", "STOP=/bin/echo 'down"), "alpha")
    assert (caught.value.code, caught.value.message) == (
        129, ("card: service alpha: alpha.conf line 3: STOP: \"/bin/echo 'down\" cannot be split into words: "
              "No closing quotation"))


def test_card_conf_takes_a_services_folder():
    assert card.parse_conf("OWNER=ana\nSERVICES=services\n")["SERVICES"] == "services"


def test_card_conf_names_services_among_its_settings():
    with pytest.raises(card.CardError) as caught:
        card.parse_conf("OWNER=ana\nOWENR=bo\n")
    assert (caught.value.code, caught.value.message) == (
        120, ("card: card.conf line 2: unknown setting 'OWENR': the settings are OWNER, SHORT, GRACE, FREE, MEMORY, "
             "SHUTDOWN, SHUTDOWN_CANCEL and SERVICES"))


def test_no_service_function_is_over_30_lines_with_its_docstring():
    """The task's rule, for the functions it brings in (six older functions in card.py are longer)."""
    modules = [path for path in Path(card.__file__).parent.glob("card*.py") if path.name != "cardview.py"]
    tree = ast.Module(body=[node for path in modules for node in ast.parse(path.read_text(encoding="utf-8")).body],
                      type_ignores=[])
    long = [f"{node.name} ({node.end_lineno - node.lineno + 1} lines)" for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and "service" in node.name and node.end_lineno - node.lineno >= 30]
    assert long == []
