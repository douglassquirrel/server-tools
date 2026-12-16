"""Tier 2: serveroffline, the verbs of server-setup's offline kit (Miao task 74e; Settled 112; PLAN.md "server-setup:
the offline kit"): block, names and freeze, their flags, their refusals and their exit codes, handed to serverblock,
serverblockreport, servernames and serverfreeze (here replaced by recorders). serversetup.py hands them over in task
74f; these tests build a parser of their own with serveroffline.add_verbs."""
import argparse

import pytest

from servertools import (
    serverblock,
    serverblockreport,
    serverfreeze,
    servermemlog,
    servernames,
    serveroffline,
)

SETTINGS, SERVER = {"settings": True}, {"server": True}


def parse(*argv):
    parser = argparse.ArgumentParser(prog="server-setup", allow_abbrev=False)
    serveroffline.add_verbs(parser.add_subparsers(dest="verb", required=True))
    return parser.parse_args(list(argv))


@pytest.fixture
def calls(monkeypatch):
    """Each call made of the four modules: (function, its keyword arguments); each returns 7."""
    made = []

    def recorder(label):
        def record(settings, server, name, **flags):
            assert (settings, server, name) == (SETTINGS, SERVER, "gex")
            made.append((label, flags))
            return 7
        return record

    for module, names in ((serverblock, ("status", "block_on", "block_keep", "block_off")),
                          (serverblockreport, ("report",)),
                          (servernames, ("names_start", "names_stop", "names_report")),
                          (servermemlog, ("memlog_start", "memlog_stop", "memlog_report")),
                          (serverfreeze, ("freeze",))):
        for name in names:
            monkeypatch.setattr(module, name, recorder(f"{module.__name__.split('.')[-1]}.{name}"), raising=False)
    return made


def run(*argv):
    return serveroffline.run(parse(*argv), SETTINGS, SERVER, "gex")


@pytest.mark.parametrize("argv, call", [
    (("block", "status"), ("serverblock.status", {})),
    (("block", "on"), ("serverblock.block_on", {"minutes": 90, "dry_run": False})),
    (("block", "on", "--minutes", "15", "--dry-run"), ("serverblock.block_on", {"minutes": 15, "dry_run": True})),
    (("block", "keep"), ("serverblock.block_keep", {})),
    (("block", "off"), ("serverblock.block_off", {"dry_run": False})),
    (("block", "off", "--dry-run"), ("serverblock.block_off", {"dry_run": True})),
    (("block", "report"), ("serverblockreport.report", {"out": None})),
    (("block", "report", "--out", "here it's"), ("serverblockreport.report", {"out": "here it's"})),
    (("names", "start"), ("servernames.names_start", {"minutes": 90})),
    (("names", "start", "--minutes", "1440"), ("servernames.names_start", {"minutes": 1440})),
    (("names", "stop"), ("servernames.names_stop", {})),
    (("names", "report", "--out", "o"), ("servernames.names_report", {"out": "o"})),
    pytest.param(("memlog", "start"), ("servermemlog.memlog_start", {"minutes": 90}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "start", "--minutes", "1440"), ("servermemlog.memlog_start", {"minutes": 1440}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "stop"), ("servermemlog.memlog_stop", {}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "report"), ("servermemlog.memlog_report", {"out": None}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "report", "--out", "o"), ("servermemlog.memlog_report", {"out": "o"}),
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    (("freeze", "--out", "o"), ("serverfreeze.freeze", {"out": "o", "models": [], "checksums": False})),
    (("freeze", "--out", "o", "--models", "/data/hf", "--models", "/data/a b", "--checksums"),
     ("serverfreeze.freeze", {"out": "o", "models": ["/data/hf", "/data/a b"], "checksums": True})),
])
def test_each_verb_is_handed_to_its_module_and_its_code_returned(calls, argv, call):
    assert serveroffline.refuse_early(parse(*argv)) is None
    assert run(*argv) == 7
    assert calls == [call]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_verbs_are_these():
    assert serveroffline.VERBS == ("block", "names", "memlog", "freeze")


@pytest.mark.parametrize("argv, said", [
    pytest.param(("block", "status", "--minutes", "5"), "server-setup: --minutes is for block on, names start and memlog start",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("block", "off", "--minutes", "5"), "server-setup: --minutes is for block on, names start and memlog start",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("names", "stop", "--minutes", "5"), "server-setup: --minutes is for block on, names start and memlog start",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    (("block", "on", "--minutes", "0"), "server-setup: --minutes must be from 1 to 1440"),
    (("names", "start", "--minutes", "1441"), "server-setup: --minutes must be from 1 to 1440"),
    (("block", "status", "--dry-run"), "server-setup: --dry-run is for block on and block off"),
    (("block", "keep", "--dry-run"), "server-setup: --dry-run is for block on and block off"),
    (("block", "report", "--dry-run"), "server-setup: --dry-run is for block on and block off"),
    pytest.param(("block", "on", "--out", "o"), "server-setup: --out is for block report, names report and memlog report",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("names", "start", "--out", "o"), "server-setup: --out is for block report, names report and memlog report",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "stop", "--minutes", "5"), "server-setup: --minutes is for block on, names start and memlog start",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "start", "--minutes", "0"), "server-setup: --minutes must be from 1 to 1440",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "start", "--out", "o"), "server-setup: --out is for block report, names report and memlog report",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("memlog", "report", "--dry-run"), "server-setup: --dry-run is for block on and block off",
                 marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
])
def test_flags_given_where_they_mean_nothing_are_refused_early(calls, capfd, argv, said):
    assert serveroffline.refuse_early(parse(*argv)) == 2
    assert capfd.readouterr() == ("", said + "\n")


def test_a_verb_that_is_not_the_kits_is_left_alone():
    assert serveroffline.refuse_early(argparse.Namespace(verb="hold")) is None


@pytest.mark.parametrize("argv", [("block", "start"), ("names", "on"), ("memlog", "on"), ("memlog", "start", "--minute", "5"),
                                  ("freeze",), ("block", "on", "--minutes", "x"),
                                  ("block", "on", "--min", "5"), ("freeze", "--ou", "o"), ("names", "start", "--minute",
                                                                                          "5")])
def test_bad_actions_missing_out_and_shortened_flags_are_argparse_refusals(argv):
    with pytest.raises(SystemExit) as stopped:
        parse(*argv)
    assert stopped.value.code == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_usage_and_exit_codes_are_given_for_server_setup_to_show():
    assert serveroffline.USAGE == (
        "server-setup [--settings FILE] [--server NAME] block on [--minutes N] [--dry-run]\n"
        "server-setup [--settings FILE] [--server NAME] block keep|status|off [--dry-run]\n"
        "server-setup [--settings FILE] [--server NAME] block report [--out FOLDER]\n"
        "server-setup [--settings FILE] [--server NAME] names start [--minutes N]\n"
        "server-setup [--settings FILE] [--server NAME] names stop|report [--out FOLDER]\n"
        "server-setup [--settings FILE] [--server NAME] memlog start [--minutes N]\n"
        "server-setup [--settings FILE] [--server NAME] memlog stop|report [--out FOLDER]\n"
        "server-setup [--settings FILE] [--server NAME] freeze --out FOLDER [--models PATH]... [--checksums]")
    assert serveroffline.EXIT_CODES == (
        "  224  block keep: the block is not on\n"
        "  225  block: the read or the change failed on the server\n"
        "  226  block on: a new ssh call did not come through (the block goes by itself at its time)\n"
        "  227  block on: not approved in the dialog\n"
        "  228  names and memlog: the read or the change failed on the server\n"
        "  229  freeze: the read failed on the server, or ended early (nothing written)\n"
        "  230  freeze: a --models path is not on the server (the rest written)")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_verb_has_a_help_line(monkeypatch):
    monkeypatch.setenv("COLUMNS", "300")   # so that argparse does not wrap a help line
    parser = argparse.ArgumentParser(prog="server-setup")
    serveroffline.add_verbs(parser.add_subparsers(dest="verb"))
    text = parser.format_help()
    assert "block outgoing connections from the server for an offline test, and report what tried" in text
    assert "watch the names the server looks up, and report them" in text
    assert "record main memory, swap and the card's memory through a test window, and report the peaks" in text
    assert "record, read only, what the server has, so another can be set up the same" in text
