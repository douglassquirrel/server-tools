"""Tier 2: server-up says whether a server answers, with no AWS key (Miao task 25; PLAN.md, "server-up").

The server is invented; the stand-in ssh answers from a file, fails, or hangs."""
import json
import os
import subprocess
import time

import pytest
from conftest import STUBS

from servertools import serverup

SERVER_UP = str(STUBS.parent.parent / "server-up")
NOT_ANSWERING = ("server-up: gex is not answering over ssh: it may be stopped, starting, or unreachable from here. "
                 "vmiao-server state, with the AWS key, gives the fuller answer.\n")


def server_up(*args):
    return serverup.main(list(args))


@pytest.fixture
def answer(site, tmp_path, monkeypatch):
    """The server's answer to `cat /proc/uptime`, as the stand-in ssh will give it."""
    path = tmp_path / "uptime"
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER", str(path))
    return path


@pytest.mark.parametrize(("uptime", "said"), [
    ("11520.42 40000.00\n", "3h12m"),
    ("93784.00 1.00\n", "1d02h"),
    ("42.50 1.00\n", "42s"),
    ("2460.0 1.0\n", "41m"),
    ("7200.9 1.0\n", "2h"),
])
def test_up_says_how_long_the_server_has_been_up(site, answer, capfd, uptime, said):
    answer.write_text(uptime, encoding="utf-8")
    assert server_up() == 0
    assert capfd.readouterr().out == f"server-up: gex is up (it answers over ssh), up {said}.\n"


def test_asks_the_uptime_over_the_checked_ssh_with_a_five_second_connect_limit(site, answer, capfd):
    answer.write_text("60.0 1.0\n", encoding="utf-8")
    assert server_up() == 0
    [call] = site.ssh_calls()
    assert call[-1] == "cat /proc/uptime"
    assert call[-2] == "root@203.0.113.7"
    assert "ConnectTimeout=5" in call
    assert "ConnectTimeout=30" not in call
    assert "StrictHostKeyChecking=yes" in call


@pytest.mark.parametrize(("text", "code"), [("", 0), ("not a number\n", 0), ("", 1)])
def test_up_without_an_uptime_it_can_read(site, answer, capfd, monkeypatch, text, code):
    answer.write_text(text, encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER_CODE", str(code))
    assert server_up() == 0
    assert capfd.readouterr().out == "server-up: gex is up (it answers over ssh).\n"


def test_not_answering_when_ssh_cannot_connect(site, capfd):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_up() == 143
    assert capfd.readouterr().out == NOT_ANSWERING
    assert len(site.ssh_calls()) == 1


def test_not_answering_when_ssh_hangs_past_the_time_limit(site, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_SSH_HANG", "1")
    monkeypatch.setattr(serverup, "TIME_LIMIT", 0.3)
    began = time.monotonic()
    assert server_up() == 143
    assert time.monotonic() - began < 5
    assert capfd.readouterr().out == NOT_ANSWERING


def test_not_set_up_a_server_not_in_the_settings_connects_to_nothing(site, capfd):
    assert server_up("--server", "gpu") == 141
    assert capfd.readouterr().err == "server-up: there is no server 'gpu' in the settings file: it has gex\n"
    assert site.ssh_calls() == []


def test_not_set_up_a_server_not_in_known_hosts(site, capfd):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert server_up() == 141
    assert "server-up: server gex (203.0.113.7) has no line in" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_not_set_up_a_key_that_cannot_be_read(site, capfd):
    (site.project / "keys" / "id_example").unlink()
    assert server_up() == 142
    assert "server-up: the key " in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_not_set_up_no_settings_file(site, capfd, tmp_path):
    assert server_up("--settings", str(tmp_path / "nowhere.conf")) == 140
    assert capfd.readouterr().err.startswith("server-up: ")
    assert site.ssh_calls() == []


def test_with_several_servers_one_must_be_named(site, answer, capfd):
    answer.write_text("60.0 1.0\n", encoding="utf-8")
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\n",
                             encoding="utf-8")
    assert server_up() == 140
    assert capfd.readouterr().err == (
        "server-up: the settings file has more than one server: name one with --server (desk, gex)\n")
    assert server_up("--server", "gex") == 0


def test_json_when_up(site, answer, capfd):
    answer.write_text("11520.42 40000.00\n", encoding="utf-8")
    assert server_up("--json") == 0
    assert json.loads(capfd.readouterr().out) == {"server": "gex", "state": "up", "up_seconds": 11520}


def test_json_when_up_without_an_uptime(site, answer, capfd):
    answer.write_text("", encoding="utf-8")
    assert server_up("--json") == 0
    assert json.loads(capfd.readouterr().out) == {"server": "gex", "state": "up", "up_seconds": None}


def test_json_when_not_answering(site, capfd):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_up("--json") == 143
    assert json.loads(capfd.readouterr().out) == {"server": "gex", "state": "not answering", "up_seconds": None}


def test_json_when_not_set_up(site, capfd):
    assert server_up("--json", "--server", "gpu") == 141
    out, err = capfd.readouterr()
    why = "server-up: there is no server 'gpu' in the settings file: it has gex"
    assert json.loads(out) == {"server": "gpu", "state": "not set up", "why": why}
    assert err == why + "\n"


def test_writes_nothing_and_needs_no_aws_variable(site, answer, capfd, monkeypatch):
    answer.write_text("60.0 1.0\n", encoding="utf-8")
    for name in [name for name in os.environ if name.startswith("AWS")]:
        monkeypatch.delenv(name)
    before = sorted(str(path) for path in site.project.rglob("*"))
    assert server_up() == 0
    assert sorted(str(path) for path in site.project.rglob("*")) == before


def test_help_names_the_three_answers_and_every_exit_code(capfd):
    assert server_up("--help") == 0
    out = capfd.readouterr().out
    for words in ("up", "not answering", "not set up", "--server", "--json", "--settings"):
        assert words in out
    for code in ("  0 ", "  2 ", "  140 ", "  141 ", "  142 ", "  143 "):
        assert f"\n{code}" in out, f"--help does not name exit code {code.strip()}"


def test_bad_arguments_are_exit_2(capfd):
    assert server_up("--colour") == 2


def test_runs_as_a_program_from_a_project_folder(site, answer):
    answer.write_text("60.0 1.0\n", encoding="utf-8")
    done = subprocess.run([SERVER_UP], cwd=site.project, capture_output=True, text=True, check=False, timeout=60)
    assert (done.returncode, done.stdout) == (0, "server-up: gex is up (it answers over ssh), up 1m.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_several_servers_the_default_is_used(site, answer, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215)
    answer.write_text("60.0 1.0\n", encoding="utf-8")
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1)
                             + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\n",
                             encoding="utf-8")
    assert server_up() == 0
