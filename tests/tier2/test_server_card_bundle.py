"""Tier 2: server-card bundle writes a project's committed tree as one checked release file (qiang's Request 14, Settled 160; PLAN.md,
"The design for the build"): on the Mac, no ssh and no settings; the same checks as install (a real commit, nothing uncommitted); a file
named PROJECT-ID.release in the folder given with --out, never written over another and never left half-written. git is the stand-in of
test_server_card_install.py (tests/stubs/git): it archives an invented tree."""
import hashlib
import os
import re
import tarfile
from io import BytesIO

import pytest
from conftest import FIRST, SECOND, git_calls

from servertools import servercard, servercardbundle, serverrelease

USAGE = ("server-card: bundle takes only --out FOLDER, --dry-run, --commit REF and --who PROJECT --checkout FOLDER: server-card "
         "bundle --out FOLDER [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]\n")
WHO = "model-bench-tools"
ID = FIRST[:12]
OWN = ["card", "cleanroom", "leak-check", "server-boot", "server-job", "server-setup", "servertools", "servertools/__init__.py", "servertools/card.py", "which-drive", "work-backup"]


def server_card(*args):
    """server-card's arguments; the module takes those after `bundle`, and the module servercard for what it borrows."""
    assert args[0] == "bundle"
    return servercardbundle.run(list(args[1:]), servercard)


@pytest.fixture
def out(tmp_path):
    folder = tmp_path / "the stick's $releases é"
    folder.mkdir()
    return folder


def read(path):
    return serverrelease.read_release(path.read_bytes())


def members(release):
    with tarfile.open(fileobj=BytesIO(release["tar"])) as tar:
        names = (name.removeprefix("./") for name in tar.getnames())
        return sorted(name.rstrip("/") for name in names if name not in (".", ""))


def test_the_own_tools_are_written_as_a_release_file_named_for_the_project_and_the_commit(site, install, out, tmp_path, capfd):
    assert server_card("bundle", "--out", str(out)) == 0
    path = out / f"server-tools-{ID}.release"
    assert os.listdir(out) == [path.name]
    release = read(path)
    assert (release["project"], release["id"], release["commit"]) == ("server-tools", ID, FIRST)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", release["made"])
    assert members(release) == OWN
    said = capfd.readouterr().out
    assert re.fullmatch(
        rf"server-card: wrote {re.escape(str(path))}: server-tools {ID} \(made {release['made']}\), {path.stat().st_size} bytes, "
        r"SHA-256 [0-9a-f]{64} of the file; install it on the box with card install-release\.\n", said)
    checkout = str(tmp_path / "the checkout")
    assert git_calls(tmp_path) == [
        ["-C", checkout, "rev-parse", "--verify", "HEAD^{commit}"],
        ["-C", checkout, "status", "--porcelain", "--", "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"],
        ["-C", checkout, "archive", "--format=tar", FIRST, "card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools"]]


def test_the_sha256_said_is_that_of_the_whole_file(site, install, out, capfd):
    server_card("bundle", "--out", str(out))
    path = out / f"server-tools-{ID}.release"
    assert f"SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()} of the file" in capfd.readouterr().out


def test_a_claws_whole_committed_tree_is_written_under_its_own_name(site, claw, out, tmp_path):
    checkout, _projects = claw
    assert server_card("bundle", "--who", WHO, "--checkout", str(checkout), "--out", str(out)) == 0
    release = read(out / f"{WHO}-{ID}.release")
    assert (release["project"], release["id"]) == (WHO, ID)
    assert members(release) == ["bench", "benchtools", "benchtools/harness.py"]
    assert git_calls(tmp_path) == [
        ["-C", str(checkout), "rev-parse", "--show-prefix"],
        ["-C", str(checkout), "rev-parse", "--verify", "HEAD^{commit}"],
        ["-C", str(checkout), "status", "--porcelain"],
        ["-C", str(checkout), "archive", "--format=tar", FIRST]]


def test_a_named_commit_is_bundled_without_looking_for_changes_not_committed(site, install, out, tmp_path, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert server_card("bundle", "--commit", "v2", "--out", str(out)) == 0
    assert (out / f"server-tools-{SECOND[:12]}.release").is_file()
    assert [call[2] for call in git_calls(tmp_path)] == ["rev-parse", "ls-tree", "archive"]


def test_nothing_goes_through_ssh(site, install, out):
    assert server_card("bundle", "--out", str(out)) == 0
    assert site.ssh_calls() == []


def test_a_file_that_is_there_already_is_never_written_over(site, install, out, capfd):
    server_card("bundle", "--out", str(out))
    path = out / f"server-tools-{ID}.release"
    path.write_bytes(b"what was there")
    capfd.readouterr()
    assert server_card("bundle", "--out", str(out)) == 144
    assert capfd.readouterr().err == f"server-card: {path} is there already: bundle never writes over a file; nothing was written\n"
    assert path.read_bytes() == b"what was there"
    assert os.listdir(out) == [path.name]


def test_a_folder_that_is_not_there_is_refused(site, install, tmp_path, capfd):
    missing = tmp_path / "no such folder"
    assert server_card("bundle", "--out", str(missing)) == 144
    assert capfd.readouterr().err == f"server-card: {missing} is not a folder: make it first; nothing was written\n"
    assert not missing.exists()


def test_the_out_flag_is_required(site, install, capfd):
    assert server_card("bundle") == 2
    assert capfd.readouterr().err == USAGE


@pytest.mark.parametrize("arguments", [
    ["--ou", "x"], ["--out"], ["--out", "x", "--out", "y"], ["--out", "x", "--dry-run", "--dry-run"], ["--out", "x", "--who", "p"],
    ["--out", "x", "--checkout", "c"], ["--out=x"], ["--out", "x", "stray"], ["--out", "x", "--commit"], ["--out", "-x"]])
def test_other_arguments_and_abbreviations_are_refused_with_the_usage(site, install, capfd, arguments):
    assert server_card("bundle", *arguments) == 2
    assert capfd.readouterr().err == USAGE


def test_the_servers_own_name_cannot_be_given_as_a_claw(site, claw, out, capfd):
    checkout, _projects = claw
    assert server_card("bundle", "--who", "server-tools", "--checkout", str(checkout), "--out", str(out)) == 144
    assert capfd.readouterr().err == (
        "server-card: server-tools' own tools are bundled without --who: server-card bundle --out FOLDER; nothing was written\n")
    assert os.listdir(out) == []


def test_a_name_that_is_not_a_project_name_is_refused(site, claw, out, capfd):
    checkout, _projects = claw
    assert server_card("bundle", "--who", "../x", "--checkout", str(checkout), "--out", str(out)) == 2
    assert capfd.readouterr().err == (
        "server-card: '../x' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit; "
        "nothing was written\n")


def test_changes_not_committed_are_refused_and_no_file_is_made(site, claw, out, tmp_path, capfd, monkeypatch):
    checkout, _projects = claw
    status = tmp_path / "status"
    status.write_text("?? forgotten.py\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(status))
    assert server_card("bundle", "--who", WHO, "--checkout", str(checkout), "--out", str(out)) == 144
    assert capfd.readouterr().err == (
        f"server-card: {checkout} has changes not committed: commit them first; nothing was written\n")
    assert os.listdir(out) == []


def test_a_folder_that_is_no_checkout_is_refused_in_the_words_of_install_with_nothing_written(site, claw, out, capfd, monkeypatch):
    checkout, _projects = claw
    monkeypatch.setenv("AFTER_TEST_GIT_FAIL", "rev-parse")
    assert server_card("bundle", "--who", WHO, "--checkout", str(checkout), "--out", str(out)) == 144
    assert capfd.readouterr().err == (
        f"server-card: {checkout} is not a git checkout (git exit 128): fatal: rev-parse failed, for the test; nothing was written\n")


def test_an_archive_that_is_no_release_leaves_nothing_behind(site, install, out, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    assert server_card("bundle", "--out", str(out)) == 144
    assert capfd.readouterr().err == (
        "server-card: git made an archive that is no release: the release holds no tar that can be read: the file is damaged; "
        "nothing was written\n")
    assert os.listdir(out) == []


def test_dry_run_writes_nothing_and_says_what_it_would_write(site, install, out, tmp_path, capfd):
    assert server_card("bundle", "--dry-run", "--out", str(out)) == 0
    assert os.listdir(out) == []
    assert capfd.readouterr().out == (
        f"server-card: would write {out}/server-tools-{ID}.release: server-tools {ID}; nothing was written.\n")
    assert "archive" not in [call[2] for call in git_calls(tmp_path)]


def test_the_file_is_whole_and_readable_by_everyone_and_no_partial_file_is_left(site, install, out):
    server_card("bundle", "--out", str(out))
    path = out / f"server-tools-{ID}.release"
    assert path.stat().st_mode & 0o777 == 0o644
    assert [name for name in os.listdir(out) if name.endswith(".partial")] == []


def test_a_cut_off_while_writing_leaves_no_file_and_says_so(site, install, out, capfd, monkeypatch):
    def broken(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "rename", broken)
    assert server_card("bundle", "--out", str(out)) == 144
    assert capfd.readouterr().err == (
        f"server-card: {out}/server-tools-{ID}.release could not be written: No space left on device; nothing was written\n")
    monkeypatch.undo()
    assert os.listdir(out) == []
