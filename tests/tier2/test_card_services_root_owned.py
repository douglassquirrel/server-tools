"""Tier 2: card, run as a user who is not root (the service account miao), takes a SERVICES folder and service files that ROOT owns, when no group or other can write them
(qiang's Request 24, round 1, finding F1; Squirrel, 21 December 2026: "1. yes"): such files cannot be altered by anyone but root, which is what the check is for. A folder or
file of a third user, or one that others can write, is still refused. Miao task 172; PLAN.md, open question 121.

Nothing here is root: the user's own files stand for root's by a lstat that says the owner is 0, and os.getuid says card's user is another number."""
import os
import stat

import pytest
from conftest import card_main
from test_card_uses import service

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

CARD_USER = 4747


def owners(monkeypatch, folder, uid_of):
    """card's user is CARD_USER; each path under the folder is owned by uid_of(path)."""
    real = os.lstat

    def lstat(path, *args, **kwargs):
        found = real(path, *args, **kwargs)
        if not str(path).startswith(str(folder)):
            return found
        fields = list(found)
        fields[stat.ST_UID] = uid_of(str(path))
        return os.stat_result(fields)

    monkeypatch.setattr(os, "getuid", lambda: CARD_USER)
    monkeypatch.setattr(os, "lstat", lstat)


@pytest.fixture
def services_folder(folder):
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name in ("alpha", "beta"):
        (path / f"{name}.conf").write_text(service(), encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SERVICES={path}\n")
    return path


def list_services(clock, folder):
    return card_main(clock, "--dir", str(folder), "services")


def test_a_folder_and_files_that_root_owns_are_used(folder, services_folder, clock, monkeypatch, capsys):
    owners(monkeypatch, services_folder, lambda path: 0)
    assert list_services(clock, folder) == 0
    out = capsys.readouterr().out
    assert "alpha (film-director-tools)" in out and "beta (film-director-tools)" in out


def test_a_folder_that_root_owns_and_others_can_write_is_still_refused(folder, services_folder, clock, monkeypatch, capsys):
    os.chmod(services_folder, 0o775)
    owners(monkeypatch, services_folder, lambda path: 0)
    assert list_services(clock, folder) == 129
    assert capsys.readouterr().err == f"card: the SERVICES folder {services_folder} can be written by others than card's user: no service in it is used\n"


def test_a_root_owned_file_that_others_can_write_is_not_used_and_says_why(folder, services_folder, clock, monkeypatch, capsys):
    os.chmod(services_folder / "beta.conf", 0o664)
    owners(monkeypatch, services_folder, lambda path: 0)
    assert list_services(clock, folder) == 129
    out = capsys.readouterr().out
    assert "alpha (film-director-tools)" in out and "beta (film-director-tools)" not in out
    assert out.endswith("beta: cannot be used: beta.conf can be written by others than card's user\n")


def test_a_folder_of_a_third_user_is_still_refused(folder, services_folder, clock, monkeypatch, capsys):
    owners(monkeypatch, services_folder, lambda path: 5151)
    assert list_services(clock, folder) == 129
    assert capsys.readouterr().err == f"card: the SERVICES folder {services_folder} can be written by others than card's user: no service in it is used\n"


def test_a_file_of_a_third_user_in_a_root_folder_is_not_used(folder, services_folder, clock, monkeypatch, capsys):
    owners(monkeypatch, services_folder, lambda path: 5151 if path.endswith("beta.conf") else 0)
    assert list_services(clock, folder) == 129
    out = capsys.readouterr().out
    assert "alpha (film-director-tools)" in out and "beta (film-director-tools)" not in out
    assert out.endswith("beta: cannot be used: beta.conf can be written by others than card's user\n")


def test_cards_own_user_is_still_accepted(folder, services_folder, clock, monkeypatch, capsys):
    owners(monkeypatch, services_folder, lambda path: CARD_USER)
    assert list_services(clock, folder) == 0
    assert "alpha (film-director-tools)" in capsys.readouterr().out
