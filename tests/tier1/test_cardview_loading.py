"""Tier 1: card-view's llama-swap line (Settled 185 and PLAN.md "card-view: the loading line"; model-manager's mail of
17:30Z, Squirrel's yes). A server setting `llama_swap` is a command that prints llama-swap's /running (read only); the
look reads it, the page shows one line beside the card's own, and says since when it saw that state. NOW is 08:00Z."""
import json
import subprocess

import pytest
from test_cardview_page import NOW, answer, empty_status, view

from servertools import cardview

RUNNING = ["curl", "-s", "-m", "3", "http://127.0.0.1:8090/running"]
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


def running(*models):
    """What llama-swap's /running prints for models given as (name, state)."""
    return json.dumps({"running": [{"model": name, "state": state, "cmd": "llama-server", "proxy": "x", "ttl": 900}
                                   for name, state in models]})


def with_llama(text, **kept):
    """What the server prints for one look when the settings have a llama_swap line: card's parts, then the mark and
    llama-swap's answer."""
    return answer(**kept) + f"{cardview.LLAMA_MARK}\n{text}\n"


@WAITING
def test_the_command_asks_llama_swap_last_and_quotes_each_word():
    command = cardview.remote_command({"card": ["card"], "processes": None, "llama_swap": RUNNING})
    assert command.endswith("echo @@llama-swap@@; curl -s -m 3 http://127.0.0.1:8090/running")


@WAITING
def test_awkward_words_of_the_llama_swap_command_arrive_whole(tmp_path):
    record = tmp_path / "record"
    awkward = ["it's", "a b", "$HOME `id`", "back\\slash", "Zoë"]
    script = tmp_path / "args"
    script.write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s|" "$a"; done > "{record}"\n', encoding="utf-8")
    script.chmod(0o755)
    server = {"card": ["true"], "processes": None, "llama_swap": [str(script), *awkward]}
    subprocess.run(["sh", "-c", cardview.remote_command(server)], capture_output=True, check=False)
    assert record.read_text(encoding="utf-8") == "|".join(awkward) + "|"


def test_without_a_llama_swap_line_the_command_asks_nothing_of_it():
    for server in ({"card": ["card"], "processes": None}, {"card": ["card"], "processes": None, "llama_swap": None}):
        command = cardview.remote_command(server)
        assert "llama" not in command
        assert command.count(cardview.MARK) == 2


@WAITING
def test_a_model_starting_and_a_model_ready_are_read_in_the_order_given():
    look = cardview.read_answer(with_llama(running(("q27-fp8", "starting"), ("whisper", "ready"))), "")
    assert look["loading"] == [("q27-fp8", "starting"), ("whisper", "ready")]


@WAITING
def test_nothing_loaded_is_an_empty_list_and_the_rest_of_the_look_is_still_read():
    look = cardview.read_answer(with_llama(running(), processes="77, 12 MiB\n", commands=" 77 x y\n"), "")
    assert look["loading"] == []
    assert look["processes"] == [{"pid": 77, "memory": "12 MiB", "command": "x y"}]
    assert look["status"] == empty_status() and look["uptime"] == 93784.51


def test_no_llama_swap_mark_means_no_loading_key_at_all():
    assert "loading" not in cardview.read_answer(answer(), "")


@WAITING
@pytest.mark.parametrize("text", ["", "curl: (7) Failed to connect", "[]", '{"running": 5}', '{"other": []}',
                                  '{"running": [{"model": 7, "state": "ready"}]}', '{"running": [{"state": "ready"}]}'])
def test_an_answer_that_is_not_llama_swaps_running_is_false_not_an_error(text):
    look = cardview.read_answer(with_llama(text), "")
    assert look["loading"] is False and look["problem"] is None


def card_html(*loading, seen=None, **given):
    look = cardview.read_answer(answer(), "")
    look["loading"] = loading[0] if loading and not isinstance(loading[0], tuple) else list(loading)
    if seen is not None:
        look["loading_seen"] = seen
    return view(look, **given)


def test_the_view_has_no_llama_swap_line_without_a_llama_swap_setting():
    assert "llama-swap" not in view(cardview.read_answer(answer(), ""))


@WAITING
def test_a_model_starting_is_said_to_be_loading_and_a_model_ready_ready():
    assert '<span class="label">llama-swap</span><span class="what">q27-fp8 loading</span>' in card_html(
        ("q27-fp8", "starting"))
    assert ">whisper ready</span>" in card_html(("whisper", "ready"))


@WAITING
def test_two_models_are_on_one_line_and_another_state_is_said_in_its_own_word():
    html = card_html(("q27-fp8", "starting"), ("whisper", "stopping"))
    assert ">q27-fp8 loading, whisper stopping</span>" in html


@WAITING
def test_nothing_loaded_and_not_answering_are_each_said_plainly_never_as_an_error():
    assert ">nothing loaded</span>" in card_html([])
    html = card_html(False)
    assert ">not answering</span>" in html
    assert 'class="problem"' not in html


@WAITING
def test_the_line_says_since_when_the_state_was_first_seen():
    html = card_html(("q27-fp8", "starting"), seen={("q27-fp8", "starting"): NOW - 120})
    assert ">q27-fp8 loading, seen since 07:58Z</span>" in html


@WAITING
def test_a_model_name_is_escaped_on_the_page():
    html = card_html(("<b>x</b>", "ready"))
    assert "&lt;b&gt;x&lt;/b&gt; ready" in html and "<b>x</b>" not in html


def test_when_card_failed_the_page_has_no_card_section_and_so_no_llama_swap_line():
    look = cardview.read_answer(answer(card_code=3), "")
    look["loading"] = [("q27-fp8", "ready")]
    assert "llama-swap" not in view(look)


def settings_and_server(command=RUNNING):
    return ({"known_hosts": "known_hosts"},
            {"address": "203.0.113.7", "user": "root", "key": "k", "port": 22, "card": ["card"], "processes": None,
             "llama_swap": command})


def panel_answering(*stdouts, times):
    """A Panel whose ssh gives each of stdouts in turn, with its clock giving each of times in turn."""
    given, clock = iter(stdouts), iter(times)

    def run(argv, **more):
        return subprocess.CompletedProcess(argv, 0, next(given), "")
    settings, server = settings_and_server()
    return cardview.Panel(settings, "gex", server, lambda: next(clock), run=run)


@WAITING
def test_the_panel_says_since_when_it_first_saw_a_state_and_starts_afresh_when_the_state_changes():
    first = with_llama(running(("q27-fp8", "starting")))
    ready = with_llama(running(("q27-fp8", "ready")))
    panel = panel_answering(first, first, ready, ready, times=[NOW, NOW + 60, NOW + 120, NOW + 180])
    assert "q27-fp8 loading, seen since 08:00Z" in panel.view()
    assert "q27-fp8 loading, seen since 08:00Z" in panel.view()
    assert "q27-fp8 ready, seen since 08:02Z" in panel.view()
    assert "q27-fp8 ready, seen since 08:02Z" in panel.view()


@WAITING
def test_a_model_that_goes_and_returns_is_seen_since_its_return():
    there, gone = with_llama(running(("m", "ready"))), with_llama(running())
    panel = panel_answering(there, gone, there, times=[NOW, NOW + 60, NOW + 120])
    panel.view()
    assert "nothing loaded" in panel.view()
    assert "m ready, seen since 08:02Z" in panel.view()
