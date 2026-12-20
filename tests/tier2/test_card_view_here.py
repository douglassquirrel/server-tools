"""Tier 2: card-view --here and the llama-swap line, against the real card on a folder here and the stand-in
llama-swap command (tests/stubs/llama-running); no ssh is called in here mode (Settled 185)."""
import io
import json
import subprocess
import sys

import pytest
from conftest import STUBS, other_job
from test_card_view import CARD_VIEW, asking, card_view, clock

from servertools import cardview

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
RUNNING = json.dumps({"running": [{"model": "q27-fp8", "state": "starting", "cmd": "x", "proxy": "y", "ttl": 900}]})


def here(site, *argv, serve=None, token="the-token"):
    out, err = io.StringIO(), io.StringIO()
    code = cardview.main(["--here", "--dir", str(site.queue), "--port", "0", "--no-open", *argv], out, err,
                         token=token, serve=serve, clock=clock)
    return code, out.getvalue(), err.getvalue()


@WAITING
def test_here_serves_the_queue_read_from_card_on_this_machine_with_no_ssh(site, stand_in_process):
    site.card_state(jobs=[other_job(7, stand_in_process)])
    before = (site.queue / "state.json").read_text(encoding="utf-8")
    serve, answers = asking("/?t=the-token", "/view?t=the-token")
    code, out, err = here(site, serve=serve)
    assert (code, err) == (0, "")
    assert "card-view is serving this machine's card at http://127.0.0.1:" in out
    assert answers[1][0] == 200 and "this machine" in answers[1][1] and "Running" in answers[1][1]
    assert site.ssh_calls() == []
    assert (site.queue / "state.json").read_text(encoding="utf-8") == before


@WAITING
def test_here_shows_the_llama_swap_line_from_its_command(site, tmp_path, monkeypatch):
    running = tmp_path / "running.json"
    running.write_text(RUNNING, encoding="utf-8")
    monkeypatch.setenv("CARD_VIEW_TEST_RUNNING", str(running))
    site.card_state()
    serve, answers = asking("/view?t=the-token")
    here(site, "--llama-swap", str(STUBS / "llama-running"), serve=serve)
    assert ">q27-fp8 loading, seen since 08:00Z</span>" in answers[0][1]


@WAITING
def test_here_with_llama_swap_not_answering_says_so_on_the_page(site, monkeypatch):
    monkeypatch.delenv("CARD_VIEW_TEST_RUNNING", raising=False)
    site.card_state()
    serve, answers = asking("/view?t=the-token")
    here(site, "--llama-swap", str(STUBS / "llama-running"), serve=serve)
    assert ">not answering</span>" in answers[0][1]


@WAITING
def test_here_without_a_card_folder_shows_what_card_said(site):
    (site.queue / "card.conf").unlink()
    serve, answers = asking("/view?t=the-token")
    here(site, serve=serve)
    assert "card status failed (exit 120): card: there is no card.conf in" in answers[0][1]


@WAITING
def test_here_refuses_when_the_card_beside_it_is_missing(site, monkeypatch, tmp_path):
    monkeypatch.setattr(cardview, "CARD_PROGRAM", tmp_path / "no card")
    code, out, err = here(site)
    assert (code, out) == (160, "")
    assert err == f"card-view: --here: there is no card program at {tmp_path / 'no card'}\n"


@WAITING
def test_here_opens_no_browser_where_there_is_no_open_program(site, monkeypatch):
    site.card_state()
    monkeypatch.setattr(cardview.shutil, "which", lambda name: None)
    out, err = io.StringIO(), io.StringIO()
    serve, _ = asking("/view?t=the-token")
    code = cardview.main(["--here", "--dir", str(site.queue), "--port", "0"], out, err, token="t", serve=serve,
                         clock=clock)
    assert (code, err.getvalue()) == (0, "")


@WAITING
def test_the_llama_swap_setting_shows_its_line_through_ssh_too(site, tmp_path, monkeypatch):
    running = tmp_path / "running.json"
    running.write_text(RUNNING.replace("starting", "ready"), encoding="utf-8")
    monkeypatch.setenv("CARD_VIEW_TEST_RUNNING", str(running))
    site.card_state()
    site.settings.write_text(site.settings.read_text(encoding="utf-8") + f"llama_swap = {STUBS / 'llama-running'}\n",
                             encoding="utf-8")
    serve, answers = asking("/view?t=the-token")
    card_view(site, serve=serve)
    assert ">q27-fp8 ready, seen since 08:00Z</span>" in answers[0][1]


@WAITING
def test_help_names_the_here_flags():
    done = subprocess.run([sys.executable, CARD_VIEW, "--help"], capture_output=True, text=True, check=False)
    for word in ("--here", "--dir", "--processes", "--llama-swap", "llama_swap", "this machine"):
        assert word in done.stdout
