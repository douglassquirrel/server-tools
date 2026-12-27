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
NOBODYS = 1501                    # the number that a file's owner has on some Mac; 501 is often who runs the tests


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


def test_rm_refuses_a_link_on_the_way_that_leads_out_and_back_in(monkeypatch, capfd, lab):
    """The link that is to be removed lies outside the project's folder, though it leads into it."""
    (lab / "machine/back").symlink_to(lab / "work/lab/runs/one")
    (lab / "work/lab/out").symlink_to(lab / "machine")
    path = f"{lab}/work/lab/out/back"
    assert removed(monkeypatch, capfd, lab, path) == [{"error": "outside_link", "path": path, "folder": f"{lab}/work/lab"}]
    assert (lab / "machine/back").is_symlink()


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
    monkeypatch.setattr(whoseplace, "name_of", {ANA: "ana", 815: "ben"}.get, raising=False)          # NOBODYS has none
    return named


def test_a_place_that_only_we_could_change_is_nobody_elses(tmp_path, owners):
    assert whoseplace.account_of(f"{tmp_path}/not/there/yet") is None


@pytest.mark.parametrize("above, owner", [(None, "root"), (ANA, "ana")])
def test_a_folder_whose_owner_has_no_name_there_is_refused_with_the_line_that_mends_it(tmp_path, owners, above, owner):
    """An older copy from the Mac left the folder as user 501's: the account above it may not write there, and to become 501 is not possible (M6)."""
    folder = tmp_path.resolve() / "lab/my models"
    folder.mkdir(parents=True)
    owners[str(folder)] = NOBODYS
    if above:
        owners[str(folder.parent)] = above
    with pytest.raises(whoseplace.Nameless) as caught:
        whoseplace.account_of(f"{folder}/x")
    assert str(caught.value) == f"{folder} belongs to user {NOBODYS}, whom this machine does not know, as an older copy from the Mac left it: sudo chown -R --from={NOBODYS} {owner}: '{folder}'"


def test_where_an_accounts_link_is_on_the_way_the_line_only_looks(tmp_path, owners):
    """clips is ana's link to a folder of root's, in which an older copy's clips lie: a line that gave those to ana would give her root's (gardener's N1 of its reading of 5384b2b)."""
    top = tmp_path.resolve()
    (top / "plain/clips").mkdir(parents=True)
    (top / "lab").mkdir()
    (top / "lab/clips").symlink_to(top / "plain/clips")
    owners.update({f"{top}/lab": ANA, f"{top}/lab/clips": ANA, f"{top}/plain/clips": NOBODYS})
    with pytest.raises(whoseplace.Nameless) as caught:
        whoseplace.account_of(f"{top}/lab/clips/x")
    assert str(caught.value) == (f"{top}/plain/clips belongs to user {NOBODYS}, whom this machine does not know, as an older copy from the Mac left it; a link on the way is not root's, so look first where that lies, and whose it is: "
                                 f"ls -ld \"$(readlink -f {top}/plain/clips)\"; then give it to whoever is to have it: sudo chown -R --from={NOBODYS} NAME: \"$(readlink -f {top}/plain/clips)\"")


def test_where_roots_own_link_is_on_the_way_the_owner_is_that_of_the_folder_which_holds_the_place(tmp_path, owners):
    """in: root's link into ana's folder. ana's lab: a folder of root's in it, which holds what the older copy left."""
    top = tmp_path.resolve()
    (top / "lab/roots/clips").mkdir(parents=True)
    (top / "in").symlink_to(top / "lab/roots")
    owners.update({f"{top}/lab": ANA, f"{top}/lab/roots/clips": NOBODYS})
    with pytest.raises(whoseplace.Nameless, match=f"sudo chown -R --from={NOBODYS} root: {top}/lab/roots/clips$"):
        whoseplace.account_of(f"{top}/in/clips/x")


# server-copy rm, where the login is root

def as_root(monkeypatch):
    """The program believes that it is root; which account it became is noted."""
    became = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(whoseplace, "become", lambda number: became.append(number) or "ana")
    return became


@pytest.mark.parametrize("whose", ["the folder of the projects", "a link in the place of the project's"])
def test_rm_as_root_becomes_the_account_that_could_lead_the_projects_folder_elsewhere(monkeypatch, capfd, lab, owners, whose):
    """Whoever owns /data/work puts a link to /var in the place of lab: rm of lab/cache removed /var/cache, with every check passed, and no race (M5). As that account it can remove only what the account could."""
    if whose == "the folder of the projects":
        owners[f"{lab}/work"] = ANA
    else:
        (lab / "work/lab").rename(lab / "work/real")
        (lab / "work/lab").symlink_to(lab / "work/real")
        owners[f"{lab}/work/lab"] = ANA
    became = as_root(monkeypatch)
    assert removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")[-1] == {"done_all": True}
    assert became == [ANA] and not (lab / "work/lab/runs/one").exists()


def test_rm_as_root_stays_root_where_only_root_could_though_the_folder_itself_is_an_accounts(monkeypatch, capfd, lab, owners):
    """It holds the open folder then, and removes there what others left too, such as an older copy from the Mac."""
    owners[f"{lab}/work/lab"], owners[f"{lab}/work/lab/runs"] = ANA, NOBODYS
    became = as_root(monkeypatch)
    assert removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")[-1] == {"done_all": True} and became == []


def test_rm_as_root_becomes_the_owner_of_the_projects_folder_where_that_lies_in_one_like_tmp(monkeypatch, capfd, lab, owners):
    """There an owner can move its own folder away, between the look and the opening (gardener's N2)."""
    (lab / "work").chmod(0o1777)
    owners[f"{lab}/work/lab"] = ANA
    became = as_root(monkeypatch)
    assert removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")[-1] == {"done_all": True} and became == [ANA]


def test_rm_as_root_refuses_where_a_group_could_lead_the_projects_folder_elsewhere(monkeypatch, capfd, lab, owners):
    (lab / "work").chmod(0o775)
    became = as_root(monkeypatch)
    assert removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one") == [
        {"error": "shared", "why": f"{lab}/work may be written in by a group or by everybody, who could lead the way to the project's folder elsewhere: give --run-as ACCOUNT"}]
    assert became == [] and (lab / "work/lab/runs/one/a.txt").exists()


def test_rm_says_as_whom_it_failed(monkeypatch, capfd, lab, owners):
    owners[f"{lab}/work"] = ANA
    as_root(monkeypatch)
    (lab / "work/lab/runs").chmod(0o555)
    try:
        answer = removed(monkeypatch, capfd, lab, lab / "work/lab/runs/one")[-1]
    finally:
        (lab / "work/lab/runs").chmod(0o755)
    assert (answer["error"], answer["strerror"], answer["as"]) == ("remove_failed", "Permission denied", "ana")


@pytest.mark.parametrize("odd", ["work", "work/lab"])
def test_the_first_folder_on_the_way_that_is_anothers_says_whose_the_place_is(tmp_path, owners, odd):
    top = tmp_path.resolve()
    (top / "work/lab").mkdir(parents=True)
    owners[f"{top}/work/lab"], owners[f"{top}/{odd}"] = 815, ANA
    assert whoseplace.account_of(f"{top}/work/lab/in/deep") == ANA


def test_a_link_on_the_way_counts_by_its_owner_and_by_where_it_leads(tmp_path, owners):
    top = tmp_path.resolve()
    (top / "disk/lab").mkdir(parents=True)
    (top / "in").symlink_to(top / "disk/lab")
    assert whoseplace.account_of(f"{top}/in/x") is None
    owners[f"{top}/disk"] = ANA
    assert whoseplace.account_of(f"{top}/in/x") == ANA
    owners.update({f"{top}/disk": os.getuid(), f"{top}/in": 815})
    assert whoseplace.account_of(f"{top}/in/x") == 815


@pytest.mark.parametrize("mode", [0o775, 0o757])
def test_a_folder_that_many_may_write_in_is_nobodys_place(tmp_path, owners, mode):
    folder = tmp_path.resolve() / "shared"
    folder.mkdir()
    folder.chmod(mode)
    with pytest.raises(whoseplace.Shared, match=f"^{folder} may be written in by a group or by everybody, so it is not known whose what is made there is to be$"):
        whoseplace.account_of(f"{folder}/x")


def test_one_like_tmp_is_no_hindrance(tmp_path, owners):
    folder = tmp_path.resolve() / "tmp"
    folder.mkdir()
    folder.chmod(0o1777)
    assert whoseplace.account_of(f"{folder}/x") is None


# server-copy put: the program that unpacks on the server

@pytest.fixture
def put(tmp_path, monkeypatch, owners):
    """Runs the program's own steps, as if as root, up to the tar: which account it became, and the tar's words with the folder that it stands in."""
    def run(folder, *name):
        became, ran = [], []
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(whoseplace, "become", became.append)
        monkeypatch.setattr(os, "execvp", lambda program, words: ran.append((words, os.getcwd())))
        monkeypatch.chdir(tmp_path)
        from servertools import copyput
        return copyput.unpack(str(folder), *name), became, ran
    return run


UNPACKS = ["tar", "--delay-directory-restore", "--no-same-owner", "-xf", "-"]


def test_put_as_root_in_a_place_of_roots_stays_root_and_keeps_no_owners_number(put, tmp_path):
    folder = tmp_path.resolve() / "in/deep"
    assert put(folder) == (None, [], [(UNPACKS, str(folder))])


def test_put_as_root_in_an_accounts_folder_becomes_that_account_before_it_makes_anything(put, tmp_path, owners):
    folder = tmp_path.resolve() / "lab"
    folder.mkdir()
    owners[str(folder)] = ANA
    made = []
    assert put(folder / "in")[1:] == ([ANA], [(UNPACKS, f"{folder}/in")]) and made == []


def test_put_as_root_refuses_a_folder_that_many_may_write_in(put, tmp_path, capfd):
    folder = tmp_path.resolve() / "shared"
    folder.mkdir()
    folder.chmod(0o777)
    assert put(folder / "in") == (4, [], [])
    assert capfd.readouterr().err == f"server-copy: {folder} may be written in by a group or by everybody, so it is not known whose what is made there is to be: give --run-as ACCOUNT, or another folder; nothing was unpacked\n"
    assert not (folder / "in").exists()


@pytest.mark.parametrize("where, owner", [("a folder of root's", "root"), ("an account's folder", "ana")])
def test_put_as_root_names_the_line_that_mends_what_an_older_copy_left(put, tmp_path, owners, capfd, where, owner):
    """--replace over a copy that kept the Mac's number: the name itself is user 501's (M6)."""
    folder = tmp_path.resolve() / "lab"
    (folder / "clips").mkdir(parents=True)
    owners[f"{folder}/clips"] = NOBODYS
    if owner == "ana":
        owners[str(folder)] = ANA
    assert put(folder, "clips") == (4, [], []), where
    assert capfd.readouterr().err == (f"server-copy: {folder}/clips belongs to user {NOBODYS}, whom this machine does not know, as an older copy from the Mac left it: "
                                      f"sudo chown -R --from={NOBODYS} {owner}: {folder}/clips there, then copy again; nothing was unpacked\n")


def test_put_as_root_becomes_the_account_whose_the_folder_of_that_name_is(put, tmp_path, owners):
    """The folder copied into is root's, but what is written over lies in an account's, which could put a link there."""
    folder = tmp_path.resolve() / "in"
    (folder / "clips").mkdir(parents=True)
    owners[f"{folder}/clips"] = ANA
    assert put(folder, "clips") == (None, [ANA], [(UNPACKS, str(folder))])


@pytest.mark.parametrize("what", ["a file", "a link", "nothing"])
def test_what_is_no_folder_is_put_anew_and_nobody_is_asked_about_it(put, tmp_path, owners, what):
    """tar takes a file or a link of that name away first, and writes through neither."""
    folder = tmp_path.resolve() / "in"
    folder.mkdir()
    if what == "a file":
        (folder / "clips").write_text("old\n", encoding="utf-8")
    elif what == "a link":
        (folder / "clips").symlink_to(tmp_path)
    owners[f"{folder}/clips"] = ANA
    assert put(folder, "clips") == (None, [], [(UNPACKS, str(folder))])


def test_put_as_root_looks_again_once_all_is_made(put, tmp_path, monkeypatch, owners, capfd):
    """In a folder like /tmp anybody can make the name first."""
    folder = tmp_path.resolve() / "in"
    real = os.makedirs

    def and_taken(path, *args, **more):
        real(path, *args, **more)
        owners[str(folder)] = ANA
    monkeypatch.setattr(os, "makedirs", and_taken)
    assert put(folder) == (4, [], []) and f"{folder} is another account's now" in capfd.readouterr().err


def test_the_program_is_whole_as_it_is_sent(tmp_path):
    """It is sent as text, and uses nothing of ours on the server."""
    folder = tmp_path / "it's $HOME é"
    from servertools import copyput
    tar = subprocess.run(["tar", "-C", str(STUBS), "-cf", "-", "servertar"], capture_output=True, check=True).stdout
    env = {**os.environ, "PATH": f"{STUBS / 'servertar'}:/usr/bin:/bin"}
    done = subprocess.run(copyput.command(str(folder)), input=tar, capture_output=True, check=False, cwd=tmp_path, env=env)
    assert (done.returncode, done.stderr) == (0, b"") and (folder / "servertar/tar").exists()


# folder-links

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
    monkeypatch.setattr(serverburnin, "mount_of", lambda _path: "its disk")          # the Mac has no list of the mounts
    assert serverburnin.scratch_load("fio", str(folder), 60)
    folder.chmod(0o777)
    assert serverburnin.scratch_load("fio", str(folder), 60)


# packages fetch

def test_packages_fetch_as_root_in_an_accounts_folder_is_refused(tmp_path, monkeypatch, capfd):
    """apt reads its settings from the work folder beside OUT, and they can name commands."""
    top = tmp_path.resolve() / "home"
    top.mkdir()
    top.chmod(0o777)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert serverpackages.fetch(f"{top}/debs", "resolute", "amd64", ["tlog"], [], True, 1) == 186
    assert f"packages: {top} can be changed by another account than root (" in (err := capfd.readouterr().err)
    assert err.endswith(f"who could have apt, whose settings lie beside {top}/debs, run something as root: fetch needs no root: run it as yourself\n") and list(top.iterdir()) == []


def test_nor_into_a_folder_that_is_there_and_an_accounts_though_the_one_above_is_roots(tmp_path, monkeypatch, capfd):
    """An empty OUT may be another's: a link MANIFEST that it puts there while the packages come would have root write over what that leads to (gardener's I1 of its reading of 8859d83)."""
    out = tmp_path.resolve() / "debs"
    out.mkdir()
    out.chmod(0o777)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert serverpackages.fetch(str(out), "resolute", "amd64", ["tlog"], [], True, 1) == 186
    assert f"packages: {out} can be changed by another account than root (" in capfd.readouterr().err and list(out.iterdir()) == []


# folder-links, the words (gardener's I3 of its reading of 8859d83)

@pytest.fixture
def linked(tmp_path, monkeypatch, owners):
    root = tmp_path.resolve() / "root"
    (root / "proc").mkdir(parents=True)
    (root / "data/work").mkdir(parents=True)
    (root / "proc/mounts").write_text("/dev/nvme1n1p1 /data/work ext4 rw 0 0\n", encoding="utf-8")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverfolderlinks, "ROOT", root)
    monkeypatch.setattr(serverfolderlinks, "OF_PEOPLE", 0, raising=False)          # on a Mac the group of every folder here has a low number
    return root


def test_folder_links_says_in_words_that_a_file_is_on_the_way(linked, capfd):
    (linked / "data/work/file").write_text("x\n", encoding="utf-8")
    assert serverfolderlinks.folder_links(["/data/hf=/data/work/file/hf"], False, False) == 248
    assert "/data/work/file/hf cannot be made: Not a directory; what was made before is kept" in capfd.readouterr().err


def test_folder_links_gives_the_line_that_takes_the_right_to_write_away(linked, capfd):
    (linked / "data/work/my things").mkdir()
    (linked / "data/work/my things").chmod(0o775)
    assert serverfolderlinks.folder_links(["/data/hf=/data/work/my things/hf"], False, False) == 247
    assert capfd.readouterr().err.endswith("so it is not known whose what is made there is to be: sudo chmod go-w '/data/work/my things'; nothing was changed\n")


def test_folder_links_looks_at_each_pair_though_one_before_it_has_a_file_on_its_way(linked, capfd):
    """The pairs after it were refused only once others were made (gardener's small one of its reading of 27cd707)."""
    (linked / "data/work/file").write_text("x\n", encoding="utf-8")
    (linked / "data/work/open").mkdir()
    (linked / "data/work/open").chmod(0o775)
    assert serverfolderlinks.folder_links(["/data/hf=/data/work/file/hf", "/data/q=/data/work/open/q"], False, False) == 247
    assert "sudo chmod go-w /data/work/open; nothing was changed" in capfd.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_folder_links_takes_no_right_from_a_group_of_the_systems_own(linked, capfd, monkeypatch):
    """Ubuntu's /var/log may be written in by the group syslog: with that right taken away its log program can make no new file there (gardener's reading of 7be9521, 27 December 2026, D M3; PLAN.md, Settled 334)."""
    monkeypatch.setattr(serverfolderlinks, "OF_PEOPLE", os.lstat(linked).st_gid + 1, raising=False)
    (linked / "var/log").mkdir(parents=True)
    (linked / "var/log").chmod(0o775)
    assert serverfolderlinks.folder_links(["/var/log/lab=/data/work/lab-log"], False, False) == 247
    err = capfd.readouterr().err
    assert "/var/log may be written in by a group or by everybody" in err and "chmod" not in err
    assert err.endswith(": that group is the system's own, so leave its right as it is, and link another place, or have the program write under /data/work itself; nothing was changed\n")
    (linked / "var/log").chmod(0o777)
    assert serverfolderlinks.folder_links(["/var/log/lab=/data/work/lab-log"], False, False) == 247
    assert "sudo chmod go-w /var/log; nothing was changed" in capfd.readouterr().err
