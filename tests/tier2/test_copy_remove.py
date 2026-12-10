"""Tier 2: removing a project's own files and folders on a server (Miao task 34a; Settled 68; PLAN.md, "Request 04").

`copyremove.remove(settings, server, who, paths, dry_run)` checks every path, then removes them in one ssh call, or
raises copybase.Refused. The stand-in ssh runs the server's side here, with the real python3, on a folder of the
test's own standing in for the server's disk (its name has an apostrophe in it)."""
import os
import shlex
import sys

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao (task 34a: removing a project's own files)", allow_module_level=True)

from servertools import copyremove, servers
from servertools.copybase import Refused


@pytest.fixture
def disk(site):
    """film's two folders on the server, jobs and clips, with things in them; and a folder that is nobody's."""
    jobs, clips, other = site.server / "jobs", site.server / "clips it's", site.server / "other"
    (jobs / "J1" / "out").mkdir(parents=True)
    (jobs / "J1" / "job.json").write_text("{}\n", encoding="utf-8")
    (jobs / "J1" / "out" / "a.png").write_text("pixels\n", encoding="utf-8")
    (jobs / "J2").mkdir()
    (jobs / "J2" / "in.txt").write_text("in\n", encoding="utf-8")
    clips.mkdir()
    (clips / "c1.mp4").write_text("clip\n", encoding="utf-8")
    other.mkdir()
    (other / "keep.txt").write_text("keep\n", encoding="utf-8")
    with site.settings.open("a", encoding="utf-8") as settings:
        settings.write(f"\n[owners gex]\nfilm = {shlex.quote(str(jobs))} {shlex.quote(str(clips))}/\n")
    return jobs, clips, other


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
    jobs, clips, other = disk
    path = {"the folder itself": str(jobs), "outside": str(other / "keep.txt"),
            "beside, by its name": str(jobs) + "-old/J1", "relative": "jobs/J1",
            "a .. part": f"{jobs}/J1/../../other/keep.txt", "a . part": f"{jobs}/./J1"}[where]
    assert rm(site, "film", jobs / "J2", path) == 158
    assert capfd.readouterr().err == (
        f"server-copy: {path} is not inside film's folders on gex ({jobs}, {clips}); nothing was removed\n")
    assert site.ssh_calls() == []
    assert (jobs / "J2").exists() and (other / "keep.txt").exists()


def test_a_project_the_settings_give_no_folders_is_refused_before_connecting(site, disk, capfd):
    jobs, _clips, _other = disk
    assert rm(site, "music", jobs / "J1") == 158
    assert capfd.readouterr().err == (
        "server-copy: the settings name no folders on gex for music: add a line music = FOLDER ... under "
        "[owners gex]; nothing was removed\n")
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
        f"server-copy: {path} on gex leads outside film's folder {jobs} by a link; nothing was removed\n")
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
