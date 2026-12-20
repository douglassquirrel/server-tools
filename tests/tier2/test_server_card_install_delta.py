"""Tier 2: server-card install sends only the files that changed (Miao task 88b; Request 23 from film-director-tools;
PLAN.md, "server-card install: send only the files that changed").

The install asks the server, in one ssh call, what the release now live holds; the Mac sends the new or different files and a
list of the others, which the server makes hard links of from that release. Like test_server_card_install.py, git is a
stand-in that archives an invented tree, and ssh is a stand-in that runs the server's command here, with the real sh, tar
and python3, on a folder of the test's own standing in for the server's disk; its name has a space and an apostrophe."""
import os
import sys

import pytest
from conftest import FIRST, SECOND

from servertools import servercard, servercarddelta

OLD = FIRST[:12]
NEW = SECOND[:12]


def server_card(*args):
    return servercard.main(list(args))


def tree_of(tmp_path):
    return tmp_path / "tree"


@pytest.fixture
def big(install, tmp_path):
    """An incompressible file of 300000 bytes in the invented tree: a release that is costly to send whole."""
    (tree_of(tmp_path) / "servertools" / "big.bin").write_bytes(os.urandom(300_000))


@pytest.fixture
def stdin_log(tmp_path, monkeypatch):
    path = tmp_path / "sent to the server"
    monkeypatch.setenv("AFTER_TEST_SSH_STDIN", str(path))
    return path


def size(path):
    return path.stat().st_size if path.exists() else 0


def first_install(capfd):
    assert server_card("install") == 0
    capfd.readouterr()


def second_commit(monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)


def tree_bytes(tmp_path):
    """The invented tree's regular files under the four paths install archives: (name, bytes)."""
    tree = tree_of(tmp_path)
    return {str(path.relative_to(tree)): path.read_bytes()
            for top in ("card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "servertools") for path in
            ([tree / top] if (tree / top).is_file() else sorted((tree / top).rglob("*"))) if path.is_file()}


def release_files(release):
    return {str(path.relative_to(release)): path.read_bytes() for path in sorted(release.rglob("*"))
            if path.is_file() and path.name != "INSTALLED"}


def test_the_first_install_asks_the_server_what_it_holds_and_then_sends_everything(site, install, big, stdin_log, capfd):
    assert server_card("install") == 0
    assert capfd.readouterr().out == (
        f"server-card: installed server-tools {OLD} on gex: {install}/current now points to releases/{OLD} "
        "(it pointed nowhere).\n")
    assert len(site.ssh_calls()) == 2
    assert size(stdin_log) > 300_000


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_second_install_sends_only_the_file_that_changed(site, install, tmp_path, big, stdin_log, monkeypatch, capfd):
    first_install(capfd)
    sent_before = size(stdin_log)
    (tree_of(tmp_path) / "servertools" / "card.py").write_text("VERSION = 2\n", encoding="utf-8")
    second_commit(monkeypatch)
    assert server_card("install") == 0
    total = sum(len(data) for data in tree_bytes(tmp_path).values())
    assert capfd.readouterr().out == (
        f"server-card: sent 1 of 9 files ({len('VERSION = 2' + chr(10))} of {total} bytes); the rest are linked from "
        f"releases/{OLD}.\n"
        f"server-card: installed server-tools {NEW} on gex: {install}/current now points to releases/{NEW} "
        f"(it pointed to releases/{OLD}).\n")
    assert size(stdin_log) - sent_before < 20_000
    assert os.readlink(install / "current") == f"releases/{NEW}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_new_release_holds_every_file_as_a_full_install_would(install, tmp_path, big, monkeypatch, capfd):
    first_install(capfd)
    (tree_of(tmp_path) / "servertools" / "card.py").write_text("VERSION = 2\n", encoding="utf-8")
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert release_files(install / "releases" / NEW) == tree_bytes(tmp_path)
    assert (install / "releases" / NEW / "INSTALLED").read_text(encoding="utf-8").startswith(f"server-tools {NEW}\n")
    assert (install / "releases" / OLD / "servertools" / "card.py").read_text(encoding="utf-8") == "VERSION = 1\n"


def test_a_file_that_is_the_same_is_a_hard_link_to_the_old_releases_and_a_changed_one_is_not(install, tmp_path, big,
                                                                                         monkeypatch, capfd):
    first_install(capfd)
    (tree_of(tmp_path) / "servertools" / "card.py").write_text("VERSION = 2\n", encoding="utf-8")
    second_commit(monkeypatch)
    assert server_card("install") == 0
    old, new = install / "releases" / OLD, install / "releases" / NEW
    same = os.stat(old / "servertools" / "big.bin")
    assert os.stat(new / "servertools" / "big.bin").st_ino == same.st_ino
    assert os.stat(new / "servertools" / "big.bin").st_nlink == 2
    assert os.stat(new / "servertools" / "card.py").st_ino != os.stat(old / "servertools" / "card.py").st_ino
    assert os.stat(new / "INSTALLED").st_ino != os.stat(old / "INSTALLED").st_ino


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_commit_with_nothing_changed_sends_no_file(install, tmp_path, big, stdin_log, monkeypatch, capfd):
    first_install(capfd)
    sent_before = size(stdin_log)
    second_commit(monkeypatch)
    assert server_card("install") == 0
    total = sum(len(data) for data in tree_bytes(tmp_path).values())
    assert capfd.readouterr().out.splitlines()[0] == (
        f"server-card: sent 0 of 9 files (0 of {total} bytes); the rest are linked from releases/{OLD}.")
    assert release_files(install / "releases" / NEW) == tree_bytes(tmp_path)
    assert size(stdin_log) - sent_before < 20_000


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_new_commit_no_longer_has_is_not_in_the_new_release(install, tmp_path, big, monkeypatch, capfd):
    (tree_of(tmp_path) / "servertools" / "old.py").write_text("OLD = 1\n", encoding="utf-8")
    first_install(capfd)
    (tree_of(tmp_path) / "servertools" / "old.py").unlink()
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert "sent 0 of 9 files" in capfd.readouterr().out
    assert not (install / "releases" / NEW / "servertools" / "old.py").exists()
    assert (install / "releases" / OLD / "servertools" / "old.py").exists()
    assert release_files(install / "releases" / NEW) == tree_bytes(tmp_path)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_damaged_on_the_server_is_sent_again_and_the_old_release_is_left_as_it_is(install, tmp_path, big,
                                                                                      monkeypatch, capfd):
    first_install(capfd)
    damaged = install / "releases" / OLD / "servertools" / "big.bin"
    damaged.write_bytes(b"damaged")
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert "sent 1 of 9 files" in capfd.readouterr().out
    assert (install / "releases" / NEW / "servertools" / "big.bin").read_bytes() == tree_bytes(tmp_path)[
        "servertools/big.bin"]
    assert damaged.read_bytes() == b"damaged"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_whose_mode_differs_on_the_server_is_sent_again(install, tmp_path, big, monkeypatch, capfd):
    first_install(capfd)
    os.chmod(install / "releases" / OLD / "card", 0o700)
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert "sent 1 of 9 files" in capfd.readouterr().out
    assert (install / "releases" / NEW / "card").stat().st_mode & 0o777 == 0o644


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_names_with_quotes_dollars_backticks_newlines_and_accents_are_linked_whole(install, tmp_path, monkeypatch,
                                                                                  capfd):
    folder = tree_of(tmp_path) / "servertools"
    odd = ["it's \"q\" $HOME `x`.txt", "é ü.txt", "line\nbreak.txt", "-rf", "a b  c.txt"]
    if sys.platform == "darwin":   # macOS's tar and file system turn an accented name from composed to decomposed: a Mac artifact
        odd.remove("é ü.txt")
    for name in odd:
        (folder / name).write_text(f"content of {name}\n", encoding="utf-8")
    first_install(capfd)
    (folder / "card.py").write_text("VERSION = 2\n", encoding="utf-8")
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert f"sent 1 of {8 + len(odd)} files" in capfd.readouterr().out
    new = install / "releases" / NEW / "servertools"
    for name in odd:
        assert (new / name).read_text(encoding="utf-8") == f"content of {name}\n"
        assert os.stat(new / name).st_nlink == 2
    assert release_files(install / "releases" / NEW) == tree_bytes(tmp_path)


def test_a_release_with_no_installed_file_is_not_trusted_and_everything_is_sent(install, tmp_path, big, stdin_log,
                                                                            monkeypatch, capfd):
    other = install / "releases" / "by hand"
    (other / "servertools").mkdir(parents=True)
    for name, data in tree_bytes(tmp_path).items():
        (other / name).write_bytes(data)
    os.symlink("releases/by hand", install / "current")
    assert server_card("install") == 0
    assert capfd.readouterr().out == (
        f"server-card: installed server-tools {OLD} on gex: {install}/current now points to releases/{OLD} "
        "(it pointed to releases/by hand).\n")
    assert size(stdin_log) > 300_000
    assert os.stat(install / "releases" / OLD / "servertools" / "big.bin").st_nlink == 1


def test_a_release_another_project_installed_is_not_used_and_everything_is_sent(install, tmp_path, big, stdin_log,
                                                                            monkeypatch, capfd):
    first_install(capfd)
    (install / "releases" / OLD / "INSTALLED").write_text("bench-tools abc\n2026-12-15T10:00:00Z\n", encoding="utf-8")
    sent_before = size(stdin_log)
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert "sent " not in capfd.readouterr().out
    assert size(stdin_log) - sent_before > 300_000


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_manifest_that_cannot_be_read_says_so_and_sends_everything(install, tmp_path, big, stdin_log, monkeypatch,
                                                                    capfd):
    first_install(capfd)
    monkeypatch.setattr(servercarddelta, "parse_manifest", lambda text: None)
    sent_before = size(stdin_log)
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert capfd.readouterr().out.splitlines()[0] == (
        "server-card: sending the whole commit: the release now live could not be read.")
    assert size(stdin_log) - sent_before > 300_000
    assert release_files(install / "releases" / NEW) == tree_bytes(tmp_path)


def test_an_archive_that_is_no_tar_still_fails_as_a_full_install_does(install, tmp_path, monkeypatch, capfd):
    first_install(capfd)
    second_commit(monkeypatch)
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    assert server_card("install") == 144
    assert "server-card: the install on gex failed" in capfd.readouterr().err
    assert not (install / "releases" / NEW).exists()
    assert os.readlink(install / "current") == f"releases/{OLD}"


def test_current_switched_by_another_install_in_the_meantime_refuses_and_changes_nothing(install, tmp_path, big,
                                                                                    monkeypatch, capfd):
    first_install(capfd)
    second_commit(monkeypatch)
    real = servercarddelta.plan_delta

    def switching(archive, files):
        delta = real(archive, files)
        (install / "releases" / "other").mkdir()
        (install / "current").unlink()
        os.symlink("releases/other", install / "current")
        return delta

    monkeypatch.setattr(servercarddelta, "plan_delta", switching)
    assert server_card("install") == 144
    assert capfd.readouterr().err == (
        "server-card: current changed while the install was prepared\n"   # the server's words, passed through
        "server-card: current on gex changed while the install was prepared: run it again; nothing was changed\n")
    assert os.readlink(install / "current") == "releases/other"
    assert not (install / "releases" / NEW).exists()
    assert list((install / "releases").glob("*.partial")) == []


def test_a_server_that_cannot_be_reached_for_the_manifest_is_143(site, install, capfd):
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert server_card("install") == 143
    assert "server-card: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err
    assert not os.path.lexists(install / "current")


def test_a_dry_run_still_asks_the_server_once_and_sends_nothing(site, install, big, stdin_log, capfd):
    assert server_card("install", "--dry-run") == 0
    assert len(site.ssh_calls()) == 1
    assert size(stdin_log) == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_files_git_archive_gives_664_and_775_are_the_same_once_the_server_has_taken_the_write_bits_off(
        install, tmp_path, big, monkeypatch, capfd):
    tree = tree_of(tmp_path)
    for path in tree.rglob("*"):
        if path.is_file():
            os.chmod(path, 0o775 if path.name == "card" else 0o664)
    first_install(capfd)
    old = install / "releases" / OLD
    assert os.stat(old / "card").st_mode & 0o777 == 0o755 and os.stat(old / "servertools" / "big.bin").st_mode & 0o777 == 0o644
    (tree / "servertools" / "card.py").write_text("VERSION = 2\n", encoding="utf-8")
    os.chmod(tree / "servertools" / "card.py", 0o664)
    second_commit(monkeypatch)
    assert server_card("install") == 0
    assert "sent 1 of 9 files" in capfd.readouterr().out
    new = install / "releases" / NEW
    assert os.stat(new / "servertools" / "big.bin").st_ino == os.stat(old / "servertools" / "big.bin").st_ino
    assert os.stat(new / "card").st_mode & 0o777 == 0o755
