"""Tier 1: card-view's "here" mode (Settled 185; PLAN.md "card-view: here mode"; model-manager's mail of 17:27Z,
Squirrel's yes): card-view run on the server itself looks at card there with no ssh and no settings file, on 127.0.0.1
with a token, read only. NOW is 08:00Z."""
import subprocess
from pathlib import Path

import pytest
from test_cardview_page import NOW, answer

from servertools import cardview

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
def test_here_takes_the_folder_and_two_optional_commands_split_into_words(monkeypatch):
    monkeypatch.delenv("CARD_DIR", raising=False)
    args = cardview.arguments(["--here", "--dir", "/data/card queue", "--processes", "nvidia-smi --x 'a b'",
                               "--llama-swap", "curl -s http://127.0.0.1:8090/running"])
    assert args.here is True and args.dir == "/data/card queue"
    server = cardview.here_server(args)
    assert server["card"] == [str(cardview.CARD_PROGRAM), "--dir", "/data/card queue", ]
    assert server["processes"] == ["nvidia-smi", "--x", "a b"]
    assert server["llama_swap"] == ["curl", "-s", "http://127.0.0.1:8090/running"]
    assert server["address"] == "this machine"


@WAITING
def test_here_without_the_optional_commands_asks_for_neither(monkeypatch):
    monkeypatch.delenv("CARD_DIR", raising=False)
    server = cardview.here_server(cardview.arguments(["--here", "--dir", "/q"]))
    assert server["processes"] is None and server["llama_swap"] is None


@WAITING
def test_the_card_program_is_the_one_beside_card_view():
    assert cardview.CARD_PROGRAM == Path(cardview.__file__).resolve().parent.parent / "card"
    assert cardview.CARD_PROGRAM.is_file()


@WAITING
def test_here_takes_the_folder_from_card_dir_when_dir_is_not_given(monkeypatch):
    monkeypatch.setenv("CARD_DIR", "/data/from env")
    assert cardview.arguments(["--here"]).dir == "/data/from env"


FORM = "(card-view --help shows the form)"
NO_SETTINGS = f"card-view: --here reads no settings file and names no server: leave out --settings and --server {FORM}"
FOR_HERE = (f"card-view: --dir, --processes and --llama-swap are for --here: add --here, or name the server in the "
            f"settings file {FORM}")


def not_split(flag):
    return f"card-view: {flag} \"it's\" cannot be split into words: No closing quotation {FORM}"


@WAITING
@pytest.mark.parametrize("argv, message", [
    (["--here"], f"card-view: --here needs --dir DIR (the folder holding card.conf), or CARD_DIR set to it {FORM}"),
    (["--here", "--dir", "/q", "--settings", "s.conf"], NO_SETTINGS),
    (["--here", "--dir", "/q", "--server", "gex"], NO_SETTINGS),
    (["--dir", "/q"], FOR_HERE),
    (["--processes", "x"], FOR_HERE),
    (["--llama-swap", "x"], FOR_HERE),
    (["--here", "--dir", "/q", "--processes", "it's"], not_split("--processes")),
    (["--here", "--dir", "/q", "--llama-swap", "it's"], not_split("--llama-swap")),
])
def test_here_with_what_does_not_fit_is_refused_with_exit_2(monkeypatch, argv, message):
    monkeypatch.delenv("CARD_DIR", raising=False)
    with pytest.raises(cardview.Refused) as caught:
        cardview.arguments(argv)
    assert (caught.value.code, caught.value.message) == (2, message)


def here_panel(run, times=(NOW,)):
    server = {"address": "this machine", "card": ["card", "--dir", "/q"], "processes": None, "llama_swap": None}
    clock = iter(times)
    return cardview.Panel(None, "this machine", server, lambda: next(clock), run=run, here=True)


@WAITING
def test_a_look_here_runs_the_one_command_in_sh_here_and_not_ssh():
    calls = []

    def run(argv, **given):
        calls.append((argv, given))
        return subprocess.CompletedProcess(argv, 0, answer(), "")
    panel = here_panel(run)
    look = panel.look()
    argv, given = calls[0]
    assert argv == ["sh", "-c", cardview.remote_command(panel.server)]
    assert given["stdin"] == subprocess.DEVNULL and given["timeout"] == 60
    assert look["reachable"] is True and look["status"] is not None


@WAITING
def test_a_look_here_that_exits_255_is_what_the_command_said_not_a_lost_connection():
    def run(argv, **given):
        return subprocess.CompletedProcess(argv, 255, answer(), "")
    assert here_panel(run).look()["reachable"] is True


@WAITING
def test_a_look_here_that_takes_too_long_is_not_reachable():
    def too_slow(argv, **given):
        raise subprocess.TimeoutExpired(argv, given["timeout"])
    assert here_panel(too_slow).look()["problem"] == "the server did not answer within 60 seconds"


@WAITING
def test_the_page_here_names_this_machine_and_does_no_settings_reread():
    def run(argv, **given):
        return subprocess.CompletedProcess(argv, 0, answer(), "")
    html = here_panel(run).view()
    assert '<span class="name">this machine</span>' in html and "reachable</span>" in html
