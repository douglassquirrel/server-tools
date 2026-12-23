"""Tier 2: server-card runs card's own verbs on the server, over the ssh after-job uses."""
import json
import subprocess

import pytest
from conftest import STUBS, no_line, read_state

from servertools import servercard

SERVER_CARD = str(STUBS.parent.parent / "server-card")


def server_card(*args):
    return servercard.main(list(args))


def test_status_is_cards_status_on_the_listed_server(site, capfd):
    site.card_state()
    assert server_card("status") == 0
    assert capfd.readouterr().out.startswith("Reserved: no.\nRunning: nothing.\n")
    [call] = site.ssh_calls()
    assert call[-2] == "root@203.0.113.7"
    assert call[-1].endswith(" status")


def test_status_json_is_passed_through(site, capfd):
    site.card_state()
    assert server_card("status", "--json") == 0
    assert json.loads(capfd.readouterr().out)["reservation"] is None


def test_a_project_reserves_another_is_held_back_and_runs_after_the_release(site, capfd):
    site.card_state()
    assert server_card("reserve", "2h", "--who", "film-director") == 0
    assert capfd.readouterr().out.startswith("card: reserved for film-director until ")
    assert server_card("run", "--name", "test job", "--who", "local-llm-trial", "--limit", "1m", "--no-wait", "--",
                       "true") == 121
    assert "cannot start now: the card is reserved for film-director" in capfd.readouterr().err
    assert server_card("release", "--who", "film-director") == 0
    assert read_state(site.queue)["reservation"] is None
    assert server_card("run", "--name", "test job", "--who", "local-llm-trial", "--limit", "1m", "--no-wait", "--",
                       "true") == 0


def test_hands_every_argument_to_the_server_as_given(site, record):
    site.card_state()
    awkward = ["it's", "a b", "$HOME `id`", "back\\slash", "new\nline", "Zoë", ""]
    assert server_card("run", "--name", "test job", "--who", "film", "--limit", "1m", "--",
                       str(STUBS / "record-args"), *awkward) == 0
    assert record.read_bytes().decode("utf-8").split("\0")[:-1] == awkward


def test_passes_on_cards_own_exit_code(site, capfd):
    site.card_state()
    assert server_card("wait", "99") == 125
    assert capfd.readouterr().err.startswith("card: there is no job 99")


def test_stop_and_wait_output_are_passed_on_to_card(site, capfd):
    site.card_state(ended=[{"id": 5, "who": "film", "command": ["make", "video"], "exit": 3,
                            "how": "ended", "started": 1_799_999_000.0, "ended": 1_799_999_900.0}])
    assert server_card("stop", "5", "--who", "film") == 125
    assert "card: job 5 has already ended: nothing to stop." in capfd.readouterr().err
    assert server_card("wait", "5", "--output") == 3
    assert "card: job 5 kept no output." in capfd.readouterr().err


def test_a_server_that_cannot_be_reached_is_its_own_error_and_is_asked_once(site, capfd):
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert server_card("status") == 143
    assert capfd.readouterr().err.splitlines()[-2:] == [
        "ssh: connect to host 203.0.113.7 port 22: Connection timed out",
        ("server-card: cannot reach server gex (ssh exit 255): it may be stopped, or this network "
        "not let in. server-card never starts a server.")]
    assert len(site.ssh_calls()) == 1


def test_refuses_a_server_not_in_the_settings_before_connecting(site, capfd):
    assert server_card("--server", "gpu", "status") == 141
    assert capfd.readouterr().err == (
        "server-card: there is no server 'gpu' in the settings file: it has gex\n")
    assert site.ssh_calls() == []


def test_refuses_a_server_with_no_card_command(site, capfd):
    site.write_settings(card=False)
    assert server_card("status") == 140
    assert capfd.readouterr().err == no_line("server-card", site.settings, "card")


def test_with_several_servers_one_must_be_named(site, capfd):
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\n"
                             "key = keys/id_example\n", encoding="utf-8")
    assert server_card("status") == 140
    assert capfd.readouterr().err == (
        "server-card: the settings file has more than one server: name one with --server "
        "(desk, gex)\n")
    site.card_state()
    assert server_card("--server", "gex", "status") == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_verb_card_does_not_have(site, capfd):
    assert server_card("start") == 2
    assert capfd.readouterr().err.splitlines()[-1] == (
        "server-card: 'start' is not a verb of card: the verbs are status, reserve, release, run, "
        "wait, log, usage, stop, services, cancel-stop, window, free, install and bundle")
    assert site.ssh_calls() == []


def test_settings_from_server_tools_settings(site, tmp_path, monkeypatch):
    site.card_state()
    shared = tmp_path / "servers"
    shared.mkdir()
    for name in ("servers.conf", "keys", "known_hosts"):
        (site.project / name).rename(shared / name)
    monkeypatch.setenv("SERVER_TOOLS_SETTINGS", str(shared / "servers.conf"))
    assert server_card("status") == 0


def test_help_names_the_verbs_and_every_exit_code(tmp_path):
    done = subprocess.run([SERVER_CARD, "--help"], cwd=tmp_path, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0
    for word in ("status", "reserve", "release", "run", "wait", "usage", "stop", "--server", "card"):
        assert word in done.stdout
    for code in range(140, 144):
        assert f"{code} " in done.stdout, f"--help does not name exit code {code}"


def test_runs_as_a_program_from_a_project_folder(site):
    site.card_state()
    done = subprocess.run([SERVER_CARD, "usage"], cwd=site.project, capture_output=True,
                          text=True, check=False, timeout=60)
    assert done.returncode == 0
    assert done.stdout == "No use of the card recorded yet.\n"


def test_help_in_this_process_is_exit_0(capfd):
    assert server_card("--help") == 0
    assert "usage: server-card" in capfd.readouterr().out


def test_with_several_servers_the_default_is_used(site, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215)
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1)
                             + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\n",
                             encoding="utf-8")
    site.card_state()
    assert server_card("status") == 0
