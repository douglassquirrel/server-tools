"""Tier 2: server-card passes card's services and cancel-stop verbs on (Miao task 16; PLAN.md, "server-card")."""

import os

import pytest

from servertools import servercard

WAITING_FOR_MIAO = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")


def server_card(*args):
    return servercard.main(list(args))


def test_services_is_cards_services_on_the_server(site, capfd):
    site.card_state()
    assert server_card("services") == 0
    assert capfd.readouterr().out == "No services: card.conf names no SERVICES folder.\n"
    [call] = site.ssh_calls()
    assert call[-1].endswith(" services")


def test_services_check_passes_its_name_on_and_cards_code_back(site, capfd):
    site.card_state()
    assert server_card("services", "--check", "comfyui") == 121
    assert capfd.readouterr().err == "card: there is no service 'comfyui': card.conf names no SERVICES folder\n"
    [call] = site.ssh_calls()
    assert call[-1].endswith(" services --check comfyui")


@WAITING_FOR_MIAO
def test_a_verb_card_does_not_have_is_refused_naming_services_and_cancel_stop(site, capfd):
    assert server_card("start") == 2
    assert capfd.readouterr().err.splitlines()[-1] == (
        "server-card: 'start' is not a verb of card: the verbs are status, reserve, release, run, "
        "wait, usage, stop, services, cancel-stop and install")
    assert site.ssh_calls() == []


@WAITING_FOR_MIAO
def test_help_names_services_and_cancel_stop(capfd):
    assert server_card("--help") == 0
    out = capfd.readouterr().out
    assert "usage, stop, services, cancel-stop, install) on the server" in " ".join(out.split())


def test_cancel_stop_is_cards_cancel_stop_on_the_server(site, capfd):
    site.card_state()
    assert server_card("cancel-stop", "--who", "local-llm-trial") == 0
    assert capfd.readouterr().out == "card: no server stop is planned.\n"
    [call] = site.ssh_calls()
    assert call[-1].endswith(" cancel-stop --who local-llm-trial")
