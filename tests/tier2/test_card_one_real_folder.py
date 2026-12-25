"""Tier 2: as root, card works out once which folder a queue's really is, asks whose that folder is, and uses that very folder (gardener's M1, M2, M3, I1 and I5 of 25 December 2026, its reading of bbed780; PLAN.md, Settled 279).
Before, a folder that was not there at the first look, and a link that led elsewhere at the second, had root read an account's queue as root."""
import json
import os
import signal
import sys
import threading
import time

import pytest
from conftest import write_state
from test_card_becomes_the_owner import (  # noqa: F401
    BECAME,
    as_root,
    card_owner,
    roots_queue,
)
from test_card_stop_told import card

from servertools import cardbase, cardjobs


@pytest.fixture
def link(folder, tmp_path):
    """The queue's folder as the machine names it: a link that leads to the real one."""
    write_state(folder)
    there = tmp_path / "named-so"
    there.symlink_to(folder)
    return there


def test_a_folder_that_is_not_there_at_the_first_look_is_not_read_at_the_second(clock, folder, as_root, monkeypatch, capsys):  # noqa: F811
    """M1: an account swaps its folder and a plain file as fast as it can."""
    write_state(folder)
    real = os.path.isdir
    monkeypatch.setattr(os.path, "isdir", lambda path: os.fspath(path) != os.path.realpath(folder) and os.fspath(path) != str(folder) and real(path))
    assert card(clock, folder, "status") == 120
    assert as_root.done == [] and capsys.readouterr().err == f"card: the folder {folder} does not exist: make it and put a card.conf in it\n"


def test_a_folder_that_is_not_there_is_said_so_to_root(clock, tmp_path, as_root, capsys):  # noqa: F811
    assert card(clock, tmp_path / "nowhere", "status") == 120
    assert as_root.done == [] and "does not exist: make it and put a card.conf in it" in capsys.readouterr().err


def test_an_accounts_queue_behind_a_link_is_used_where_it_really_is(clock, folder, link, as_root):  # noqa: F811
    assert card(clock, link, "status") == 0
    assert as_root.done[:5] == [*BECAME, ("read", os.path.realpath(folder))]


def test_a_queue_of_roots_behind_a_link_is_used_where_it_really_is(clock, folder, link, as_root, roots_queue, monkeypatch):  # noqa: F811
    monkeypatch.setattr(card_owner(), "not_roots", lambda paths: None)
    assert card(clock, link, "status") == 0
    assert as_root.done == [("read", os.path.realpath(folder))]


def test_whose_the_folder_is_is_asked_of_the_real_one(clock, folder, link, as_root, monkeypatch):  # noqa: F811
    asked, real = [], cardjobs.queue_owner
    monkeypatch.setattr(cardjobs, "queue_owner", lambda path: asked.append(os.fspath(path)) or real(path))
    card(clock, link, "status")
    card(clock, link, "run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/usr/bin/true")
    assert set(asked) == {os.path.realpath(folder)}


def test_a_folder_that_becomes_a_link_after_the_first_look_is_not_followed_to_roots_queue(clock, folder, as_root, monkeypatch, tmp_path):  # noqa: F811
    """What is asked about is the folder that is used, not the one that a link in its place leads to by now."""
    write_state(folder)
    roots, looked = tmp_path / "roots", []
    roots.mkdir()

    def swapped(path):
        folder.rename(tmp_path / "aside")
        folder.symlink_to(roots)
        return 0, "root"
    monkeypatch.setattr(cardjobs, "queue_owner", swapped)
    monkeypatch.setattr(card_owner(), "not_roots", lambda paths: looked.extend(map(str, paths)) or "it is not root's alone")
    assert card(clock, folder, "status") == 134
    assert os.path.realpath(tmp_path / "aside").replace("aside", folder.name) in looked and str(os.path.realpath(roots)) not in looked


def test_the_words_name_the_real_folder(clock, folder, link, as_root, roots_queue, capsys):  # noqa: F811
    """M3: chown -R changes the owner of a link itself, and says that all went well."""
    assert card(clock, link, "status") == 134
    err = capsys.readouterr().err
    assert f"(sudo chown -R NAME {os.path.realpath(folder)})" in err and str(link) not in err


def test_the_files_that_card_itself_believes_are_roots_too_on_roots_queue(clock, folder, as_root, roots_queue, monkeypatch):  # noqa: F811
    """I5: after a chown of the folder alone, state.json is still the account's to write."""
    asked, real = [], os.path.realpath(folder)
    monkeypatch.setattr(card_owner(), "not_roots", lambda paths: asked.extend(map(str, paths)))
    write_state(folder)
    assert card(clock, folder, "status") == 0
    assert {f"{real}/{name}" for name in ("card.conf", "state.json", "lock", "usage.log", "output")} <= set(asked)


@pytest.mark.parametrize("change", [{"ended": [{"id": "../../../var/log/auth"}]}, {"ended": [{"id": True}]}, {"ended": ["x"]}, {"ended": 3}, {"next": "../x"}, {"next": 1.5},
                                    {"jobs": [{"id": "../x", "pid": 1}]}, {"jobs": [{"id": None, "pid": 1}]}])
def test_a_state_whose_numbers_are_no_whole_numbers_is_not_cards(clock, folder, capsys, change):
    """They name files: output/NUMBER.log is emptied for a job, and deleted once it is old."""
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    (folder / "state.json").write_text(json.dumps({**state, **change}), encoding="utf-8")
    assert card(clock, folder, "status") == 120
    assert "state.json cannot be read: move it aside" in capsys.readouterr().err


# I1: a program that card.conf names cannot reach the terminal of whoever called card

def test_a_command_of_card_conf_has_a_session_of_its_own(clock, folder, capsys):
    write_state(folder)
    (folder / "card.conf").write_text(f"OWNER=ana\nMEMORY={sys.executable} -c 'import os; print(\"apart\" if os.getsid(0) == os.getpid() else \"in the callers\")'\n", encoding="utf-8")
    assert card(clock, folder, "status") == 0
    assert "Memory in use: apart\n" in capsys.readouterr().out


def test_ctrl_c_still_ends_a_command_of_card_conf_that_hangs(monkeypatch):
    """It does not hear the terminal any more, so card hands it on."""
    monkeypatch.setattr(cardbase, "STOPPED", {**cardbase.STOPPED, "signal": None})
    timer, began = threading.Timer(0.3, lambda: cardbase.on_signal(signal.SIGINT, None)), time.monotonic()
    timer.start()
    code, _lines = cardbase.run_setting(["/bin/sleep", "4"], "MEMORY")
    timer.join()
    assert code != 0 and time.monotonic() < began + 3


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_second_ctrl_c_ends_it_as_the_first_does(monkeypatch):
    """The number of the signal is the same, so the stops are counted (gardener's first small one, 25 December 2026, 22:41Z)."""
    monkeypatch.setattr(cardbase, "STOPPED", {**cardbase.STOPPED, "signal": None})
    cardbase.on_signal(signal.SIGINT, None)          # heard before the command began, which runs all the same
    timer, began = threading.Timer(0.3, lambda: cardbase.on_signal(signal.SIGINT, None)), time.monotonic()
    timer.start()
    code, _lines = cardbase.run_setting(["/bin/sleep", "4"], "MEMORY")
    timer.join()
    assert code != 0 and time.monotonic() < began + 3


@pytest.mark.parametrize("verb", [["status"], ["run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/usr/bin/true"]])
def test_a_folder_that_goes_between_two_looks_is_said_in_words(clock, folder, as_root, monkeypatch, capsys, verb):  # noqa: F811
    """Seen for real, once in 300 tries (setup-test, 25 December 2026): a traceback."""
    def gone(path):
        raise FileNotFoundError(2, "No such file or directory", path)
    write_state(folder)
    monkeypatch.setattr(cardjobs, "queue_owner", gone)
    assert card(clock, folder, *verb) == 120
    assert as_root.done == [] and capsys.readouterr().err == f"card: whose the folder {folder} is cannot be told (No such file or directory): root reads nothing of it\n"


@pytest.mark.parametrize(("verb", "name"), [(["release"], "lock"), (["status"], "state.json")])
def test_a_folder_that_goes_while_card_works_is_said_in_words(clock, folder, monkeypatch, capsys, verb, name):
    from servertools import cardstate
    write_state(folder)
    def gone(first, *more):
        raise FileNotFoundError(2, "No such file or directory", str(folder / name))
    monkeypatch.setattr(*((cardstate, "open_plain") if name == "lock" else (cardstate.Folder, "load")), gone)
    assert card(clock, folder, *verb) == 120
    assert capsys.readouterr().err == f"card: {folder}/{name} went away while card was at work (No such file or directory): look at the queue's folder, then run it again\n"


def test_a_file_elsewhere_that_is_not_there_is_no_word_about_the_queue(clock, folder, monkeypatch):
    """A fault of card's own is not told as something else."""
    from servertools import cardstate
    write_state(folder)

    def gone(*_args):
        raise FileNotFoundError(2, "No such file or directory", "/elsewhere/program")
    monkeypatch.setattr(cardstate.Folder, "load", gone)
    with pytest.raises(FileNotFoundError):
        card(clock, folder, "status")
