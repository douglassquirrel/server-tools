"""Tier 2: server-card install puts this checkout's card onto the server, into a new folder of server-tools' own, and
switches a link to it, so running jobs keep their code (Miao task 30; Settled 65; PLAN.md, "server-card install").

git is a stand-in (tests/stubs/git): it reads no repository, and archives an invented tree. ssh is the tests' stand-in
that runs the server's command here, with the real sh, tar and python3, on a folder of the test's own standing in for
the server's disk; its name has a space and an apostrophe in it."""
import os
import re

import pytest
from conftest import FIRST, SECOND, STUBS, git_calls
from test_card_install_release import make_tar

from servertools import releaseinstall, servercard, serverrelease
from servertools.cardbase import CardError


def server_card(*args):
    return servercard.main(list(args))


def test_the_first_install_makes_a_release_and_points_current_at_it(site, install, tmp_path, capfd):
    assert server_card("install") == 0
    release = install / "releases" / FIRST[:12]
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert (release / "card").read_text(encoding="utf-8") == "#!/bin/sh\necho the card\n"
    assert (release / "servertools" / "card.py").read_text(encoding="utf-8") == "VERSION = 1\n"
    assert (release / "server-job").read_text(encoding="utf-8") == "#!/bin/sh\necho the job\n"
    assert (release / "server-boot").read_text(encoding="utf-8") == "#!/bin/sh\necho the boot\n"
    first, when = (release / "INSTALLED").read_text(encoding="utf-8").splitlines()[:2]
    assert first == f"server-tools {FIRST[:12]}"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", when)
    assert capfd.readouterr().out == (
        f"server-card: installed server-tools {FIRST[:12]} on gex: {install}/current now points to "
        f"releases/{FIRST[:12]} (it pointed nowhere).\n")
    checkout = str(tmp_path / "the checkout")
    assert git_calls(tmp_path) == [
        ["-C", checkout, "rev-parse", "--verify", "HEAD^{commit}"],
        ["-C", checkout, "status", "--porcelain", "--", "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"],
        ["-C", checkout, "archive", "--format=tar", FIRST, "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"]]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_older_than_the_one_installed_from_the_mac_is_refused_at_the_box(site, install):
    """The two ways of an install, on one disk: at the box the release of the T7 comes after the Mac's."""
    assert server_card("install") == 0
    _, when, made = (install / "releases" / FIRST[:12] / "INSTALLED").read_text(encoding="utf-8").splitlines()
    assert made == f"made: {when}"
    older = serverrelease.make_release("server-tools", SECOND[:12], SECOND, "2026-12-01T00:00:00Z", make_tar())
    with pytest.raises(CardError) as refused:
        releaseinstall.install_release(older, install.parent, "2027-01-02T08:00:00Z")
    assert refused.value.code == 132 and f"is older than the current release {FIRST[:12]} (made {when})" in refused.value.message
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"


def test_a_second_install_keeps_the_first_release_and_switches_to_the_new_one(site, install, capfd, monkeypatch):
    assert server_card("install") == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    capfd.readouterr()
    assert server_card("install") == 0
    assert os.readlink(install / "current") == f"releases/{SECOND[:12]}"
    assert (install / "releases" / FIRST[:12] / "card").exists()
    assert (install / "releases" / SECOND[:12] / "card").exists()
    assert capfd.readouterr().out.endswith(f"(it pointed to releases/{FIRST[:12]}).\n")


def test_installing_a_release_already_there_switches_to_it_and_unpacks_nothing(site, install, monkeypatch):
    assert server_card("install") == 0
    mark = install / "releases" / FIRST[:12] / "left as it was"
    mark.write_text("", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert server_card("install") == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", FIRST)
    assert server_card("install") == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert mark.exists()


def test_the_queue_folder_and_card_conf_are_not_touched(site, install):
    before = {path.name: path.read_bytes() for path in site.queue.iterdir()}
    assert server_card("install") == 0
    assert {path.name: path.read_bytes() for path in site.queue.iterdir()} == before


def test_changes_not_committed_refuse_the_install_before_anything_is_sent(site, install, tmp_path, capfd, monkeypatch):
    status = tmp_path / "status"
    status.write_text(" M servertools/card.py\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(status))
    assert server_card("install") == 144
    assert capfd.readouterr().err == (
        f"server-card: card, server-job, server-boot, server-setup, leak-check, cleanroom, work-backup, which-drive or servertools/ has changes not committed in {tmp_path / 'the checkout'}: "
        "commit them first; nothing was installed\n")
    assert site.ssh_calls() == []


def test_a_commit_that_cannot_be_read_refuses_the_install(site, install, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", "")
    assert server_card("install") == 144
    assert capfd.readouterr().err == (
        "server-card: the checkout's commit could not be read (git exit 128): fatal: Needed a single revision; "
        "nothing was installed\n")
    assert site.ssh_calls() == []


def test_an_archive_git_cannot_make_installs_nothing(site, install, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_FAIL", "archive")
    assert server_card("install") == 144
    assert "server-card: git could not make the archive (exit 128): fatal: archive failed, for the test" in (
        capfd.readouterr().err)
    assert not (install / "current").exists()
    assert not (install / "releases" / FIRST[:12]).exists()


def test_a_copy_that_fails_on_the_server_leaves_no_release_and_current_as_it_was(site, install, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    assert server_card("install") == 144
    # tar's own exit code: 1 from the Mac's tar, 2 from GNU tar on a Linux server.
    assert re.search(r"server-card: the install on gex failed \(exit [12], the server's words above\); current was "
                     r"not changed\n\Z", capfd.readouterr().err)
    assert not (install / "releases" / FIRST[:12]).exists()
    assert not os.path.lexists(install / "current")


def test_no_install_line_is_needed_the_folder_comes_from_projects(site, install, capfd):
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text("".join(line for line in text.splitlines(keepends=True)
                                     if not line.startswith("install = ")), encoding="utf-8")
    assert server_card("install") == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert capfd.readouterr().err == ""


def test_a_dry_run_copies_nothing_and_says_what_it_would_do(site, install, tmp_path, capfd):
    assert server_card("install", "--dry-run") == 0
    assert capfd.readouterr().out == (
        f"server-card: would install server-tools {FIRST[:12]} on gex in {install}/releases/{FIRST[:12]} (current "
        "points nowhere); nothing was copied.\n")
    assert not install.exists()
    assert len(site.ssh_calls()) == 2          # card status first, for the holds
    assert [call[2] for call in git_calls(tmp_path)] == ["rev-parse", "status"]


def test_a_dry_run_names_where_current_points(site, install, capfd):
    assert server_card("install") == 0
    capfd.readouterr()
    assert server_card("install", "--dry-run") == 0
    assert f"(current points to releases/{FIRST[:12]})" in capfd.readouterr().out


def test_a_server_it_cannot_reach_is_143(site, install, capfd):
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert server_card("install") == 143
    assert "server-card: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err


def test_install_takes_no_other_argument(site, install, capfd):
    assert server_card("install", "--keep") == 2
    assert capfd.readouterr().err == (
        "server-card: install takes only --dry-run, --sudo, --although-held NAME, --commit REF and --who PROJECT --checkout FOLDER: server-card "
        "install [--who PROJECT --checkout FOLDER] [--commit REF] [--sudo] [--although-held NAME] [--dry-run]\n")
    assert site.ssh_calls() == []


def test_help_and_the_verb_list_name_install(capfd):
    assert server_card("--help") == 0
    out = capfd.readouterr().out
    assert "install" in out and "144" in out
    assert server_card("no-such-verb") == 2
    assert "install" in capfd.readouterr().err


def test_the_stand_in_git_is_a_file_of_the_repository():
    assert os.access(STUBS / "git", os.X_OK)


def test_a_dry_run_that_cannot_reach_the_server_is_143(site, install, capfd):
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert server_card("install", "--dry-run") == 143
    assert capfd.readouterr().err == (
        "server-card: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. "
        "server-card never starts a server.\n")
