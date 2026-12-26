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
from test_card_install_release import args, release_file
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

from servertools import (
    cardalthough,
    cardrelease,
    releaseinstall,
    servercard,
    servercarddelta,
    serverinstall,
)
from servertools.cardbase import CardError

NEW = SECOND[:12]
SAYS = ["miao miao drwxr-xr-x", "root film drwxrwxr-x", "root root drwxr-xrwx", ""]
BY_A_RULE = "root root drwxrwxr-x"          # an access rule (setfacl) for another account shows as a right of root's own group


def server_card(*args):
    return servercard.main(["install", *args])


@pytest.fixture
def as_root(monkeypatch):
    monkeypatch.setenv("PATH", f"{STUBS / 'rootfolder'}:{os.environ['PATH']}")


def words(folder, says):
    return (f"{folder} can be changed by another account than root ({says or 'whose it is cannot be read'}), who could put another release in the place of the one installed. "
            f"On that machine look at what lies in it, its releases too (sudo find {folder} ! -user root), then: sudo chown root:root {folder}; sudo chmod go-w {folder}")


# server-card install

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


@pytest.mark.parametrize("part", ["", "/server-tools", "/server-tools/releases"])
def test_nor_in_one_that_an_access_rule_gives_to_another(site, install, as_root, monkeypatch, capfd, part):
    test_root_installs_nothing_in_a_folder_that_another_account_could_change(site, install, as_root, monkeypatch, capfd, part, BY_A_RULE)


def test_nor_where_another_account_could_change_a_folder_above_the_one_that_holds_the_projects(site, install, as_root, monkeypatch, capfd):
    """Whoever owns /data can put another folder in the place of /data/work (gardener's I2 of its reading of da5126d, 26 December 2026)."""
    odd = str(install.parent.parent)
    monkeypatch.setenv("ROOTFOLDER_ODD", odd)
    monkeypatch.setenv("ROOTFOLDER_SAYS", SAYS[0])
    assert server_card() == 144
    assert capfd.readouterr() == ("", f"server-card: {words(odd, SAYS[0])}. Nothing was installed\n") and not install.exists()


def test_who_said_yes_is_not_written_there_either(site, install, as_root, monkeypatch):
    install.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ROOTFOLDER_ODD", "/server-tools")
    monkeypatch.setenv("ROOTFOLDER_SAYS", "miao miao drwxr-xr-x")
    done = subprocess.run(["sh", "-c", cardalthough.script(str(install.parent), "film said yes")], capture_output=True, text=True, check=False)
    assert done.returncode != 0 and done.stderr == f"{words(install, 'miao miao drwxr-xr-x')}\n" and not (install / "although-held.log").exists()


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


def test_a_release_is_on_the_disk_before_current_points_to_it_and_the_switch_is_too_before_it_is_said(tmp_path):
    data, asked = a_tar("card"), tmp_path / "syncs"
    env = {**os.environ, "PATH": f"{STUBS / 'rootfolder'}:{os.environ['PATH']}", "ROOTFOLDER_SYNCS": str(asked)}
    assert sent(tmp_path / "lab", data, len(data), env).returncode == 0
    assert asked.read_text(encoding="utf-8") == f"sync -f releases/{A}.partial: current is nowhere\nsync -f .: current is nowhere\nsync -f .: current is releases/{A}\n"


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
    """Every folder is root's, 755; odd has the mode given. What lies in a release is root's too."""
    real, real_lstat = os.stat, os.lstat

    def look_itself(path, *args, **more):
        found = list(real_lstat(path, *args, **more))
        found[4] = 0
        return os.stat_result(found)
    monkeypatch.setattr(os, "lstat", look_itself)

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


@pytest.mark.parametrize("part", ["", NAME, f"{NAME}/releases"])
def test_one_that_everybody_may_write_in_is_not_roots_own(projects, monkeypatch, part):  # noqa: F811
    put(projects, release())
    owned_by_root(monkeypatch, projects / part, 0o777)
    assert f"{projects / part} can be changed by another account than root (root " in refusal(projects, release(B, T2))


@pytest.mark.parametrize("mode", [0o775, 0o777])
def test_nor_one_above_the_projects_or_one_that_a_group_may_write_in_were_it_roots_own(projects, monkeypatch, mode):  # noqa: F811
    """An access rule (setfacl) for another account shows as a right of root's own group."""
    put(projects, release())
    for odd in (projects.parent, projects):
        with monkeypatch.context() as changed:
            owned_by_root(changed, odd, mode)
            assert f"{odd} can be changed by another account than root (root " in refusal(projects, release(B, T2))


def test_a_release_file_is_on_the_disk_before_current_points_to_it(projects, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(releaseinstall.os, "sync", lambda: asked.append((current(projects), (projects / NAME / "releases" / A / "INSTALLED").exists())))
    put(projects, release())
    assert asked == [(None, False), (None, True), (f"releases/{A}", True)]          # the first before it has its name


def test_who_said_yes_is_not_written_by_root_where_another_could_change_the_folder(projects, monkeypatch):  # noqa: F811
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(OSError, match="can be changed by another account than root"):
        cardalthough.write_here(str(projects), "film said yes")
    assert list(projects.iterdir()) == []


# What an account put in a release stays its own (gardener's M1, 25 December 2026, 18:09Z): root hands none of it on, and switches to no release that holds any

def ran_as_root(monkeypatch, program, *args, theirs=()):
    """One of the install's small programs, as root runs it; every file and folder is root's but those named in theirs."""
    real = os.lstat

    def look(path, *more, **others):
        found = list(real(path, *more, **others))
        found[4] = 999 if os.path.abspath(path) in map(str, theirs) else 0
        return os.stat_result(found)
    monkeypatch.setattr(os, "lstat", look)
    monkeypatch.setattr(os, "getuid", lambda: 0)
    monkeypatch.setattr("sys.argv", ["-c", *map(str, args)])
    exec(compile(program, "the program", "exec"), {"__name__": "__main__"})  # noqa: S102 (our own program, which the install sends)


@pytest.fixture
def live(tmp_path, monkeypatch):
    """A release that is live, of three files."""
    base = tmp_path / "lab"
    for name in ("card", "servertools/one.py", "servertools/more/two.py"):
        (base / "releases/aaa" / name).parent.mkdir(parents=True, exist_ok=True)
        (base / "releases/aaa" / name).write_text(f"{name}\n", encoding="utf-8")
        (base / "releases/aaa" / name).chmod(0o644)
    (base / "current").symlink_to("releases/aaa")
    monkeypatch.chdir(base)
    return base


ALL = ["card", "servertools/more/two.py", "servertools/one.py"]


@pytest.mark.parametrize("theirs, told", [("card", ALL[1:]), ("servertools/one.py", ALL[:2]), ("servertools", ["card"]), ("servertools/more", ["card", "servertools/one.py"]), (".", [])])
def test_a_file_that_an_account_could_change_is_not_told_as_there_so_it_is_sent(live, monkeypatch, capsys, theirs, told):
    ran_as_root(monkeypatch, servercarddelta.MANIFEST_PROGRAM, live, theirs=[os.path.normpath(live / "releases/aaa" / theirs)])
    assert sorted(servercarddelta.parse_manifest(capsys.readouterr().out)["files"]) == told


def test_nor_one_that_others_may_write(live, monkeypatch, capsys):
    (live / "releases/aaa/card").chmod(0o664)
    ran_as_root(monkeypatch, servercarddelta.MANIFEST_PROGRAM, live)
    assert sorted(servercarddelta.parse_manifest(capsys.readouterr().out)["files"]) == ALL[1:]


def linked(live, monkeypatch, *names, theirs=()):
    (live / "releases/bbb.partial").mkdir()
    (live / "releases/bbb.partial" / servercarddelta.UNCHANGED_NAME).write_text("".join(f"{name}\0" for name in names), encoding="utf-8")
    ran_as_root(monkeypatch, servercarddelta.LINK_PROGRAM, "releases/bbb.partial", "releases/aaa", theirs=[live / "releases/aaa" / name for name in theirs])


@pytest.mark.parametrize("theirs", ["servertools/one.py", "servertools"])
def test_one_that_became_so_since_is_not_linked_into_the_new_release(live, monkeypatch, capsys, theirs):
    with pytest.raises(SystemExit) as ended:
        linked(live, monkeypatch, "card", "servertools/one.py", theirs=[theirs])
    assert ended.value.code == 1 and not (live / "releases/bbb.partial/servertools/one.py").exists()
    assert capsys.readouterr().err == "server-card: servertools/one.py of the release now live is not root's alone: run the install again\n"


def test_what_is_roots_is_linked_as_before(live, monkeypatch):
    linked(live, monkeypatch, *ALL)
    assert all(os.path.samefile(live / "releases/aaa" / name, live / "releases/bbb.partial" / name) for name in ALL)


def not_roots(folder, first):
    return (f"{folder} is a release that is not root's alone ({first}): an account put it there, or could change it still, and what root or another person runs from it would be theirs. "
            f"Take it out of the way: sudo mv {folder} {folder.parent.parent}/{folder.name}.not-roots")


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_root_does_not_switch_to_a_release_that_is_there_and_not_roots(site, install, as_root, monkeypatch, capfd, flags):
    assert server_card() == 0
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    there = install / "releases" / NEW
    there.mkdir()
    monkeypatch.setenv("ROOTFOLDER_THEIRS", f"releases/{NEW}")
    capfd.readouterr()
    assert server_card(*flags) == 144
    assert not_roots(there, f"{there}/card") in capfd.readouterr().err and os.readlink(install / "current") == f"releases/{FIRST[:12]}"


def in_use(folder, first):
    return (f"{folder} is the release in use, and it is not root's alone ({first}): an account put it there, or could change it still, and what root or another person runs from it would be theirs. "
            "Leave it where it is until another is in use, or nothing of this project runs any more: install another release first, "
            f"then take this one out of the way: sudo mv {folder} {folder.parent.parent}/{folder.name}.not-roots; after that it can be installed again")


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_the_release_in_use_is_not_told_to_be_moved_away(site, install, as_root, monkeypatch, capfd, flags):
    """current would point nowhere from then on: no card and no server-job."""
    assert server_card() == 0
    monkeypatch.setenv("ROOTFOLDER_THEIRS", f"releases/{FIRST[:12]}")
    capfd.readouterr()
    assert server_card(*flags) == 144
    there = install / "releases" / FIRST[:12]
    assert in_use(there, f"{there}/card") in capfd.readouterr().err and (install / "current/INSTALLED").exists()


def two_releases_of_which_one_is_not_roots(projects, monkeypatch, id_):  # noqa: F811
    """A and B installed by card, B in use, as if by root; but the file run of the one named is another account's. That release's folder."""
    put(projects, release())
    put(projects, release(B, T2), NOW2)
    for folder, names, files in os.walk(projects):
        for name in (*names, *files):
            if not os.path.islink(os.path.join(folder, name)):
                os.chmod(os.path.join(folder, name), 0o755)
    owned_by_root(monkeypatch)
    there, real = projects / NAME / "releases" / id_, os.lstat

    def look(path, *args, **more):
        found = list(real(path, *args, **more))
        found[4] = 999 if str(path) == str(there / "run") else 0
        return os.stat_result(found)
    monkeypatch.setattr(os, "lstat", look)
    return there


def test_nor_does_card_install_it(projects, monkeypatch):  # noqa: F811
    there = two_releases_of_which_one_is_not_roots(projects, monkeypatch, A)
    for flags in ({"allow_older": True}, {"allow_older": True, "dry_run": True}):
        assert refusal(projects, release(), **flags) == f"card: install-release: {not_roots(there, there / 'run')}; nothing was changed"
    assert current(projects) == f"releases/{B}"


@pytest.mark.parametrize("dry_run", [False, True])
def test_nor_does_card_go_back_to_it_and_it_says_the_way_back_that_there_is(projects, monkeypatch, dry_run):  # noqa: F811
    there = two_releases_of_which_one_is_not_roots(projects, monkeypatch, A)
    with pytest.raises(releaseinstall.CardError) as caught:
        releaseinstall.go_back(NAME, projects, dry_run)
    assert (caught.value.code, caught.value.message) == (132, f"card: install-release: {not_roots(there, there / 'run')}; then install it anew from its release file: card install-release FILE --allow-older; nothing was changed")
    assert current(projects) == f"releases/{B}"


@pytest.mark.parametrize("dry_run", [False, True])
def test_the_release_in_use_that_is_not_roots_is_said_where_there_is_nothing_else_to_do(projects, monkeypatch, dry_run):  # noqa: F811
    there = two_releases_of_which_one_is_not_roots(projects, monkeypatch, B)
    assert refusal(projects, release(B, T2), dry_run=dry_run) == f"card: install-release: {in_use(there, there / 'run')}; nothing was changed"


@pytest.mark.parametrize("mask", [0o002, 0o077])
def test_a_release_has_its_own_rights_whatever_the_umask_of_whoever_installs_it(projects, mask):  # noqa: F811
    """One that root's group may write in was refused by --back as another account's; one that is shut to others runs for nobody else."""
    before = os.umask(mask)
    try:
        put(projects, release())
        assert os.umask(mask) == mask                # put back
    finally:
        os.umask(before)
    top = projects / NAME / "releases"
    found = {str(path.relative_to(top)): path.stat().st_mode & 0o777 for path in (top, top / A, top / A / "film", top / A / "film/main.py", top / A / "INSTALLED", top / A / "run")}
    assert found == {".": 0o755, A: 0o755, f"{A}/film": 0o755, f"{A}/film/main.py": 0o644, f"{A}/INSTALLED": 0o644, f"{A}/run": 0o755}


# On the disk before it has its name (gardener's M2): a power cut would else leave half a release that the next install takes for a whole one

def test_a_release_is_on_the_disk_before_it_has_its_name(tmp_path):
    data, asked = a_tar("card"), tmp_path / "syncs"
    env = {**os.environ, "PATH": f"{STUBS / 'rootfolder'}:{os.environ['PATH']}", "ROOTFOLDER_SYNCS": str(asked)}
    assert sent(tmp_path / "lab", data, len(data), env).returncode == 0
    assert asked.read_text(encoding="utf-8").splitlines()[0] == f"sync -f releases/{A}.partial: current is nowhere"


def test_a_release_file_is_too(projects, monkeypatch):  # noqa: F811
    asked, releases = [], projects / NAME / "releases"
    monkeypatch.setattr(releaseinstall.os, "sync", lambda: asked.append(sorted(path.name for path in releases.iterdir() if (path / "INSTALLED").exists())))
    put(projects, release())
    assert asked[0] == [f"{A}.partial"] and asked[1] == [A]


# What is said of current is so (gardener's I4)

@pytest.mark.parametrize("second", [False, True])
def test_a_fault_after_the_switch_is_not_told_as_current_not_changed(site, install, as_root, monkeypatch, capfd, second):
    if second:
        assert server_card() == 0
        monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    monkeypatch.setenv("ROOTFOLDER_SYNC_FAILS", ".")
    if second:                                       # the one before the switch is well
        monkeypatch.setenv("ROOTFOLDER_SYNC_FAILS_AFTER", f"releases/{NEW}")
    capfd.readouterr()
    assert server_card() == 144
    id_ = NEW if second else FIRST[:12]
    assert capfd.readouterr().err.splitlines()[-1] == (f"server-card: current on gex points to releases/{id_} now, but that could not be written out to the disk (the server's words above), so a power cut may undo it: "
                                                       "look at the disk, then make the same install again")
    assert os.readlink(install / "current") == f"releases/{id_}"


def test_a_dry_run_that_could_not_ask_does_not_say_that_current_points_nowhere(site, install, monkeypatch, tmp_path, capfd):
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-refuses'}:{os.environ['PATH']}")
    assert server_card("--sudo", "--dry-run") == 144
    assert capfd.readouterr() == ("", "server-card: where current points could not be asked on gex (exit 1): sudo: a password is required. Nothing was installed\n")


# A projects folder that is given by a relative name (gardener's M4 of its reading of 27cd707, 26 December 2026): its way was looked at from / on, where no such folder is, so nothing was refused

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_projects_folder_given_by_a_relative_name_is_looked_at_where_it_is(tmp_path, projects, clock, monkeypatch):  # noqa: F811
    (projects / NAME).mkdir()
    monkeypatch.chdir(projects)
    file = str(release_file(tmp_path))
    owned_by_root(monkeypatch, projects / NAME, 0o775)
    with pytest.raises(CardError, match=f"^card: install-release: {projects / NAME} can be changed by another account than root "):
        cardrelease.command_install_release(args(file=file, projects="."), clock)
    assert list((projects / NAME).iterdir()) == []
