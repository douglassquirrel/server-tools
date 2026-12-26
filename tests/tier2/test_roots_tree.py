"""Tier 2: root takes packages, programs and a release file only from where nobody but root could change them, or from a disk that root mounted read-only (finding 6 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a). The list of sums lies in the same folder,
so whoever may write there writes both. The rule is one function in sh (rootsown.TREE_SH), for the scripts that go to a server and for the commands on the machine; id, stat, find and findmnt are stand-ins (tests/stubs/roottree)."""
import os
import subprocess

import pytest
from conftest import STUBS

from servertools import cardrelease, rootsown, serverfromfolder, serverprograms
from servertools.cardbase import CardError

RO = "ro,relatime"


def words(folder, found, says=None):
    return (f"{found} can be changed by another account than root{f' ({says})' if says else ''}, who could have root install or run something else from {folder}: mount its disk read-only, "
            f"or, if you know what is in it, copy it to where only root can write: sudo cp -R {folder} /root/")


@pytest.fixture
def debs(tmp_path, monkeypatch):
    """A folder of packages on a machine where we are root, and all is root's."""
    monkeypatch.setenv("PATH", f"{STUBS / 'roottree'}:/usr/bin:/bin")
    monkeypatch.setenv("TREE_LOG", str(tmp_path / "log"))
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    folder = tmp_path.resolve() / "disk/debs"
    folder.mkdir(parents=True)
    (folder / "a_1.deb").write_text("a package", encoding="utf-8")
    return folder


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_is_roots_alone_is_right(debs):
    assert rootsown.why_not_tree(str(debs)) == ""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("says", ["miao miao drwxr-xr-x", "root film drwxrwxr-x", "root root drwxr-xrwx"])
@pytest.mark.parametrize("above", ["disk", "disk/debs"])
def test_a_folder_above_it_that_another_account_could_change_is_not(debs, monkeypatch, says, above):
    odd = debs.parent.parent / above
    monkeypatch.setenv("TREE_ODD", str(odd))
    monkeypatch.setenv("TREE_SAYS", says)
    assert rootsown.why_not_tree(str(debs)) == words(debs, odd, says)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_above_it_whose_owner_cannot_be_read_is_not(debs, monkeypatch):
    monkeypatch.setenv("TREE_ODD", "/disk")
    assert rootsown.why_not_tree(str(debs)) == words(debs, debs.parent, "whose it is cannot be read")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("says", ["root root drwxrwxrwt", "root root drwxrwxr-x"])
def test_a_folder_above_it_like_tmp_or_open_to_roots_own_group_is_right(debs, monkeypatch, says):
    """In /tmp nobody can move what is root's away."""
    monkeypatch.setenv("TREE_ODD", "/disk")
    monkeypatch.setenv("TREE_SAYS", says)
    assert rootsown.why_not_tree(str(debs)) == ""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("found, named", [("/x/a_1.deb", "/x/a_1.deb"), ("fails", None)])
def test_a_file_in_it_that_another_account_could_change_is_named(debs, monkeypatch, found, named):
    monkeypatch.setenv("TREE_FOUND", found)
    assert rootsown.why_not_tree(str(debs)) == words(debs, named or debs, None if named else "whose it is cannot be read")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_a_disk_that_is_mounted_read_only_only_the_folders_above_it_count(debs, monkeypatch, tmp_path):
    monkeypatch.setenv("TREE_OPTIONS", RO)
    monkeypatch.setenv("TREE_PLACE", str(debs.parent))
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    monkeypatch.setenv("TREE_ODD", "/disk/debs")
    monkeypatch.setenv("TREE_SAYS", "ana ana drwxr-xr-x")
    assert rootsown.why_not_tree(str(debs)) == "" and not (tmp_path / "log").exists()
    monkeypatch.setenv("TREE_ODD", debs.parent.parent.name)
    assert rootsown.why_not_tree(str(debs)) == words(debs, debs.parent.parent, "ana ana drwxr-xr-x")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_disk_of_an_accounts_own_program_is_not_believed_to_be_read_only(debs, monkeypatch):
    """FUSE: a login's own program answers for each file, whatever the options say."""
    monkeypatch.setenv("TREE_OPTIONS", "ro,nosuid,nodev,user_id=1000,group_id=1000,allow_other")
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    assert rootsown.why_not_tree(str(debs)) == words(debs, "/x/a_1.deb")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_link_to_it_is_followed_and_what_is_not_there_is_left_to_who_asks(debs, monkeypatch, tmp_path):
    (tmp_path / "link").symlink_to(debs)
    monkeypatch.setenv("TREE_ODD", "/disk")
    monkeypatch.setenv("TREE_SAYS", "ana ana drwxr-xr-x")
    assert rootsown.why_not_tree(str(tmp_path / "link")) == words(tmp_path / "link", debs.parent, "ana ana drwxr-xr-x")
    assert rootsown.why_not_tree(str(tmp_path / "away")) == ""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_that_is_not_root_is_asked_nothing(debs, monkeypatch):
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert rootsown.why_not_tree(str(debs)) == ""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_path_is_never_read_as_shell(debs, monkeypatch):
    odd = debs.parent / "it's $(touch hit) `x` é"
    odd.mkdir()
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    assert rootsown.why_not_tree(str(odd)) == words(odd, "/x/a_1.deb")


# Who asks

class Here:
    """serverplace.Place, with the script run here."""

    def __init__(self):
        self.said, self.failed = [], []

    def ask(self, script, words=()):
        done = subprocess.run(["sh", "-s", "--", *words], input=script, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout, done.stderr

    def say(self, line):
        self.said.append(line)

    def fail(self, line, code):
        self.failed.append(line)
        return code


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_look_before_an_install_from_a_folder_refuses_it(debs, monkeypatch):
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    here = Here()
    assert serverfromfolder.look(here, "first-boot", str(debs), ["a"], 232) == (188, None)
    assert here.failed == [f"first-boot: {words(debs, '/x/a_1.deb')}: nothing was installed, nothing was changed"] and here.said == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("lines", ["source_lines", "config_lines"])
def test_the_script_that_installs_looks_again_before_apt_is_asked_anything(debs, monkeypatch, tmp_path, lines):
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    script = "\n".join([*getattr(serverfromfolder, lines)(), f"touch {tmp_path}/went-on"])
    code, out, err = Here().ask(script, [str(debs)])
    assert (code, out, err) == (rootsown.NOT_ROOTS, "", words(debs, "/x/a_1.deb") + "\n") and not (tmp_path / "went-on").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_programs_from_a_folder_of_anothers_are_not_run(debs, monkeypatch):
    monkeypatch.setenv("TREE_FOUND", "/x/a_1.deb")
    with pytest.raises(serverprograms.Missing) as told, serverprograms.Programs(str(debs)):
        pass
    assert str(told.value) == f"--programs: {words(debs, '/x/a_1.deb')}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_of_anothers_is_not_installed_by_root(debs, monkeypatch):
    monkeypatch.setenv("TREE_FOUND", str(debs / "a_1.deb"))
    with pytest.raises(CardError) as told:
        cardrelease.release_bytes(str(debs / "a_1.deb"))
    assert (told.value.message, told.value.code) == (f"card: install-release: {words(debs / 'a_1.deb', debs / 'a_1.deb')}; nothing was changed", 132)
    monkeypatch.delenv("TREE_FOUND")
    assert cardrelease.release_bytes(str(debs / "a_1.deb")) == b"a package"
