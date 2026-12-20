"""Tier 1: a server's `llama_swap` line in the settings file: a command, run on the server, that prints llama-swap's
/running (read only); card-view shows it (Settled 185; PLAN.md "card-view: the loading line")."""
import pytest
from test_server_projects_setting import settings_with

from servertools import servers

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
BASE = """\
[project]
log = server log
known_hosts = known_hosts

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example
"""


@WAITING
def test_a_llama_swap_line_is_a_command_split_into_words_and_never_run_by_a_shell(tmp_path):
    line = "llama_swap = curl -s -m 3 'http://127.0.0.1:8090/running' $HOME"
    found = servers.read_settings(settings_with(tmp_path, BASE + line + "\n"), "card-view")["servers"]["gex"]
    assert found["llama_swap"] == ["curl", "-s", "-m", "3", "http://127.0.0.1:8090/running", "$HOME"]


@WAITING
def test_without_the_line_it_is_none(tmp_path):
    found = servers.read_settings(settings_with(tmp_path, BASE), "card-view")["servers"]["gex"]
    assert found["llama_swap"] is None


@WAITING
def test_a_llama_swap_line_that_cannot_be_split_is_refused_in_the_usual_words(tmp_path):
    path = settings_with(tmp_path, BASE + "llama_swap = curl 'unclosed\n")
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "card-view")
    said = f"card-view: {path}: [server gex] llama_swap: \"curl 'unclosed\" cannot be split into words: "
    assert (caught.value.code, caught.value.message) == (120, said + "No closing quotation")
