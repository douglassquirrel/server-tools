"""Tier 2: what server-card install unpacks on the server is writable by its owner only, whatever modes the archive
carries and whatever the server's umask: card refuses a service file or folder its group or others can write, and
`git archive` gives entries 664 and 775 by default (its tar.umask, 0002), which root's tar keeps (Miao task 45;
model-manager-tools' reply on its Request 02, 11 December 2026).

git and ssh are the stand-ins of test_server_card_install.py; the invented trees carry group-writable modes, and the
install runs under umask 002, so the stand-in server's tar keeps them as the real one does."""
import os
import stat

import pytest

from servertools import servercard

WRITABLE_BY_OTHERS = stat.S_IWGRP | stat.S_IWOTH


def server_card(*args):
    return servercard.main(list(args))


def group_writable(tree):
    """Make every file 664, every folder 775, and the tree's top folder too."""
    for root, dirs, files in os.walk(tree):
        for name in files:
            os.chmod(os.path.join(root, name), 0o664)
        for name in dirs:
            os.chmod(os.path.join(root, name), 0o775)
    os.chmod(tree, 0o775)


def writable_by_others(folder):
    """Each path under folder, the folder too, that its group or others can write, with its mode."""
    found = []
    for root, dirs, files in os.walk(folder):
        for name in [""] + dirs + files:
            path = os.path.join(root, name) if name else root
            mode = os.lstat(path).st_mode
            if not stat.S_ISLNK(mode) and mode & WRITABLE_BY_OTHERS:
                found.append((os.path.relpath(path, folder), oct(mode & 0o777)))
    return sorted(set(found))


@pytest.fixture
def umask_002():
    old = os.umask(0o002)
    yield
    os.umask(old)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 45)")
def test_server_tools_own_release_is_writable_by_its_owner_only(site, install, tmp_path, umask_002):
    group_writable(tmp_path / "tree")
    assert server_card("install") == 0
    release = install / "releases" / os.readlink(install / "current").split("/")[1]
    assert (release / "card").exists()
    assert writable_by_others(release) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 45)")
def test_a_projects_release_is_writable_by_its_owner_only(site, claw, tmp_path, umask_002):
    checkout, projects = claw
    tree = tmp_path / "claw tree"
    (tree / "services").mkdir()
    (tree / "services" / "chat.conf").write_text("START=sh -c 'echo up'\n", encoding="utf-8")
    group_writable(tree)
    os.chmod(tree / "bench", 0o775)
    assert server_card("install", "--who", "model-manager-tools", "--checkout", str(checkout)) == 0
    folder = projects / "model-manager-tools"
    release = folder / "releases" / os.readlink(folder / "current").split("/")[1]
    assert (release / "services" / "chat.conf").exists()
    assert writable_by_others(release) == []
    assert os.stat(release / "bench").st_mode & 0o777 == 0o755   # still a program its owner and others can run
