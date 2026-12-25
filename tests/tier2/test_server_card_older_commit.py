"""Tier 2: `server-card install` and `bundle` with --commit REF: an older commit goes out with the commands that it has (product-manager's yes, 25 December 2026, 08:27Z). Before, each command newly named in a release stopped every
install of a commit from before it (git archive ends at a path that the commit has not), and so the way back."""
import io
import os
import shutil
import tarfile

import pytest
from conftest import FIRST, git_calls

from servertools import servercard, serverrelease

WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
ID = FIRST[:12]
LEFT_OUT = f"server-card: commit {ID} is from before leak-check and work-backup: it goes out without them.\n"


def server_card(*args):
    return servercard.main(list(args))


@pytest.fixture
def older(install, tmp_path):
    """A commit from before leak-check and work-backup."""
    for name in ("leak-check", "work-backup"):
        (tmp_path / "tree" / name).unlink()
    return install


def bundled(out):
    data = (out / f"server-tools-{ID}.release").read_bytes()
    with tarfile.open(fileobj=io.BytesIO(serverrelease.read_release(data)["tar"])) as tar:
        return {name.removeprefix("./").split("/")[0] for name in tar.getnames()} - {"", "."}


@WAITS
def test_an_older_commit_is_installed_with_the_commands_it_has_and_the_others_are_named(site, older, capfd):
    assert server_card("install", "--commit", "HEAD~9") == 0
    release = older / "releases" / ID
    assert (release / "card").exists() and (release / "servertools" / "card.py").exists() and not (release / "work-backup").exists()
    assert os.readlink(older / "current") == f"releases/{ID}"
    assert capfd.readouterr().out.startswith(LEFT_OUT)


@WAITS
def test_a_dry_run_names_them_too(site, older, capfd):
    assert server_card("install", "--commit", "HEAD~9", "--dry-run") == 0
    assert capfd.readouterr().out.startswith(LEFT_OUT)


@WAITS
def test_an_older_commit_is_bundled_with_the_commands_it_has(site, older, tmp_path, capfd):
    assert server_card("bundle", "--commit", "HEAD~9", "--out", str(tmp_path)) == 0
    assert bundled(tmp_path) >= {"card", "servertools", "server-setup"} and not {"leak-check", "work-backup"} & bundled(tmp_path)
    assert capfd.readouterr().out.startswith(LEFT_OUT)


def test_of_a_commit_that_has_them_all_nothing_is_said(site, install, capfd):
    assert server_card("install", "--commit", "HEAD~1") == 0
    assert "from before" not in capfd.readouterr().out


@WAITS
@pytest.mark.parametrize("name", ["card", "servertools"])
def test_a_commit_without_card_itself_is_none_of_ours(site, install, tmp_path, capfd, name):
    path = tmp_path / "tree" / name
    shutil.rmtree(path) if path.is_dir() else path.unlink()
    assert server_card("install", "--commit", "HEAD~9") == 144
    assert capfd.readouterr().err == f"server-card: commit {ID} has no {name}: it is no release of server-tools; nothing was installed\n"
    assert site.ssh_calls() == []


@WAITS
def test_a_commit_whose_files_git_cannot_list_is_refused(site, install, monkeypatch, capfd):
    monkeypatch.setenv("AFTER_TEST_GIT_FAIL", "ls-tree")
    assert server_card("install", "--commit", "HEAD~9") == 144
    assert capfd.readouterr().err == f"server-card: git could not list the files of commit {ID} (exit 128): fatal: ls-tree failed, for the test; nothing was installed\n"
    assert site.ssh_calls() == []


def test_the_newest_commit_is_not_asked_and_must_have_them_all(site, older, tmp_path):
    assert server_card("install") == 144
    assert "ls-tree" not in [call[2] for call in git_calls(tmp_path)]


def test_another_projects_commit_goes_out_whole_as_before(site, claw, tmp_path):
    checkout, _ = claw
    assert server_card("install", "--who", "bench", "--checkout", str(checkout), "--commit", "v1") == 0
    assert "ls-tree" not in [call[2] for call in git_calls(tmp_path)]


@WAITS
def test_which_drive_goes_out_with_a_release(site, install, tmp_path):
    assert server_card("bundle", "--out", str(tmp_path)) == 0
    assert "which-drive" in bundled(tmp_path)
