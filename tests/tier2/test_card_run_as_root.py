"""Tier 2: `card run` called by root refuses a queue that belongs to another user (Settled 201; Squirrel, 21 December 2026,
at qiang's request: a job started by root runs as root and leaves root's files in the miao account's folders).

The seams: `os.geteuid` (who calls card) and `servertools.cardjobs.queue_owner(path)`, which gives (uid, name) of the queue
folder's owner, `name` None when the uid has no account here. With every other verb card becomes that user: test_card_becomes_the_owner.py."""
import os

import pytest
from conftest import STUBS, card_main, read_state, write_state

from servertools import cardjobs, typed

MIAO = (999, "miao")


def as_caller(monkeypatch, uid, owner):
    monkeypatch.setattr(os, "geteuid", lambda: uid)
    monkeypatch.setattr(cardjobs, "queue_owner", lambda path: owner, raising=False)
    from servertools import cardowner
    monkeypatch.setattr(cardowner, "settle", lambda where, uid: cardowner.started_as_the_account())          # test_card_becomes_the_owner.py is about that


def run_film(clock, folder):
    return card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h",
                     "--", str(STUBS / "record-args"))


def test_root_is_refused_a_queue_owned_by_miao_with_a_plain_message_and_nothing_is_queued(
        clock, folder, record, monkeypatch, capsys):
    write_state(folder)
    as_caller(monkeypatch, 0, MIAO)
    assert run_film(clock, folder) == 134
    assert capsys.readouterr().err == (
        f"card: card was started by root, but the queue in {folder} belongs to miao: a job started by root runs as "
        f"root and leaves root's files in miao's folders. Run card as miao: {typed.card_as('miao', folder, 'run')} ... "
        "(from the Mac: server-card --run-as miao run ...). Nothing was queued.\n")
    assert read_state(folder)["jobs"] == []
    assert read_state(folder)["next"] == 1
    assert not record.exists()


def test_an_owner_without_an_account_is_named_by_its_number(clock, folder, monkeypatch, capsys):
    write_state(folder)
    as_caller(monkeypatch, 0, (4242, None))
    assert run_film(clock, folder) == 134
    err = capsys.readouterr().err
    assert "belongs to user 4242" in err
    assert f"Run card as user 4242: {typed.card_as('#4242', folder, 'run')} ..." in err and "-u '#4242' " in err


def test_root_runs_a_job_in_a_queue_owned_by_root_as_before(clock, folder, record, monkeypatch):
    write_state(folder)
    as_caller(monkeypatch, 0, (0, "root"))
    assert run_film(clock, folder) == 0
    assert [entry["id"] for entry in read_state(folder)["ended"]] == [1]


def test_a_caller_who_is_not_root_is_not_refused_whoever_owns_the_queue(clock, folder, record, monkeypatch):
    write_state(folder)
    as_caller(monkeypatch, 999, MIAO)
    assert run_film(clock, folder) == 0


@pytest.mark.parametrize("verb", [["status"], ["status", "--json"], ["usage"], ["release"]])
def test_root_still_looks_and_releases_in_a_queue_owned_by_miao(clock, folder, monkeypatch, verb):
    write_state(folder)
    as_caller(monkeypatch, 0, MIAO)
    assert card_main(clock, "--dir", str(folder), *verb) == 0


def test_root_can_still_reserve_in_a_queue_owned_by_miao(clock, folder, monkeypatch):
    write_state(folder)
    as_caller(monkeypatch, 0, MIAO)
    assert card_main(clock, "--dir", str(folder), "reserve", "--who", "ana", "10m") == 0


def test_the_help_names_exit_134(clock, capsys):
    assert card_main(clock, "--help") == 0
    assert "  134  run: refused, because root called it against a queue that belongs to another user" in capsys.readouterr().out
