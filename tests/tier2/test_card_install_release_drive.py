"""Tier 2: card install-release is refused while a private drive is open: the release would land on the drive, and hide the machine's later ones whenever it is open (product-manager, 25 December 2026, 02:21Z; PLAN.md, Settled 261)."""
import os

import pytest
from test_card_install_release_verb import NAME, A, no_card_folder, release_file  # noqa: F401

from servertools import card, cardrelease, cleanroomsteps

FLAG = "--onto-the-open-pretend-drive"
WHY = ("card: install-release: the private drive c07 is open: a release installed now lands on the drive, and hides every later one of the machine's whenever that drive is open. "
       "Close the drive first; nothing was changed\n")


@pytest.fixture
def projects(tmp_path, monkeypatch):
    """A machine with c07 open, and an empty folder of projects."""
    mark = tmp_path / "open"
    mark.write_text("c07\n", encoding="utf-8")
    monkeypatch.setattr(cardrelease, "DRIVE_OPEN", mark, raising=False)
    (tmp_path / "work").mkdir()
    return tmp_path / "work"


def install(projects, clock, *more):
    return card.main(["install-release", *more, "--projects", str(projects)], clock=clock)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("more", [[], ["--dry-run"]])
def test_it_is_refused_while_a_private_drive_is_open(projects, tmp_path, clock, capsys, more):
    assert install(projects, clock, str(release_file(tmp_path)), *more) == 132
    assert capsys.readouterr() == ("", WHY) and list(projects.iterdir()) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_way_back_is_refused_too(projects, clock, capsys):
    assert install(projects, clock, "--back", NAME) == 132
    assert capsys.readouterr().err == WHY


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_flag_for_a_pretend_drive_lets_it_through(projects, tmp_path, clock):
    assert install(projects, clock, str(release_file(tmp_path)), FLAG) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{A}"


def test_the_flag_shortened_is_refused(projects, tmp_path, clock):
    assert install(projects, clock, str(release_file(tmp_path)), "--onto-the-open") == 2


def test_with_no_drive_open_it_is_installed_as_before(projects, tmp_path, clock):
    (tmp_path / "open").unlink()
    assert install(projects, clock, str(release_file(tmp_path))) == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_mark_that_cannot_be_read_is_not_taken_for_no_drive(projects, tmp_path, clock, capsys, monkeypatch):
    (tmp_path / "open").unlink()
    (tmp_path / "open").mkdir()
    assert install(projects, clock, str(release_file(tmp_path))) == 132
    assert capsys.readouterr().err == f"card: install-release: whether a private drive is open cannot be told ({tmp_path / 'open'}: Is a directory); nothing was changed\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_looks_at_the_mark_that_cleanroom_makes():
    assert str(cardrelease.DRIVE_OPEN) == cleanroomsteps.OPEN
