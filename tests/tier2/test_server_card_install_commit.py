"""Tier 2: server-card install --commit REF installs a commit of the checkout other than HEAD, an older one above all:
the way back when a new card misbehaves (Miao task 32; Settled 67; PLAN.md, "server-card install").

git and ssh are the stand-ins of test_server_card_install.py: git reads no repository, and prints the commit the test
gives it whatever REF it is asked for; ssh runs the server's side here, on a folder of the test's own."""
import os

import pytest
from conftest import FIRST, SECOND, git_calls

from servertools import servercard

USAGE = ("server-card: install takes only --dry-run, --sudo, --although-held NAME, --commit REF and --who PROJECT --checkout FOLDER: server-card "
         "install [--who PROJECT --checkout FOLDER] [--commit REF] [--sudo] [--although-held NAME] [--dry-run]\n")


def server_card(*args):
    return servercard.main(list(args))


def test_commit_installs_that_commit_with_no_look_at_changes_not_committed(site, install, tmp_path, capfd):
    assert server_card("install", "--commit", "HEAD~1") == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert capfd.readouterr().out == (
        f"server-card: installed server-tools {FIRST[:12]} on gex: {install}/current now points to "
        f"releases/{FIRST[:12]} (it pointed nowhere).\n")
    checkout = str(tmp_path / "the checkout")
    assert git_calls(tmp_path) == [
        ["-C", checkout, "rev-parse", "--verify", "HEAD~1^{commit}"],
        ["-C", checkout, "ls-tree", "--name-only", FIRST, "--", "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"],
        ["-C", checkout, "archive", "--format=tar", FIRST, "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"]]


def test_changes_not_committed_do_not_stop_an_install_of_a_named_commit(site, install, tmp_path, monkeypatch):
    status = tmp_path / "status"
    status.write_text(" M servertools/card.py\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(status))
    assert server_card("install", "--commit", "90934e6") == 0
    assert (install / "releases" / FIRST[:12] / "card").exists()


def test_going_back_to_an_older_release_switches_current_to_it(site, install, capfd, monkeypatch):
    assert server_card("install") == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert server_card("install") == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", FIRST)
    capfd.readouterr()
    assert server_card("install", "--commit", FIRST[:7]) == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert (install / "releases" / SECOND[:12] / "card").exists()
    assert capfd.readouterr().out.endswith(f"(it pointed to releases/{SECOND[:12]}).\n")


def test_a_commit_git_does_not_know_is_refused_before_anything_is_sent(site, install, tmp_path, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", "")
    assert server_card("install", "--commit", "no-such-tag") == 144
    assert capfd.readouterr().err == (
        "server-card: no commit no-such-tag in the checkout (git exit 128): fatal: Needed a single revision; "
        "nothing was installed\n")
    assert site.ssh_calls() == []
    assert [call[2] for call in git_calls(tmp_path)] == ["rev-parse"]


@pytest.mark.parametrize("before", [True, False])
def test_a_dry_run_of_a_named_commit_says_what_it_would_install(site, install, tmp_path, capfd, before):
    args = ["--dry-run", "--commit", "v1"] if before else ["--commit", "v1", "--dry-run"]
    assert server_card("install", *args) == 0
    assert capfd.readouterr().out == (
        f"server-card: would install server-tools {FIRST[:12]} on gex in {install}/releases/{FIRST[:12]} (current "
        "points nowhere); nothing was copied.\n")
    assert not install.exists()
    assert len(site.ssh_calls()) == 2          # card status first, for the holds
    assert [call[2] for call in git_calls(tmp_path)] == ["rev-parse", "ls-tree"]


def test_the_ref_goes_to_git_as_one_argument_as_given(site, install, tmp_path):
    ref = "v1 it's \"$(x)\" `y` \\ </script> é"
    assert server_card("install", "--commit", ref) == 0
    assert git_calls(tmp_path)[0][2:] == ["rev-parse", "--verify", ref + "^{commit}"]


@pytest.mark.parametrize("args", [
    ["--commit"],                          # no REF
    ["--commit", ""],                      # an empty REF
    ["--commit", "--dry-run"],             # a REF that is an option
    ["--commit", "-x"],                    # a REF git would take for an option
    ["--commit", "a", "--commit", "b"],    # twice
    ["--dry-run", "--dry-run"],            # twice
    ["--commit", "a", "extra"],            # anything else
    ["--commit=a"],                        # not this form
])
def test_arguments_install_does_not_take_are_refused_before_git_or_ssh(site, install, tmp_path, capfd, args):
    assert server_card("install", *args) == 2
    assert capfd.readouterr().err == USAGE
    assert git_calls(tmp_path) == []
    assert site.ssh_calls() == []


def test_help_names_commit(capfd):
    assert server_card("--help") == 0
    assert "install [--commit REF] [--sudo] [--although-held NAME] [--dry-run]" in capfd.readouterr().out
