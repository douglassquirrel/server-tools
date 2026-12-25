"""Tier 2: an install made by root, `server-card install` with --sudo or as root and `card install-release` (our own find and gardener's I4, 25 December 2026). Whoever can change a project's folder can put another release in the place of the one installed, or a link where root
writes, so root installs nothing in a folder that another account could change. The release must have arrived whole, and must be on the disk before current points to it; and a connection lost meanwhile is not said to have changed nothing. ssh runs the server's scripts here, with
stand-ins for id, stat and sync (tests/stubs/rootfolder)."""
import io
import os
import stat
import subprocess
import tarfile

import pytest
from conftest import FIRST, SECOND, STUBS
from test_release_install import (  # noqa: F401
    NAME,
    NOW2,
    T2,
    A,
    B,
    current,
    projects,
    put,
    refusal,
    release,
    snapshot,
)

from servertools import cardalthough, releaseinstall, servercard, serverinstall

NEW = SECOND[:12]
SAYS = ["miao miao drwxr-xr-x", "root film drwxrwxr-x", "root root drwxr-xrwx", ""]


def server_card(*args):
    return servercard.main(["install", *args])


@pytest.fixture
def as_root(monkeypatch):
    monkeypatch.setenv("PATH", f"{STUBS / 'rootfolder'}:{os.environ['PATH']}")


def words(folder, says):
    return (f"{folder} can be changed by another account than root ({says or 'whose it is cannot be read'}), who could put another release in the place of the one installed. "
            f"On that machine look at what lies in it, then: sudo chown root:root {folder}; sudo chmod go-w {folder}")


# server-card install

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("part", ["", "/server-tools", "/server-tools/releases"])
@pytest.mark.parametrize("says", SAYS)
def test_root_installs_nothing_in_a_folder_that_another_account_could_change(site, install, as_root, monkeypatch, capfd, part, says):
    assert server_card() == 0
    odd = f"{install.parent}{part}"
    before = snapshot(install)
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    monkeypatch.setenv("ROOTFOLDER_ODD", odd)
    monkeypatch.setenv("ROOTFOLDER_SAYS", says)
    capfd.readouterr()
    for flags in ((), ("--dry-run",)) if says == SAYS[0] else ((),):
        assert server_card(*flags) == 144
        assert capfd.readouterr() == ("", f"server-card: {words(odd, says)}. Nothing was installed\n")
    assert snapshot(install) == before


def test_a_folder_that_roots_own_group_may_change_is_roots(site, install, as_root, monkeypatch):
    monkeypatch.setenv("ROOTFOLDER_ODD", "/server-tools")
    monkeypatch.setenv("ROOTFOLDER_SAYS", "root root drwxrwxr-x")
    assert server_card() == 0 and server_card() == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_who_said_yes_is_not_written_there_either(site, install, as_root, monkeypatch):
    install.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ROOTFOLDER_ODD", "/server-tools")
    monkeypatch.setenv("ROOTFOLDER_SAYS", "miao miao drwxr-xr-x")
    done = subprocess.run(["sh", "-c", cardalthough.script(str(install.parent), "film said yes")], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and done.stderr == f"{words(install, 'miao miao drwxr-xr-x')}\n" and not (install / "although-held.log").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("there", [True, False])
def test_nor_through_a_link(tmp_path, there):
    (tmp_path / "server-tools").mkdir()
    other = tmp_path / "a file of the machine's"
    if there:
        other.write_text("as it was\n", encoding="utf-8")
    (tmp_path / "server-tools/although-held.log").symlink_to(other)
    done = subprocess.run(["sh", "-c", cardalthough.script(str(tmp_path), "film said yes")], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "is a link" in done.stderr
    with pytest.raises(OSError):
        cardalthough.write_here(str(tmp_path), "film said yes")
    assert other.read_text(encoding="utf-8") == "as it was\n" if there else not other.exists()


# Whole, and on the disk

def a_tar(*names):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 600
            tar.addfile(info, io.BytesIO(b"x" * 600))
    return out.getvalue()


def sent(folder, data, size, env=None):
    return subprocess.run(["sh", "-c", serverinstall.install_script(str(folder), A, "2026-12-25T10:00:00Z", "lab", size)], input=data, capture_output=True, check=False, env=env)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_send_that_was_cut_off_between_two_files_is_no_release(tmp_path):
    """GNU tar takes such a stream for a whole one."""
    data = a_tar("card", "cleanroom")
    cut = data[:512 + 1024]                          # the first file, whole, and nothing after it
    done = sent(tmp_path / "lab", cut, len(data))
    assert done.returncode == 1 and done.stderr.decode() == f"server-card: the release did not arrive whole: 1536 of {len(data)} bytes\n"
    assert list((tmp_path / "lab/releases").iterdir()) == [] and not (tmp_path / "lab/current").exists()
    done = sent(tmp_path / "lab", data, len(data))   # sent again it is whole
    assert done.returncode == 0 and sorted(path.name for path in (tmp_path / "lab/releases" / A).iterdir()) == ["INSTALLED", "card", "cleanroom"]
    assert [path.name for path in (tmp_path / "lab/releases").iterdir()] == [A]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_is_on_the_disk_before_current_points_to_it_and_the_switch_is_too_before_it_is_said(tmp_path):
    data, asked = a_tar("card"), tmp_path / "syncs"
    env = {**os.environ, "PATH": f"{STUBS / 'rootfolder'}:{os.environ['PATH']}", "ROOTFOLDER_SYNCS": str(asked)}
    assert sent(tmp_path / "lab", data, len(data), env).returncode == 0
    assert asked.read_text(encoding="utf-8") == f"sync -f .: current is nowhere\nsync -f .: current is releases/{A}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("second", [False, True])
def test_a_connection_lost_during_the_install_leaves_it_unknown_whether_current_was_switched(site, install, monkeypatch, capfd, second):
    if second:                                       # then only what changed is sent
        assert server_card() == 0
        monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    capfd.readouterr()
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "current.new")
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_card() == 143
    err = capfd.readouterr().err.splitlines()[-1]
    assert err == ("server-card: the connection to gex was lost during the install (ssh exit 255): it is not known whether current was switched. "
                   "server-card install --dry-run says where it points; the same install can be made again")
    assert server_card() == 0 and os.readlink(install / "current") == f"releases/{NEW if second else FIRST[:12]}"


# card install-release

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_is_not_installed_by_root_where_another_could_change_the_folder(projects, monkeypatch):  # noqa: F811
    put(projects, release())
    before = snapshot(projects)
    monkeypatch.setattr(os, "geteuid", lambda: 0)    # the folders are the test's own account's
    for flags in ({}, {"dry_run": True}):
        said = refusal(projects, release(B, T2), **flags)
        assert said.startswith(f"card: install-release: {projects} can be changed by another account than root (") and said.endswith("; nothing was changed")
    with pytest.raises(releaseinstall.CardError) as caught:
        releaseinstall.go_back(NAME, projects)
    assert caught.value.code == 132 and "can be changed by another account" in caught.value.message
    assert snapshot(projects) == before


def owned_by_root(monkeypatch, odd=None, mode=0o755):
    """Every folder is root's, 755; odd has the mode given."""
    real = os.stat

    def look(path, *args, **more):
        found = list(real(path, *args, **more))
        if stat.S_ISDIR(found[0]):
            found[0], found[4], found[5] = 0o40000 | (mode if str(path) == str(odd) else 0o755), 0, 0
        return os.stat_result(found)
    monkeypatch.setattr(os, "stat", look)
    monkeypatch.setattr(os, "geteuid", lambda: 0)


def test_root_installs_in_folders_that_are_its_own(projects, monkeypatch):  # noqa: F811
    owned_by_root(monkeypatch)
    assert put(projects, release()) == 0 and put(projects, release(B, T2), NOW2) == 0 and current(projects) == f"releases/{B}"
    assert releaseinstall.go_back(NAME, projects) == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("part", ["", NAME, f"{NAME}/releases"])
def test_one_that_everybody_may_write_in_is_not_roots_own(projects, monkeypatch, part):  # noqa: F811
    put(projects, release())
    owned_by_root(monkeypatch, projects / part, 0o777)
    assert f"{projects / part} can be changed by another account than root (root " in refusal(projects, release(B, T2))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_file_is_on_the_disk_before_current_points_to_it(projects, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(releaseinstall.os, "sync", lambda: asked.append((current(projects), (projects / NAME / "releases" / A / "INSTALLED").exists())))
    put(projects, release())
    assert asked == [(None, True), (f"releases/{A}", True)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_who_said_yes_is_not_written_by_root_where_another_could_change_the_folder(projects, monkeypatch):  # noqa: F811
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(OSError, match="can be changed by another account than root"):
        cardalthough.write_here(str(projects), "film said yes")
    assert list(projects.iterdir()) == []
