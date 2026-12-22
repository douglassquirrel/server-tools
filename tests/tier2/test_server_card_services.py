"""Tier 2: server-card passes card's services and cancel-stop verbs on (Miao task 16; PLAN.md, "server-card")."""

import pytest

from servertools import servercard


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


@pytest.mark.xfail(strict=True, reason="waiting for the code: free is a verb of server-card (Request 29)")
def test_a_verb_card_does_not_have_is_refused_naming_services_and_cancel_stop(site, capfd):
    assert server_card("start") == 2
    assert capfd.readouterr().err.splitlines()[-1] == (
        "server-card: 'start' is not a verb of card: the verbs are status, reserve, release, run, "
        "wait, usage, stop, services, cancel-stop, window, free, install and bundle")
    assert site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code: free is a verb of server-card (Request 29)")
def test_help_names_services_and_cancel_stop(capfd):
    assert server_card("--help") == 0
    out = capfd.readouterr().out
    assert "usage, stop, services, cancel-stop, window, free, install, bundle) on the server" in " ".join(out.split())


def test_cancel_stop_is_cards_cancel_stop_on_the_server(site, capfd):
    site.card_state()
    assert server_card("cancel-stop", "--who", "local-llm-trial") == 0
    assert capfd.readouterr().out == "card: no server stop is planned.\n"
    [call] = site.ssh_calls()
    assert call[-1].endswith(" cancel-stop --who local-llm-trial")


def test_window_is_cards_window_on_the_server(site, capfd):
    site.card_state()
    assert server_card("window", "open") == 121
    assert capfd.readouterr().err == (
        "card: card.conf has no LONG_WINDOW: add a line LONG_WINDOW=HH:MM-HH:MM (UTC), such as 00:00-06:30.\n")
    [call] = site.ssh_calls()
    assert call[-1].endswith(" window open")
