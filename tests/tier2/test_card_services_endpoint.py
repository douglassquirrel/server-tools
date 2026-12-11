"""Tier 2: card services and services --check with a service file's ENDPOINT, MODEL and CONTEXT (Miao task 42; Settled 76;
PLAN.md, "card services: ENDPOINT, MODEL and CONTEXT"; model-manager-tools' Request 02).

The services are invented; their commands are sh and echo. Nothing here starts a service."""
import json
import os

import pytest
from conftest import card_main

BASE = "START=sh -c 'echo up'\nSTOP=/bin/echo down\nHEALTH=/bin/echo ok\nMAINTAINER=model-manager-tools\n"
LINES = "ENDPOINT=http://127.0.0.1:8000/v1/chat/completions\nMODEL=Qwen/Qwen-27B FP8\nCONTEXT=131072\n"
COMMANDS = {"start": ["sh", "-c", "echo up"], "stop": ["/bin/echo", "down"], "health": ["/bin/echo", "ok"]}


@pytest.fixture
def services(folder):
    """A SERVICES folder in card's folder, named in card.conf: alpha with all three lines, beta with none, gamma with
    MODEL alone."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name, text in (("alpha", BASE + LINES), ("beta", BASE), ("gamma", BASE + "MODEL=small\n")):
        write(path, name, text)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def write(path, name, text):
    (path / f"{name}.conf").write_text(text, encoding="utf-8")
    os.chmod(path / f"{name}.conf", 0o644)


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_lists_each_line_given_after_health(clock, folder, services, capsys):
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == (
        "alpha (model-manager-tools)\n"
        "  start: sh -c 'echo up'\n"
        "  stop: /bin/echo down\n"
        "  health: /bin/echo ok\n"
        "  endpoint: http://127.0.0.1:8000/v1/chat/completions\n"
        "  model: Qwen/Qwen-27B FP8\n"
        "  context: 131072 tokens\n"
        "beta (model-manager-tools)\n"
        "  start: sh -c 'echo up'\n"
        "  stop: /bin/echo down\n"
        "  health: /bin/echo ok\n"
        "gamma (model-manager-tools)\n"
        "  start: sh -c 'echo up'\n"
        "  stop: /bin/echo down\n"
        "  health: /bin/echo ok\n"
        "  model: small\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_json_gives_endpoint_model_and_context_and_null_where_not_given(clock, folder, services, capsys):
    assert card(clock, folder, "services", "--json") == 0
    common = {"maintainer": "model-manager-tools", "needs": None, "wait": 600, **COMMANDS}
    assert json.loads(capsys.readouterr().out) == {
        "services": [
            {"name": "alpha", **common, "endpoint": "http://127.0.0.1:8000/v1/chat/completions",
             "model": "Qwen/Qwen-27B FP8", "context": 131072},
            {"name": "beta", **common, "endpoint": None, "model": None, "context": None},
            {"name": "gamma", **common, "endpoint": None, "model": "small", "context": None}],
        "unusable": []}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_check_passes_a_file_with_all_three(clock, folder, services, capsys):
    assert card(clock, folder, "services", "--check", "alpha") == 0
    assert capsys.readouterr().out == (
        "card: service alpha: the file is right, and its programs are there (sh, /bin/echo, /bin/echo).\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_a_context_that_is_no_number_makes_the_file_unusable_naming_the_setting(clock, folder, services, capsys):
    write(services, "delta", BASE + "CONTEXT=lots\n")
    assert card(clock, folder, "services") == 129
    assert ("delta: cannot be used: delta.conf line 5: CONTEXT: 'lots' is not a whole number of tokens: give one such "
            "as 131072\n") in capsys.readouterr().out
    assert card(clock, folder, "services", "--json") == 129
    assert json.loads(capsys.readouterr().out)["unusable"] == [
        {"name": "delta", "why": "delta.conf line 5: CONTEXT: 'lots' is not a whole number of tokens: give one such as "
                                 "131072"}]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_check_of_a_bad_context_is_129_naming_the_setting(clock, folder, services, capsys):
    write(services, "delta", BASE + "CONTEXT=lots\n")
    assert card(clock, folder, "services", "--check", "delta") == 129
    assert capsys.readouterr().err == (
        "card: service delta: delta.conf line 5: CONTEXT: 'lots' is not a whole number of tokens: give one such as "
        "131072\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 42)")
def test_check_of_an_endpoint_that_is_no_url_is_129_naming_the_setting(clock, folder, services, capsys):
    write(services, "delta", BASE + "ENDPOINT=localhost:8000\n")
    assert card(clock, folder, "services", "--check", "delta") == 129
    assert capsys.readouterr().err == (
        "card: service delta: delta.conf line 5: ENDPOINT: 'localhost:8000' is not a URL: give one beginning http:// "
        "or https://\n")
