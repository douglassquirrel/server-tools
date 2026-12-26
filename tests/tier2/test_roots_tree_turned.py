"""Tier 2: what root looked at before an install is what it installs from (gardener's M2 of its reading of da5126d, 26 December 2026): an account on the way could turn a link between the look and the install, which for apt lasts as long as the whole install, or take the
file away for the look. So the look hands back the real path, which only root can change, and that alone is used; and what is not there is refused. Stand-ins as in test_roots_tree.py."""
import os

import pytest
from test_roots_tree import Here, debs  # noqa: F401

from servertools import cardrelease, rootsown, serverfromfolder, serverprograms
from servertools.cardbase import CardError


@pytest.fixture
def link(debs, tmp_path):  # noqa: F811
    """A link to the folder of packages, which its owner can turn at any time; and the folder that it is turned to."""
    (tmp_path / "evil").mkdir()
    (tmp_path / "evil/a_1.deb").write_text("another's", encoding="utf-8")
    (tmp_path / "link").symlink_to(debs)

    def turn():
        (tmp_path / "link").unlink()
        (tmp_path / "link").symlink_to(tmp_path / "evil")
    return tmp_path / "link", turn


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_real_path_is_handed_back(debs, link):  # noqa: F811
    assert rootsown.roots_tree(str(link[0])) == (str(debs), "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_is_not_there_is_refused(debs):  # noqa: F811
    assert rootsown.roots_tree(str(debs / "away")) == (str(debs / "away"), f"{debs}/away is not there")


def test_an_account_that_is_not_root_gets_the_path_as_it_gave_it(debs, link, monkeypatch):  # noqa: F811
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert rootsown.roots_tree(str(link[0])) == (str(link[0]), "") and rootsown.roots_tree("/no such file") == ("/no such file", "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_apt_is_given_the_real_folder_and_never_the_link(debs, link):  # noqa: F811
    script = "\n".join([*serverfromfolder.config_lines(), 'readlink "$one/from"'])
    assert Here().ask(script, [str(link[0])]) == (0, f"{debs}\n", "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_script_that_installs_stops_where_the_folder_is_not_there(debs):  # noqa: F811
    script = "\n".join([*serverfromfolder.config_lines(), "echo went on"])
    assert Here().ask(script, [str(debs / "away")]) == (rootsown.NOT_ROOTS, "", f"{debs}/away is not there\n")


def turned_after_the_look(monkeypatch, turn):
    real = rootsown.roots_tree

    def look(path):
        found = real(path)
        turn()
        return found
    monkeypatch.setattr(rootsown, "roots_tree", look)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_is_read_from_where_it_was_looked_at(debs, link, monkeypatch):  # noqa: F811
    turned_after_the_look(monkeypatch, link[1])
    assert cardrelease.release_bytes(f"{link[0]}/a_1.deb") == b"a package"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_that_is_not_there_is_refused(debs):  # noqa: F811
    with pytest.raises(CardError) as told:
        cardrelease.release_bytes(str(debs / "away"))
    assert (told.value.message, told.value.code) == (f"card: install-release: {debs}/away is not there; nothing was changed", 132)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_programs_are_unpacked_from_the_folder_that_was_looked_at(debs, link, monkeypatch, tmp_path):  # noqa: F811
    (debs / "a_1.deb").rename(debs / "roots.deb")
    turned_after_the_look(monkeypatch, link[1])
    with pytest.raises(serverprograms.Missing) as told, serverprograms.Programs(str(link[0])):          # there is no dpkg-deb here: which package it stopped at tells where it looked
        pass
    assert str(told.value).startswith(f"{debs}/roots.deb cannot be unpacked: ")
