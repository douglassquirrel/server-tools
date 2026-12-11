"""Tier 2: server-card install --who PROJECT --checkout FOLDER installs another claw's committed checkout into that
project's own folder on the server, PROJECTS/PROJECT, as server-card install does for server-tools' card: releases,
current, INSTALLED, --commit REF and --dry-run (Miao task 41; model-bench-tools' Request 01; Settled 70; PLAN.md,
"model-bench-tools' Request 01"; open question 42).

git is the stand-in of test_server_card_install.py (tests/stubs/git): it reads no repository, and archives an invented
tree of the claw's. ssh runs the server's side here, with the real sh, tar and python3, on a folder of the test's own."""
import os
import re

import pytest
from conftest import FIRST, SECOND, git_calls

from servertools import servercard

USAGE = ("server-card: install takes only --dry-run, --commit REF and --who PROJECT --checkout FOLDER: server-card "
         "install [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]\n")
WHO = "model-bench-tools"
ID = FIRST[:12]


def server_card(*args):
    return servercard.main(list(args))


def bench(checkout, *more):
    return server_card("install", "--who", WHO, "--checkout", str(checkout), *more)


def snapshot(folder):
    """Every file's bytes and every link's target under folder, by relative path."""
    found = {}
    for root, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = os.path.join(root, name)
            key = os.path.relpath(path, folder)
            if os.path.islink(path):
                found[key] = ("link", os.readlink(path))
            elif os.path.isfile(path):
                with open(path, "rb") as handle:
                    found[key] = handle.read()
    return found


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_claws_checkout_goes_into_its_own_folder_and_current_points_at_it(site, claw, tmp_path, capfd):
    checkout, projects = claw
    folder = projects / WHO
    assert bench(checkout) == 0
    release = folder / "releases" / ID
    assert os.readlink(folder / "current") == f"releases/{ID}"
    assert (release / "bench").read_text(encoding="utf-8") == "#!/bin/sh\necho the bench\n"
    assert (release / "benchtools" / "harness.py").read_text(encoding="utf-8") == "ROUND = 1\n"
    first, when = (release / "INSTALLED").read_text(encoding="utf-8").splitlines()
    assert first == f"{WHO} {ID}"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", when)
    assert capfd.readouterr().out == (
        f"server-card: installed {WHO} {ID} on gex: {folder}/current now points to releases/{ID} (it pointed "
        "nowhere).\n")
    assert git_calls(tmp_path) == [
        ["-C", str(checkout), "rev-parse", "--show-prefix"],
        ["-C", str(checkout), "rev-parse", "--verify", "HEAD^{commit}"],
        ["-C", str(checkout), "status", "--porcelain"],
        ["-C", str(checkout), "archive", "--format=tar", FIRST]]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_only_the_committed_tree_goes_and_nothing_beside_the_checkout(site, claw, tmp_path):
    checkout, projects = claw
    assert bench(checkout) == 0
    release = projects / WHO / "releases" / ID
    assert sorted(snapshot(release)) == ["INSTALLED", "bench", "benchtools/harness.py"]
    archive = [call for call in git_calls(tmp_path) if call[2] == "archive"]
    assert archive == [["-C", str(checkout), "archive", "--format=tar", FIRST]]   # the whole commit, no paths


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_checkout_given_from_the_working_folder_is_handed_to_git_made_whole(site, claw, tmp_path, monkeypatch):
    checkout, _projects = claw
    monkeypatch.chdir(checkout.parent)
    assert server_card("--settings", str(site.settings), "install", "--who", WHO, "--checkout", checkout.name) == 0
    assert {call[1] for call in git_calls(tmp_path)} == {str(checkout)}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_flags_are_taken_in_any_order(site, claw, capfd):
    checkout, _projects = claw
    assert server_card("install", "--dry-run", "--checkout", str(checkout), "--commit", "HEAD", "--who", WHO) == 0
    assert capfd.readouterr().out.startswith(f"server-card: would install {WHO} {ID} on gex")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_changes_not_committed_untracked_files_too_refuse_before_anything_is_sent(site, claw, tmp_path, capfd,
                                                                                    monkeypatch):
    checkout, projects = claw
    status = tmp_path / "status"
    status.write_text("?? benchtools/forgotten.py\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(status))
    assert bench(checkout) == 144
    assert capfd.readouterr().err == (
        f"server-card: {checkout} has changes not committed: commit them first; nothing was installed\n")
    assert site.ssh_calls() == []
    assert not (projects / WHO).exists()


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_folder_that_is_no_checkout_is_refused_before_anything_is_sent(site, claw, tmp_path, capfd, monkeypatch):
    checkout, _projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_FAIL", "rev-parse")
    assert bench(checkout) == 144
    assert capfd.readouterr().err == (
        f"server-card: {checkout} is not a git checkout (git exit 128): fatal: rev-parse failed, for the test; "
        "nothing was installed\n")
    assert site.ssh_calls() == []
    assert len(git_calls(tmp_path)) == 1


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_folder_inside_a_checkout_is_refused_as_git_would_send_that_folder_alone(site, claw, tmp_path, capfd,
                                                                                   monkeypatch):
    checkout, _projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_PREFIX", "benchtools/")
    assert bench(checkout) == 144
    assert capfd.readouterr().err == (
        f"server-card: {checkout} is not the top folder of its checkout (benchtools/ within it): give the checkout's "
        "own folder; nothing was installed\n")
    assert site.ssh_calls() == []
    assert len(git_calls(tmp_path)) == 1


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_checkout_whose_commit_cannot_be_read_is_refused(site, claw, capfd, monkeypatch):
    checkout, _projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", "")
    assert bench(checkout) == 144
    assert capfd.readouterr().err == (
        f"server-card: the commit of {checkout} could not be read (git exit 128): fatal: Needed a single revision; "
        "nothing was installed\n")
    assert site.ssh_calls() == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_commit_installs_that_commit_with_no_look_at_changes_not_committed(site, claw, tmp_path, monkeypatch):
    checkout, projects = claw
    status = tmp_path / "status"
    status.write_text(" M bench\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(status))
    assert bench(checkout, "--commit", "HEAD~1") == 0
    assert os.readlink(projects / WHO / "current") == f"releases/{ID}"
    assert git_calls(tmp_path) == [
        ["-C", str(checkout), "rev-parse", "--show-prefix"],
        ["-C", str(checkout), "rev-parse", "--verify", "HEAD~1^{commit}"],
        ["-C", str(checkout), "archive", "--format=tar", FIRST]]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_commit_git_does_not_know_is_refused_before_anything_is_sent(site, claw, capfd, monkeypatch):
    checkout, _projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", "")
    assert bench(checkout, "--commit", "no-such-tag") == 144
    assert capfd.readouterr().err == (
        f"server-card: no commit no-such-tag in {checkout} (git exit 128): fatal: Needed a single revision; nothing "
        "was installed\n")
    assert site.ssh_calls() == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_new_install_leaves_the_release_a_running_job_uses_as_it_was(site, claw, capfd, monkeypatch):
    checkout, projects = claw
    folder = projects / WHO
    assert bench(checkout) == 0
    before = snapshot(folder / "releases" / ID)
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    capfd.readouterr()
    assert bench(checkout) == 0
    assert os.readlink(folder / "current") == f"releases/{SECOND[:12]}"
    assert snapshot(folder / "releases" / ID) == before
    assert capfd.readouterr().out.endswith(f"(it pointed to releases/{ID}).\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_going_back_with_commit_switches_to_the_release_there_and_unpacks_nothing(site, claw, monkeypatch):
    checkout, projects = claw
    folder = projects / WHO
    assert bench(checkout) == 0
    mark = folder / "releases" / ID / "left as it was"
    mark.write_text("", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert bench(checkout) == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", FIRST)
    assert bench(checkout, "--commit", FIRST[:7]) == 0
    assert os.readlink(folder / "current") == f"releases/{ID}"
    assert mark.exists()


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_two_claws_side_by_side_leave_each_other_server_tools_and_the_queue_alone(site, claw, tmp_path, monkeypatch):
    checkout, projects = claw
    claw_tree = os.environ["AFTER_TEST_GIT_TREE"]
    monkeypatch.setenv("AFTER_TEST_GIT_TREE", str(tmp_path / "tree"))   # server-tools' own, card and servertools/
    assert server_card("install") == 0
    monkeypatch.setenv("AFTER_TEST_GIT_TREE", claw_tree)
    own, queue = snapshot(projects / "server-tools"), snapshot(site.queue)
    assert bench(checkout) == 0
    first = snapshot(projects / WHO)
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert server_card("install", "--who", "film-director-tools", "--checkout", str(checkout)) == 0
    assert snapshot(projects / WHO) == first
    assert snapshot(projects / "server-tools") == own
    assert snapshot(site.queue) == queue
    assert os.readlink(projects / "film-director-tools" / "current") == f"releases/{SECOND[:12]}"
    assert sorted(os.listdir(projects)) == ["film-director-tools", WHO, "server-tools"]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_dry_run_copies_nothing_and_says_where_current_points(site, claw, tmp_path, capfd):
    checkout, projects = claw
    folder = projects / WHO
    assert bench(checkout, "--dry-run") == 0
    assert capfd.readouterr().out == (
        f"server-card: would install {WHO} {ID} on gex in {folder}/releases/{ID} (current points nowhere); nothing "
        "was copied.\n")
    assert not folder.exists()
    assert len(site.ssh_calls()) == 1
    assert [call[2] for call in git_calls(tmp_path)] == ["rev-parse", "rev-parse", "status"]
    assert bench(checkout) == 0
    capfd.readouterr()
    assert bench(checkout, "--dry-run") == 0
    assert f"(current points to releases/{ID})" in capfd.readouterr().out


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_no_projects_line_is_refused_naming_the_line_to_add(site, claw, tmp_path, capfd):
    checkout, _projects = claw
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text("".join(line for line in text.splitlines(keepends=True)
                                     if not line.startswith("projects = ")), encoding="utf-8")
    assert bench(checkout) == 140
    assert capfd.readouterr().err == (
        "server-card: the settings name no projects folder for server gex: add a line projects = FOLDER (such as "
        "/data/work) under [server gex]; nothing was installed\n")
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
@pytest.mark.parametrize("who", ["a b", "..", ".hidden", "x/y", "é", "a;rm"])
def test_a_who_that_is_no_projects_name_is_refused_before_git_or_ssh(site, claw, tmp_path, capfd, who):
    checkout, _projects = claw
    assert server_card("install", "--who", who, "--checkout", str(checkout)) == 2
    assert capfd.readouterr().err == (
        f"server-card: '{who}' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter "
        "or digit; nothing was installed\n")
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_server_tools_own_install_is_never_written_over_by_a_checkout(site, claw, tmp_path, capfd):
    checkout, projects = claw
    assert server_card("install", "--who", "server-tools", "--checkout", str(checkout)) == 144
    assert capfd.readouterr().err == (
        f"server-card: {projects}/server-tools is server-tools' own install on gex: install server-tools with "
        "server-card install alone; nothing was installed\n")
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
@pytest.mark.parametrize("arguments", [
    ["--who", WHO],
    ["--checkout", "somewhere"],
    ["--who", WHO, "--who", "other", "--checkout", "somewhere"],
    ["--who", WHO, "--checkout", "somewhere", "--checkout", "elsewhere"],
    ["--who=" + WHO, "--checkout", "somewhere"],
    ["--who", WHO, "--checkout=somewhere"],
    ["--who", "", "--checkout", "somewhere"],
    ["--who", WHO, "--checkout", ""],
    ["--who", "-x", "--checkout", "somewhere"],
    ["--who", WHO, "--checkout", "--dry-run"],
    ["--who", WHO, "--checkout"],
    ["--who", WHO, "--checkout", "somewhere", "--keep"],
])
def test_install_refuses_arguments_it_does_not_take_naming_both_forms(site, claw, tmp_path, capfd, arguments):
    assert server_card("install", *arguments) == 2
    assert capfd.readouterr().err == USAGE
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_copy_that_fails_on_the_server_leaves_no_release_and_current_as_it_was(site, claw, capfd, monkeypatch):
    checkout, projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    assert bench(checkout) == 144
    assert re.search(r"server-card: the install on gex failed \(exit [12], the server's words above\); current was "
                     r"not changed\n\Z", capfd.readouterr().err)
    assert not (projects / WHO / "releases" / ID).exists()
    assert not os.path.lexists(projects / WHO / "current")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_a_server_it_cannot_reach_is_143(site, claw, capfd):
    checkout, _projects = claw
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert bench(checkout) == 143
    # ssh's own words come first: the install passes the server's stderr through.
    assert capfd.readouterr().err.endswith(
        "server-card: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. "
        "server-card never starts a server.\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 41)")
def test_help_names_both_forms_of_install(capfd):
    assert server_card("--help") == 0
    out = capfd.readouterr().out
    assert "install [--commit REF] [--dry-run]" in out
    assert "install --who PROJECT --checkout FOLDER [--commit REF] [--dry-run]" in out
