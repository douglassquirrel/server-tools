"""Tier 2: server-setup hands its offline kit's verbs (block, names, freeze) to serveroffline (Miao task 74f; Settled 112;
PLAN.md "server-setup: the offline kit"): the verbs reach their modules (here replaced by recorders) with the server
checked first, their early refusals come before any connection, and the help gives their forms and codes. What the verbs
do is in test_server_offline.py and the four modules' tests (tasks 74a to 74e)."""
import subprocess

import pytest
from conftest import STUBS

from servertools import (
    serverblock,
    serverblockreport,
    serverfreeze,
    servermemlog,
    servernames,
    serveroffline,
    serversetup,
)

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")


@pytest.fixture
def calls(monkeypatch):
    """Each call made of the four modules: (function, the server's name, its keyword arguments); each returns 7."""
    made = []

    def recorder(label):
        def record(settings, server, name, **flags):
            assert server["address"] == "203.0.113.7" and "known_hosts" in settings
            made.append((label, name, flags))
            return 7
        return record

    for module, names in ((serverblock, ("status", "block_on", "block_keep", "block_off")),
                          (serverblockreport, ("report",)),
                          (servernames, ("names_start", "names_stop", "names_report")),
                          (servermemlog, ("memlog_start", "memlog_stop", "memlog_report")),
                          (serverfreeze, ("freeze",))):
        for name in names:
            monkeypatch.setattr(module, name, recorder(name), raising=False)
    return made


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


@pytest.mark.parametrize("argv, call", [
    (("block", "status"), ("status", {})),
    (("block", "on", "--minutes", "15", "--dry-run"), ("block_on", {"minutes": 15, "dry_run": True})),
    (("block", "report", "--out", "o"), ("report", {"out": "o"})),
    (("names", "start"), ("names_start", {"minutes": 90})),
    (("names", "stop"), ("names_stop", {})),
    pytest.param(("memlog", "start"), ("memlog_start", {"minutes": 90}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "stop"), ("memlog_stop", {}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "report", "--out", "o"), ("memlog_report", {"out": "o"}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    (("freeze", "--out", "o", "--models", "/data/hf"), ("freeze", {"out": "o", "models": ["/data/hf"],
                                                                     "checksums": False})),
])
def test_each_verb_reaches_its_module_for_the_checked_server_and_its_code_is_the_exit(site, calls, argv, call):
    assert setup(*argv) == 7
    assert calls == [(call[0], "gex", call[1])]


def test_the_server_is_named_by_server_when_given(site, calls):
    assert setup("--server", "gex", "block", "keep") == 7
    assert calls == [("block_keep", "gex", {})]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_early_refusal_comes_before_the_server_is_looked_at(site, calls, capfd):
    site.settings.write_text("not a settings file\n", encoding="utf-8")
    assert setup("block", "status", "--minutes", "5") == 2
    assert capfd.readouterr() == ("", "server-setup: --minutes is for block on, names start and memlog start\n")
    assert calls == [] and site.ssh_calls() == []


def test_a_server_not_in_known_hosts_is_refused_before_the_module(site, calls, capfd):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert setup("block", "on") == 201
    assert "has no line in" in capfd.readouterr().err
    assert calls == []


@pytest.mark.parametrize("argv", [("block", "on", "--min", "5"), ("freeze", "--ou", "o"), ("--sett", "x", "block",
                                                                                            "status")])
def test_no_flag_is_taken_from_its_first_letters(site, calls, argv):
    assert setup(*argv) == 2
    assert calls == []


def test_help_gives_the_kits_forms_its_codes_and_says_what_it_is_for(capfd, monkeypatch):
    monkeypatch.setenv("COLUMNS", "300")
    assert setup("--help") == 0
    out = capfd.readouterr().out
    for line in serveroffline.USAGE.splitlines():
        assert line in out
    assert serveroffline.EXIT_CODES in out
    assert out.index("  223  ") < out.index("  224  block keep")
    assert ("and, for offline tests, block its outgoing connections, watch the names it looks up and record what it "
            "has.") in out


def test_the_kits_verbs_are_among_server_setups_and_the_others_still_work(site, calls, capfd):
    assert setup("block") == 2
    assert "the following arguments are required: action" in capfd.readouterr().err
    assert setup("log", "status", "--dry-run") == 2
    assert capfd.readouterr().err == "server-setup: --dry-run is for log on and log off\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_as_a_program_a_kit_verb_is_refused_early_with_exit_2(site):
    done = subprocess.run([SERVER_SETUP, "names", "stop", "--minutes", "5"], capture_output=True, text=True,
                          cwd=site.project, timeout=60, check=False)
    assert (done.returncode, done.stdout, done.stderr) == (
        2, "", "server-setup: --minutes is for block on, names start and memlog start\n")
