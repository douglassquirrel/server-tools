"""Tier 2: card in a queue folder its user may not read or write (Miao tasks 83a and 83b; open question 72, Settled 121; PLAN.md "card: a
queue it may not use"). Found trying after-job on a test machine (13 December 2026): card opened `lock` with no
handling, and a user who could not write the folder got a Python traceback. Each refusal is now a plain message and exit
131, and says what to do.

The tests run as root on the server too, where file modes stop nothing: so the denial is made by patching the file
operations to raise PermissionError for the one file, not by changing its mode."""
import builtins
import os
import pathlib

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import card_main, read_state, write_state

from servertools import cardstate

HOW = "run card as the queue's owner, or ask its owner"


def denied(path):
    return PermissionError(13, "Permission denied", str(path))


def deny_open(monkeypatch, name):
    """Opening the file called name in the queue folder is refused."""
    real = builtins.open

    def fake(file, *args, **kwargs):
        if pathlib.Path(file).name == name:
            raise denied(file)
        return real(file, *args, **kwargs)

    monkeypatch.setattr(cardstate, "open", fake, raising=False)


def deny_path(monkeypatch, method, name):
    """Path.method (read_text or write_text) on the file called name is refused."""
    real = getattr(pathlib.Path, method)

    def fake(self, *args, **kwargs):
        if self.name == name:
            raise denied(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, method, fake)


def test_a_lock_it_may_not_open_is_131_with_a_message_and_no_traceback(clock, folder, capsys, monkeypatch):
    deny_open(monkeypatch, "lock")
    assert card_main(clock, "--dir", str(folder), "release") == 131
    assert capsys.readouterr().err == f"card: cannot write the queue in {folder} (permission denied): {HOW}\n"


def test_a_state_it_may_not_write_is_131_and_the_old_state_stays(clock, folder, capsys, monkeypatch):
    write_state(folder, next_number=7)
    before = read_state(folder)
    deny_path(monkeypatch, "write_text", "state.json.new")
    assert card_main(clock, "--dir", str(folder), "release") == 131
    assert capsys.readouterr().err == f"card: cannot write the queue in {folder} (permission denied): {HOW}\n"
    assert read_state(folder) == before


def test_a_state_it_may_not_read_is_131_and_never_advice_to_move_it_aside(clock, folder, capsys, monkeypatch):
    write_state(folder, next_number=7)
    deny_path(monkeypatch, "read_text", "state.json")
    assert card_main(clock, "--dir", str(folder), "status") == 131
    err = capsys.readouterr().err
    assert err == f"card: cannot read the queue in {folder} (permission denied): {HOW}\n"
    assert "move it aside" not in err


def test_a_card_conf_it_may_not_read_is_131(clock, folder, capsys, monkeypatch):
    deny_path(monkeypatch, "read_text", "card.conf")
    assert card_main(clock, "--dir", str(folder), "status") == 131
    assert capsys.readouterr().err == (f"card: cannot read {folder / 'card.conf'} (permission denied): {HOW}\n")


def test_a_state_that_is_not_json_still_says_to_move_it_aside(clock, folder, capsys):
    (folder / "state.json").write_text("{not json", encoding="utf-8")
    assert card_main(clock, "--dir", str(folder), "status") == 120
    assert "move it aside" in capsys.readouterr().err


def test_help_names_131(clock, capsys):
    assert card_main(clock, "--help") == 0
    lines = capsys.readouterr().out.splitlines()
    assert "  131  the queue's folder, or a file in it, cannot be read or written by card's user" in lines
