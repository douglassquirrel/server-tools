"""Tier 2: finding the state folder and card.conf, and their failures."""

import pytest
from conftest import card_main


def test_refuses_to_run_with_no_folder_given(clock, capsys, monkeypatch):
    monkeypatch.delenv("CARD_DIR", raising=False)
    assert card_main(clock, "status") == 120
    assert capsys.readouterr().err == (
        "card: no folder: give --dir DIR or set CARD_DIR to the folder that holds card.conf\n"
    )


def test_takes_the_folder_from_card_dir(clock, folder, capsys, monkeypatch):
    monkeypatch.setenv("CARD_DIR", str(folder))
    assert card_main(clock, "status") == 0


def test_refuses_a_folder_that_does_not_exist(clock, tmp_path, capsys):
    missing = tmp_path / "nowhere"
    assert card_main(clock, "--dir", str(missing), "status") == 120
    assert capsys.readouterr().err == (
        f"card: the folder {missing} does not exist: make it and put a card.conf in it\n"
    )


def test_refuses_a_folder_with_no_card_conf(clock, folder, capsys):
    (folder / "card.conf").unlink()
    assert card_main(clock, "--dir", str(folder), "status") == 120
    assert capsys.readouterr().err == (
        f"card: there is no card.conf in {folder}: write one with a line OWNER=NAME\n"
    )


@pytest.mark.xfail(strict=True, reason="waiting for the code: HOLDERS is a setting of card.conf (card free, Request 29)")
def test_passes_on_a_wrong_card_conf_as_its_message(clock, folder, capsys):
    (folder / "card.conf").write_text("OWNER=ana\nCOLOUR=red\n", encoding="utf-8")
    assert card_main(clock, "--dir", str(folder), "status") == 120
    assert capsys.readouterr().err == (
        "card: card.conf line 2: unknown setting 'COLOUR': the settings are OWNER, SHORT, GRACE, FREE, MEMORY, "
        "SHUTDOWN, SHUTDOWN_CANCEL, SERVICES, LONG_WINDOW, SCOPE, WORK_DISK and HOLDERS\n"
    )


def test_refuses_a_state_file_it_cannot_read(clock, folder, capsys):
    (folder / "state.json").write_text("{not json", encoding="utf-8")
    assert card_main(clock, "--dir", str(folder), "status") == 120
    assert capsys.readouterr().err == (
        f"card: {folder / 'state.json'} cannot be read: move it aside, and card will start a "
        "fresh one (the queue and its record are lost)\n"
    )
