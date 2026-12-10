"""Tier 2: card status says which version of server-tools is installed, from the INSTALLED file server-card install
writes beside card's own code (Miao task 31; Settled 65; PLAN.md, "server-card install").

INSTALLED is two lines, "server-tools ID" and the time. card finds it as cardstatus.INSTALLED, the folder above its
`servertools/`; the tests point that at a file of their own. Without the file (card run from a checkout, or a copy
made by hand), status is as it was."""
import json
import os

import pytest
from conftest import card_main

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import cardstatus

IDLE = "Reserved: no.\nRunning: nothing.\nWaiting: nothing.\nEnded lately: nothing.\n"


@pytest.fixture
def installed(tmp_path, monkeypatch):
    path = tmp_path / "release" / "INSTALLED"
    path.parent.mkdir()
    monkeypatch.setattr(cardstatus, "INSTALLED", path, raising=False)
    return path


def status(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "status", *extra)


def test_card_finds_installed_in_the_folder_above_its_own_code():
    assert cardstatus.INSTALLED == cardstatus.Path(cardstatus.__file__).resolve().parent.parent / "INSTALLED"


def test_status_says_which_version_is_installed_first(clock, folder, installed, capsys):
    installed.write_text("server-tools 1eb23c3a1b2c\n2026-12-10T16:05:00Z\n", encoding="utf-8")
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == "Installed: server-tools 1eb23c3a1b2c (2026-12-10T16:05:00Z).\n" + IDLE


def test_status_as_json_gives_what_and_when(clock, folder, installed, capsys):
    installed.write_text("server-tools 1eb23c3a1b2c\n2026-12-10T16:05:00Z\n", encoding="utf-8")
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["installed"] == {"what": "server-tools 1eb23c3a1b2c",
                                                                "when": "2026-12-10T16:05:00Z"}


def test_a_file_with_one_line_has_no_time(clock, folder, installed, capsys):
    installed.write_text("server-tools 1eb23c3a1b2c\n", encoding="utf-8")
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Installed: server-tools 1eb23c3a1b2c."
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["installed"] == {"what": "server-tools 1eb23c3a1b2c", "when": None}


def test_an_empty_or_unreadable_file_is_said_so(clock, folder, installed, capsys):
    installed.write_text("", encoding="utf-8")
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Installed: not known (INSTALLED is empty)."
    installed.write_bytes(b"\xff\xfe not text\n")
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.splitlines()[0] == "Installed: not known (INSTALLED cannot be read)."


def test_without_the_file_status_is_as_it_was(clock, folder, installed, capsys):
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == IDLE
    assert status(clock, folder, "--json") == 0
    assert "installed" not in json.loads(capsys.readouterr().out)


def test_status_as_json_says_when_the_file_is_not_known(clock, folder, installed, capsys):
    installed.write_text("  \n", encoding="utf-8")
    assert status(clock, folder, "--json") == 0
    assert json.loads(capsys.readouterr().out)["installed"] == {"what": None, "when": None,
                                                                "problem": "INSTALLED is empty"}
