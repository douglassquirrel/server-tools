"""Tier 2: card install-release's command (qiang's Request 14, Settled 160; PLAN.md, "The design for the build"): the release file is
read from where it is given (a stick mounted read only), never changed; the projects folder is --projects, or else the one card itself
is installed in (PROJECTS/server-tools/releases/ID/servertools/); the work is releaseinstall's, whose own tests say what it does."""
import io
import os
import tarfile
import time
from argparse import Namespace

import pytest
from conftest import START

from servertools import cardrelease, serverrelease
from servertools.cardbase import CardError

NAME = "film-director"
A, B = "a" * 12, "b" * 12
T1, T2 = "2026-12-19T08:00:00Z", "2026-12-19T09:00:00Z"
WHEN = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(START))
USAGE = ("card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run] [--onto-the-open-pretend-drive]  or  "
         "card install-release --back NAME [--projects FOLDER] [--dry-run] [--onto-the-open-pretend-drive]")


def make_tar():
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo("run")
        info.size = 4
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(b"echo"))
    return out.getvalue()


def release_file(tmp_path, id_=A, made=T1):
    path = tmp_path / f"{NAME}-{id_}.release"
    path.write_bytes(serverrelease.make_release(NAME, id_, id_ + "0" * 28, made, make_tar()))
    return path


def args(**given):
    values = {"file": None, "projects": None, "allow_older": False, "dry_run": False, "back": None, "onto_the_open_pretend_drive": False, "dir": None, "although_held": False}
    values.update(given)
    return Namespace(**values)


@pytest.fixture
def projects(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def refused(clock, command_args, code):
    with pytest.raises(CardError) as caught:
        cardrelease.command_install_release(command_args, clock)
    assert caught.value.code == code
    return caught.value.message


def test_a_release_file_is_installed_in_the_projects_folder_given(tmp_path, projects, clock, capsys):
    path = release_file(tmp_path)
    assert cardrelease.command_install_release(args(file=str(path), projects=str(projects)), clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{A}"
    assert (projects / NAME / "releases" / A / "INSTALLED").read_text(encoding="utf-8") == f"{NAME} {A}\n{WHEN}\nmade: {T1}\n"
    assert capsys.readouterr().out == (
        f"card: installed {NAME} {A} (made {T1}): {projects}/{NAME}/current now points to releases/{A} (it pointed nowhere).\n")


def test_the_release_file_is_read_and_never_changed(tmp_path, projects, clock):
    path = release_file(tmp_path)
    before = (path.read_bytes(), path.stat().st_mtime_ns, sorted(os.listdir(tmp_path)))
    cardrelease.command_install_release(args(file=str(path), projects=str(projects)), clock)
    assert (path.read_bytes(), path.stat().st_mtime_ns, sorted(os.listdir(tmp_path))) == before


def test_without_projects_the_folder_card_is_installed_in_is_used(tmp_path, clock, monkeypatch):
    work = tmp_path / "data" / "work"
    own = work / "server-tools" / "releases" / A / "servertools" / "cardrelease.py"
    own.parent.mkdir(parents=True)
    monkeypatch.setattr(cardrelease, "OWN_FILE", own)
    assert cardrelease.command_install_release(args(file=str(release_file(tmp_path))), clock) == 0
    assert os.readlink(work / NAME / "current") == f"releases/{A}"


@pytest.mark.parametrize("place", ["checkout/servertools/cardrelease.py", "work/server-tools/releases/servertools/cardrelease.py",
                                   "work/other/releases/aaaaaaaaaaaa/servertools/cardrelease.py"])
def test_without_projects_and_card_not_installed_that_way_the_command_says_so(tmp_path, clock, monkeypatch, place):
    monkeypatch.setattr(cardrelease, "OWN_FILE", tmp_path / place)
    assert refused(clock, args(file=str(release_file(tmp_path))), 2) == (
        "card: install-release: card is not installed under a projects folder (PROJECTS/server-tools/releases/ID), so it "
        "cannot tell where the projects are: give --projects FOLDER")


def test_the_release_file_or_back_is_needed_and_not_both(tmp_path, projects, clock):
    words = f"card: install-release: give the release file or --back NAME, not both and not neither: {USAGE}"
    assert refused(clock, args(projects=str(projects)), 2) == words
    assert refused(clock, args(file=str(release_file(tmp_path)), back=NAME, projects=str(projects)), 2) == words


def test_allow_older_goes_with_a_release_file_not_with_back(projects, clock):
    assert refused(clock, args(back=NAME, allow_older=True, projects=str(projects)), 2) == (
        f"card: install-release: --allow-older goes with a release file, not with --back: {USAGE}")


def test_a_file_that_cannot_be_read_is_refused_with_why(tmp_path, projects, clock):
    missing = tmp_path / "no such file.release"
    assert refused(clock, args(file=str(missing), projects=str(projects)), 132) == (
        f"card: install-release: {missing} cannot be read: No such file or directory; nothing was changed")
    assert os.listdir(projects) == []


def test_a_folder_given_for_the_file_is_refused_the_same_way(tmp_path, projects, clock):
    assert refused(clock, args(file=str(tmp_path), projects=str(projects)), 132) == (
        f"card: install-release: {tmp_path} cannot be read: Is a directory; nothing was changed")


def test_a_damaged_file_is_refused_with_the_checks_words_and_nothing_is_made(tmp_path, projects, clock):
    path = release_file(tmp_path)
    path.write_bytes(path.read_bytes()[:-30])
    assert "it is cut short or damaged; nothing was changed" in refused(clock, args(file=str(path), projects=str(projects)), 132)
    assert os.listdir(projects) == []


def test_dry_run_and_allow_older_reach_the_install(tmp_path, projects, clock, capsys):
    new, old = release_file(tmp_path, B, T2), release_file(tmp_path, A, T1)
    cardrelease.command_install_release(args(file=str(new), projects=str(projects)), clock)
    capsys.readouterr()
    assert "older than the current release" in refused(clock, args(file=str(old), projects=str(projects)), 132)
    assert cardrelease.command_install_release(args(file=str(old), projects=str(projects), dry_run=True, allow_older=True), clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{B}"
    assert "would install" in capsys.readouterr().out
    assert cardrelease.command_install_release(args(file=str(old), projects=str(projects), allow_older=True), clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{A}"


def test_back_goes_to_the_release_before_and_dry_run_only_says_so(tmp_path, projects, clock, capsys):
    cardrelease.command_install_release(args(file=str(release_file(tmp_path, A, T1)), projects=str(projects)), clock)
    clock.time += 60
    cardrelease.command_install_release(args(file=str(release_file(tmp_path, B, T2)), projects=str(projects)), clock)
    capsys.readouterr()
    assert cardrelease.command_install_release(args(back=NAME, projects=str(projects), dry_run=True), clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{B}"
    assert capsys.readouterr().out.startswith("card: would go back: ")
    assert cardrelease.command_install_release(args(back=NAME, projects=str(projects)), clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{A}"
    assert capsys.readouterr().out.startswith(f"card: went back: {projects}/{NAME}/current now points to releases/{A} ")
