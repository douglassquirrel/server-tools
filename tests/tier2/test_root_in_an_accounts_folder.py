"""Tier 2: root writes and deletes by path in no account's folder (finding 12 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a). Whoever owns a folder on the way can put a link there between the look and the deed, and root wrote or deleted elsewhere. So
`server-copy rm` opens each folder inside the one before it and removes what lies in the open one; `server-copy put` through a login that is root becomes the account whose the place is; `folder-links` makes what lies in an account's folder as that account; `accept --scratch` and
`packages fetch` refuse. The tests are not root: what their own user made counts as root's, until a test says whose it is."""
import json
import os
import subprocess
import sys

import pytest
from conftest import STUBS

from servertools import (
    copyremove,
    serverburnin,
    serverfolderlinks,
    serverpackages,
    whoseplace,
)

ANA = 4711


# server-copy rm

@pytest.fixture
def lab(tmp_path, monkeypatch):
    """A project's folder with a run in it, and a folder of the machine's with one of the same name."""
    top = tmp_path.resolve()
    for folder in ("work/lab/runs/one", "machine/one"):
        (top / folder).mkdir(parents=True)
        (top / folder / "a.txt").write_text("kept\n", encoding="utf-8")
    monkeypatch.chdir(top)
    return top


def removed(monkeypatch, capfd, lab, path):
    """What the server's program answers, run here, in this process: so that a test can act between its look and its deed."""
    monkeypatch.setattr(sys, "argv", ["-c", json.dumps({"pairs": [[str(path), f"{lab}/work/lab"]], "dry_run": False})])
    try:
        exec(compile(copyremove.REMOVE, "the program", "exec"), {"__name__": "__main__"})  # noqa: S102 (our own program, which rm sends)
    except SystemExit:
        pass
    return [json.loads(line) for line in capfd.readouterr().out.splitlines()]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_rm_follows_no_link_that_was_put_on_the_way_after_the_look(monkeypatch, capfd, lab):
    """A big folder gives time: while it is measured, its owner moves the folder above it away, and puts a link to a folder of the machine's there."""
    real = os.walk

    def and_swapped(*args, **more):
        if (lab / "work/lab/runs").is_dir() and not (lab / "work/lab/runs").is_symlink():
            (lab / "work/lab/runs").rename(lab / "work/lab/moved")
            (lab / "work/lab/runs").symlink_to(lab / "machine")
        return real(*args, **more)
    monkeypatch.setattr(os, "walk", and_swapped)
    assert removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")[-1] == {"done_all": True}
    assert (lab / "machine/one/a.txt").read_text(encoding="utf-8") == "kept\n" and not (lab / "work/lab/moved/one").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_rm_refuses_a_link_on_the_way_that_leads_out_and_back_in(monkeypatch, capfd, lab):
    """The link that is to be removed lies outside the project's folder, though it leads into it."""
    (lab / "machine/back").symlink_to(lab / "work/lab/runs/one")
    (lab / "work/lab/out").symlink_to(lab / "machine")
    path = f"{lab}/work/lab/out/back"
    assert removed(monkeypatch, capfd, lab, path) == [{"error": "outside_link", "path": path, "folder": f"{lab}/work/lab"}]
    assert (lab / "machine/back").is_symlink()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_rm_says_when_the_folder_on_the_way_changed_under_its_look(monkeypatch, capfd, lab):
    real = os.path.realpath

    def and_swapped(path, *args, **more):
        found = real(path, *args, **more)
        if str(path).endswith("/runs") and not (lab / "work/lab/runs").is_symlink():
            (lab / "work/lab/runs").rename(lab / "work/lab/moved")
            (lab / "work/lab/runs").symlink_to(lab / "machine")
        return found
    monkeypatch.setattr(os.path, "realpath", and_swapped)
    [answer] = removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")
    assert answer["error"] == "changed" and answer["path"] == f"{lab}/work/lab/runs/one"
    assert (lab / "machine/one/a.txt").exists() and (lab / "work/lab/moved/one/a.txt").exists()


# Whose a place is

@pytest.fixture
def owners(monkeypatch):
    """whoseplace's look at whose a path is: every one is ours, but for those named here."""
    named, real = {}, os.lstat

    def facts(path):
        found = list(real(path))
        found[4] = named.get(str(path), os.getuid())
        return os.stat_result(found)
    monkeypatch.setattr(whoseplace, "facts_of", facts)
    return named


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_place_that_only_we_could_change_is_nobody_elses(tmp_path, owners):
    assert whoseplace.account_of(f"{tmp_path}/not/there/yet") is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("odd", ["work", "work/lab"])
def test_the_first_folder_on_the_way_that_is_anothers_says_whose_the_place_is(tmp_path, owners, odd):
    top = tmp_path.resolve()
    (top / "work/lab").mkdir(parents=True)
    owners[f"{top}/work/lab"], owners[f"{top}/{odd}"] = 815, ANA
    assert whoseplace.account_of(f"{top}/work/lab/in/deep") == ANA


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_link_on_the_way_counts_by_its_owner_and_by_where_it_leads(tmp_path, owners):
    top = tmp_path.resolve()
    (top / "disk/lab").mkdir(parents=True)
    (top / "in").symlink_to(top / "disk/lab")
    assert whoseplace.account_of(f"{top}/in/x") is None
    owners[f"{top}/disk"] = ANA
    assert whoseplace.account_of(f"{top}/in/x") == ANA
    owners.update({f"{top}/disk": os.getuid(), f"{top}/in": 815})
    assert whoseplace.account_of(f"{top}/in/x") == 815


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("mode", [0o775, 0o757])
def test_a_folder_that_many_may_write_in_is_nobodys_place(tmp_path, owners, mode):
    folder = tmp_path.resolve() / "shared"
    folder.mkdir()
    folder.chmod(mode)
    with pytest.raises(whoseplace.Shared, match=f"^{folder} may be written in by a group or by everybody, so it is not known whose what is made there is to be$"):
        whoseplace.account_of(f"{folder}/x")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_like_tmp_is_no_hindrance(tmp_path, owners):
    folder = tmp_path.resolve() / "tmp"
    folder.mkdir()
    folder.chmod(0o1777)
    assert whoseplace.account_of(f"{folder}/x") is None


# server-copy put: the program that unpacks on the server

@pytest.fixture
def put(tmp_path, monkeypatch, owners):
    """Runs the program's own steps, as if as root, up to the tar: which account it became, and the tar's words with the folder that it stands in."""
    def run(folder):
        became, ran = [], []
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(whoseplace, "become", became.append)
        monkeypatch.setattr(os, "execvp", lambda program, words: ran.append((words, os.getcwd())))
        monkeypatch.chdir(tmp_path)
        from servertools import copyput
        return copyput.unpack(str(folder)), became, ran
    return run


UNPACKS = ["tar", "--delay-directory-restore", "--no-same-owner", "-xf", "-"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_put_as_root_in_a_place_of_roots_stays_root_and_keeps_no_owners_number(put, tmp_path):
    folder = tmp_path.resolve() / "in/deep"
    assert put(folder) == (None, [], [(UNPACKS, str(folder))])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_put_as_root_in_an_accounts_folder_becomes_that_account_before_it_makes_anything(put, tmp_path, owners):
    folder = tmp_path.resolve() / "lab"
    folder.mkdir()
    owners[str(folder)] = ANA
    made = []
    assert put(folder / "in")[1:] == ([ANA], [(UNPACKS, f"{folder}/in")]) and made == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_put_as_root_refuses_a_folder_that_many_may_write_in(put, tmp_path, capfd):
    folder = tmp_path.resolve() / "shared"
    folder.mkdir()
    folder.chmod(0o777)
    assert put(folder / "in") == (4, [], [])
    assert capfd.readouterr().err == f"server-copy: {folder} may be written in by a group or by everybody, so it is not known whose what is made there is to be: give --run-as ACCOUNT, or another folder; nothing was unpacked\n"
    assert not (folder / "in").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_put_as_root_looks_again_once_all_is_made(put, tmp_path, monkeypatch, owners, capfd):
    """In a folder like /tmp anybody can make the name first."""
    folder = tmp_path.resolve() / "in"
    real = os.makedirs

    def and_taken(path, *args, **more):
        real(path, *args, **more)
        owners[str(folder)] = ANA
    monkeypatch.setattr(os, "makedirs", and_taken)
    assert put(folder) == (4, [], []) and f"{folder} is another account's now" in capfd.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_program_is_whole_as_it_is_sent(tmp_path):
    """It is sent as text, and uses nothing of ours on the server."""
    folder = tmp_path / "it's $HOME é"
    from servertools import copyput
    tar = subprocess.run(["tar", "-C", str(STUBS), "-cf", "-", "servertar"], capture_output=True, check=True).stdout
    env = {**os.environ, "PATH": f"{STUBS / 'servertar'}:/usr/bin:/bin"}
    done = subprocess.run(copyput.command(str(folder)), input=tar, capture_output=True, check=False, cwd=tmp_path, env=env)
    assert (done.returncode, done.stderr) == (0, b"") and (folder / "servertar/tar").exists()


# folder-links

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_folder_links_makes_what_lies_in_an_accounts_folder_as_that_account(tmp_path, monkeypatch, owners, capfd):
    root = tmp_path.resolve() / "root"
    (root / "proc").mkdir(parents=True)
    (root / "data/work/lab").mkdir(parents=True)
    (root / "proc/mounts").write_text("/dev/nvme1n1p1 /data/work ext4 rw 0 0\n", encoding="utf-8")
    owners[f"{root}/data/work/lab"] = ANA
    acted, real = [], os.mkdir
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverfolderlinks, "ROOT", root)
    monkeypatch.setattr(whoseplace, "act_as", lambda number: acted.append(number))
    monkeypatch.setattr(os, "mkdir", lambda path, *more: (acted.append(os.path.basename(path)), real(path, *more))[1])
    assert serverfolderlinks.folder_links(["/data/hf=/data/work/lab/hf", "/data/q=/data/work/q"], False, False) == 0
    assert acted == [ANA, "hf", os.getuid(), "q"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_folder_links_refuses_a_place_that_many_may_write_in(tmp_path, monkeypatch, owners, capfd):
    root = tmp_path.resolve() / "root"
    (root / "proc").mkdir(parents=True)
    (root / "data/work").mkdir(parents=True)
    (root / "data/work").chmod(0o777)
    (root / "proc/mounts").write_text("/dev/nvme1n1p1 /data/work ext4 rw 0 0\n", encoding="utf-8")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverfolderlinks, "ROOT", root)
    assert serverfolderlinks.folder_links(["/data/hf=/data/work/hf"], False, False) == 247
    assert "/data/work may be written in by a group or by everybody" in capfd.readouterr().err and not (root / "data/work/hf").exists()


# accept --scratch

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("odd", ["", "burn-in"])
def test_a_scratch_folder_that_another_account_could_change_is_refused_by_root(tmp_path, monkeypatch, odd):
    """fio opens the file anew for each pass: a link in its place would have root write over what it leads to."""
    top = tmp_path.resolve() / "disk"
    (top / "burn-in").mkdir(parents=True)
    (top / odd).chmod(0o777)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(serverburnin.Refused) as caught:
        serverburnin.scratch_load("fio", f"{top}/burn-in", 60)
    assert f"--scratch {top}/burn-in: {(top / odd)} can be changed by another account than root (" in str(caught.value) and str(caught.value).endswith(
        "who could put a link in the place of the scratch file, and root would write over what it leads to: name a folder that is root's alone on that disk")


def test_one_that_is_roots_alone_is_right_and_no_other_login_is_asked(tmp_path, monkeypatch):
    folder = tmp_path.resolve() / "burn-in"
    folder.mkdir()
    assert serverburnin.scratch_load("fio", str(folder), 60)
    folder.chmod(0o777)
    assert serverburnin.scratch_load("fio", str(folder), 60)


# packages fetch

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_packages_fetch_as_root_in_an_accounts_folder_is_refused(tmp_path, monkeypatch, capfd):
    """apt reads its settings from the work folder beside OUT, and they can name commands."""
    top = tmp_path.resolve() / "home"
    top.mkdir()
    top.chmod(0o777)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert serverpackages.fetch(f"{top}/debs", "resolute", "amd64", ["tlog"], [], True, 1) == 186
    assert f"packages: {top} can be changed by another account than root (" in (err := capfd.readouterr().err)
    assert err.endswith(f"who could have apt, whose settings lie beside {top}/debs, run something as root: fetch needs no root: run it as yourself\n") and list(top.iterdir()) == []
