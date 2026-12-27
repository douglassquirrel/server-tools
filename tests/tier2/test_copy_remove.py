"""Tier 2: removing a project's own files and folders on a server (Miao task 34a; Settled 68; PLAN.md, "Request 04").

`copyremove.remove(settings, server, who, paths, dry_run)` checks every path, then removes them in one ssh call, or
raises copybase.Refused. The stand-in ssh runs the server's side here, with the real python3, on a folder of the
test's own standing in for the server's disk (its name has an apostrophe in it)."""
import json
import os
import shlex
import socket
import subprocess
import sys

import pytest
from conftest import no_line

from servertools import copyremove, servercopy, servers
from servertools.copybase import Refused


def rm(site, who, *paths, dry_run=False):
    settings = servers.read_settings(site.settings, "server-copy")
    server = dict(servers.check_server(settings, "gex", "server-copy"), name="gex")
    try:
        copyremove.remove(settings, server, who, [str(path) for path in paths], dry_run)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    return 0


# ---- removing ----

def test_removes_a_folder_inside_the_projects_folder_and_says_what_went(site, disk, capfd):
    jobs, _clips, _other = disk
    assert rm(site, "film", jobs / "J1") == 0
    assert not (jobs / "J1").exists()
    assert (jobs / "J2" / "in.txt").exists()
    assert capfd.readouterr().out == f"server-copy: removed {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
    assert len(site.ssh_calls()) == 1


def test_removes_a_file_and_several_paths_in_the_order_given(site, disk, capfd):
    jobs, clips, _other = disk
    assert rm(site, "film", clips / "c1.mp4", jobs / "J2") == 0
    assert not (clips / "c1.mp4").exists() and not (jobs / "J2").exists()
    assert clips.is_dir() and jobs.is_dir()
    assert capfd.readouterr().out == (
        f"server-copy: removed {clips / 'c1.mp4'} on gex (a file: 5 bytes)\n"
        f"server-copy: removed {jobs / 'J2'} on gex (a folder: 1 file, 3 bytes)\n")
    assert len(site.ssh_calls()) == 1


def test_a_dry_run_says_what_would_go_and_removes_nothing(site, disk, capfd):
    jobs, clips, _other = disk
    assert rm(site, "film", jobs / "J1", clips / "c1.mp4", dry_run=True) == 0
    assert (jobs / "J1" / "out" / "a.png").exists() and (clips / "c1.mp4").exists()
    assert capfd.readouterr().out == (
        f"server-copy: would remove {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
        f"server-copy: would remove {clips / 'c1.mp4'} on gex (a file: 5 bytes)\n"
        "server-copy: nothing was removed (a dry run)\n")


def test_awkward_names_reach_the_server_as_data(site, disk, capfd):
    jobs, _clips, _other = disk
    awkward = jobs / "it's \"$HOME\" 100% `id` \\ <script> Zoë\nline"
    awkward.write_text("odd\n", encoding="utf-8")
    assert rm(site, "film", awkward) == 0
    assert not awkward.exists()
    assert (jobs / "J1").exists()


def test_a_link_that_leads_inside_its_folder_is_removed_as_a_link(site, disk, capfd):
    jobs, _clips, _other = disk
    link = jobs / "latest"
    link.symlink_to(jobs / "J2" / "in.txt")
    assert rm(site, "film", link) == 0
    assert not os.path.lexists(link)
    assert (jobs / "J2" / "in.txt").read_text(encoding="utf-8") == "in\n"
    assert capfd.readouterr().out == f"server-copy: removed {link} on gex (a link)\n"


def test_a_folder_holding_a_link_out_loses_the_link_and_never_what_it_leads_to(site, disk):
    jobs, _clips, other = disk
    (jobs / "J1" / "elsewhere").symlink_to(other)
    assert rm(site, "film", jobs / "J1") == 0
    assert not (jobs / "J1").exists()
    assert (other / "keep.txt").read_text(encoding="utf-8") == "keep\n"


# ---- refused before anything connects (158) ----

@pytest.mark.parametrize("where", [
    "the folder itself", "outside", "beside, by its name", "relative", "a .. part", "a . part"])
def test_a_path_not_inside_the_projects_folders_is_refused_before_connecting(site, disk, capfd, where):
    jobs, _clips, other = disk
    path = {"the folder itself": str(jobs.parent), "outside": str(other / "keep.txt"),
            "beside, by its name": str(jobs.parent) + "-old/J1", "relative": "film/jobs/J1",
            "a .. part": f"{jobs}/J1/../../other/keep.txt", "a . part": f"{jobs}/./J1"}[where]
    assert rm(site, "film", jobs / "J2", path) == 158
    assert capfd.readouterr().err == (
        f"server-copy: {path} is not inside film's folder on gex ({jobs.parent}); nothing was removed\n")
    assert site.ssh_calls() == []
    assert (jobs / "J2").exists() and (other / "keep.txt").exists()


def test_another_projects_name_has_its_own_folder_and_not_films(site, disk, capfd):
    jobs, _clips, _other = disk
    assert rm(site, "music", jobs / "J1") == 158
    music = jobs.parent.parent / "music"
    assert capfd.readouterr().err == (
        f"server-copy: {jobs / 'J1'} is not inside music's folder on gex ({music}); nothing was removed\n")
    assert site.ssh_calls() == []


# ---- refused on the server, all or nothing ----

def test_a_path_that_is_not_there_is_155_and_nothing_is_removed(site, disk, capfd):
    jobs, _clips, _other = disk
    assert rm(site, "film", jobs / "J1", jobs / "J9") == 155
    assert capfd.readouterr().err == f"server-copy: {jobs / 'J9'} is not on gex; nothing was removed\n"
    assert (jobs / "J1" / "job.json").exists()


@pytest.mark.parametrize("how", ["the path is a link", "a folder above it is a link"])
def test_a_link_leading_outside_is_158_and_nothing_is_removed(site, disk, capfd, how):
    jobs, _clips, other = disk
    if how == "the path is a link":
        (jobs / "out-link").symlink_to(other / "keep.txt")
        path = jobs / "out-link"
    else:
        (jobs / "out-dir").symlink_to(other)
        path = jobs / "out-dir" / "keep.txt"
    assert rm(site, "film", jobs / "J1", path) == 158
    assert capfd.readouterr().err == (
        f"server-copy: {path} on gex leads outside film's folder {jobs.parent} by a link; nothing was removed\n")
    assert (other / "keep.txt").read_text(encoding="utf-8") == "keep\n"
    assert (jobs / "J1" / "job.json").exists()


def test_a_removal_that_fails_part_way_is_159_naming_what_went_and_what_did_not(site, disk, capfd):
    jobs, _clips, _other = disk
    locked = jobs / "J2"
    os.chmod(locked, 0o555)
    try:
        assert rm(site, "film", jobs / "J1", locked / "in.txt") == 159
    finally:
        os.chmod(locked, 0o755)
    captured = capfd.readouterr()
    assert captured.out == f"server-copy: removed {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
    assert captured.err == (
        f"server-copy: removing {locked / 'in.txt'} on gex failed (Permission denied); removed before it: "
        f"{jobs / 'J1'}; not removed: {locked / 'in.txt'}\n")
    assert (locked / "in.txt").exists()


# ---- the connection ----

def test_a_server_it_cannot_reach_is_153(site, disk, capfd):
    jobs, _clips, _other = disk
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert rm(site, "film", jobs / "J1") == 153
    assert "server-copy: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err
    assert (jobs / "J1").exists()


def test_python_failing_on_the_server_is_156(site, disk, capfd, monkeypatch):
    jobs, _clips, _other = disk
    monkeypatch.setattr(copyremove, "REMOVE", "raise SystemExit(3)", raising=False)
    assert rm(site, "film", jobs / "J1") == 156
    assert "python3 there: exit 3" in capfd.readouterr().err
    assert (jobs / "J1").exists()


# ---- a project's own folder by convention: PROJECTS/PROJECT (Miao task 38; Settled 73) ----

def without(site, start):
    """The settings with every line beginning `start` taken out, and the [owners gex] section too."""
    text = site.settings.read_text(encoding="utf-8").split("\n[owners gex]")[0]
    site.settings.write_text("".join(line for line in text.splitlines(keepends=True) if not line.startswith(start))
                             + "\n", encoding="utf-8")


def test_the_projects_folder_alone_decides_with_no_owners_section(site, disk, capfd):
    jobs, clips, _other = disk
    without(site, "nothing to take out")
    assert rm(site, "film", jobs / "J1", clips / "c1.mp4") == 0
    assert not (jobs / "J1").exists() and not (clips / "c1.mp4").exists()


def test_a_server_with_no_projects_line_is_refused_before_connecting(site, disk, capfd):
    jobs, _clips, _other = disk
    without(site, "projects =")
    assert servercopy.main(["--who", "film", "rm", str(jobs / "J1")]) == 150   # through main, which says the refusal
    assert capfd.readouterr().err == no_line("server-copy", site.settings, "projects")
    assert site.ssh_calls() == []
    assert (jobs / "J1").exists()


@pytest.mark.parametrize("who", ["../film", "film/jobs", "-film", ".film", "", "film\nx"])
def test_a_who_that_is_not_a_projects_name_is_refused_before_connecting(site, disk, capfd, who):
    jobs, _clips, _other = disk
    assert rm(site, who, jobs / "J1") == 158
    assert capfd.readouterr().err == (
        f"server-copy: '{who}' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter "
        "or digit; nothing was removed\n")
    assert site.ssh_calls() == []
    assert (jobs / "J1").exists()


# ---- gardener's reading of 8859d83 (26 December 2026): what rm sends, and what is neither a file nor a folder ----

def test_no_program_that_is_sent_looks_for_a_module_in_the_folder_it_stands_in(site, disk):
    """rm stands in an account's folder, as root where the login is root: a traceback.py that lies there would be run (M2). -I leaves that folder out."""
    jobs, _clips, _other = disk
    assert rm(site, "film", jobs / "J1") == 0
    assert servercopy.main(["ls", str(jobs)]) == 0
    asked = [shlex.split(call[-1]) for call in site.ssh_calls()]          # before that of ls stands the question for a private drive (drivemarks.py)
    assert len(asked) == 2 and all(words[words.index("python3"):][:3] == ["python3", "-I", "-c"] for words in asked)


@pytest.mark.parametrize("what", ["a pipe", "a socket"])
def test_a_pipe_or_a_socket_is_removed_and_named_as_what_it_is(site, disk, capfd, monkeypatch, what):
    """It said "removed ... (a file: 0 bytes)" of both, and left them there (M7)."""
    jobs, _clips, _other = disk
    monkeypatch.chdir(jobs)          # a socket's whole path may be too long
    if what == "a pipe":
        os.mkfifo("odd")
    else:
        with socket.socket(socket.AF_UNIX) as made:
            made.bind("odd")
    assert rm(site, "film", jobs / "odd") == 0
    assert not os.path.lexists(jobs / "odd")
    assert capfd.readouterr().out == f"server-copy: removed {jobs / 'odd'} on gex ({what})\n"


def answered(site, monkeypatch, path, answer):
    monkeypatch.setattr(copyremove, "_run_ssh", lambda *_args: subprocess.CompletedProcess([], 0, json.dumps(answer) + "\n"))
    return rm(site, "film", path)


def test_a_folder_of_the_projects_that_many_may_write_in_is_158(site, disk, capfd, monkeypatch):
    jobs, _clips, _other = disk
    assert answered(site, monkeypatch, jobs / "J1", {"error": "shared", "why": "/w may be written in by a group"}) == 158
    assert capfd.readouterr().err == "server-copy: /w may be written in by a group; nothing was removed\n"


def test_what_another_account_may_not_remove_is_said_with_a_line_that_only_looks(site, disk, capfd, monkeypatch):
    """Not with one that gives the path to the account: that would give it what a link of its own leads to."""
    jobs, _clips, _other = disk
    answer = {"error": "remove_failed", "path": "/w/film/J 1", "strerror": "Permission denied", "removed_before": [], "remaining": ["/w/film/J 1"], "as": "ana"}
    assert answered(site, monkeypatch, jobs / "J1", answer) == 159
    assert capfd.readouterr().err == ("server-copy: removing /w/film/J 1 on gex failed (Permission denied; it works as ana there, who could change the way to film's folder, and removes only what ana may: "
                                      "look there whose it is, and where it lies: ls -ld \"$(readlink -f '/w/film/J 1')\"); removed before it: nothing; not removed: /w/film/J 1\n")
