"""Tier 2: `bundle` is a verb of server-card itself (qiang's Request 14, Settled 160): it is handed to servercardbundle without the
settings file or the server being looked at, and it is one of the verbs the help and the refusal of an unknown verb name."""
import os

import pytest
from conftest import FIRST

from servertools import servercard

VERBS = "status, reserve, release, run, wait, usage, stop, services, cancel-stop, window, free, install and bundle"


def test_the_bundle_verb_makes_a_release_with_no_settings_file(site, install, tmp_path, capfd):
    out = tmp_path / "stick"
    out.mkdir()
    assert servercard.main(["--settings", str(tmp_path / "no such file"), "bundle", "--out", str(out)]) == 0
    assert os.listdir(out) == [f"server-tools-{FIRST[:12]}.release"]
    assert capfd.readouterr().out.startswith(f"server-card: wrote {out}/server-tools-{FIRST[:12]}.release: server-tools ")
    assert site.ssh_calls() == []


def test_the_bundle_verb_passes_on_the_exit_code_and_words_of_the_module(site, install, tmp_path, capfd):
    assert servercard.main(["bundle"]) == 2
    assert capfd.readouterr().err.startswith("server-card: bundle takes only --out FOLDER")


@pytest.mark.xfail(strict=True, reason="waiting for the code: free is a verb of server-card (Request 29)")
def test_an_unknown_verb_names_bundle_among_the_verbs(site, capfd):
    assert servercard.main(["frobnicate"]) == 2
    assert capfd.readouterr().err == f"server-card: 'frobnicate' is not a verb of card: the verbs are {VERBS}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code: free is a verb of server-card (Request 29)")
def test_the_help_lists_the_bundle_verb(capsys):
    with pytest.raises(SystemExit):
        servercard.build_parser().parse_args(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "window, free, install, bundle) on the server" in text
    assert "bundle --out FOLDER [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]" in text
