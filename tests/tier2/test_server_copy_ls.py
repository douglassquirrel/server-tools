"""Tier 2: server-copy ls lists the files directly in a server folder (PLAN.md, "server-copy, temporary", ls).

The stand-in ssh runs the command for the server here, so the real python3 answers, and the server's disk is a folder
of the test's own. Each file's time is set, so the listing is known in advance.
"""
import json
import os
from datetime import datetime, timezone

import pytest

from servertools import servercopy

WHEN = datetime(2026, 12, 9, 10, 31, 20, tzinfo=timezone.utc).timestamp()
WAITING_36 = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1",
                                reason="waiting for Miao (task 36: ls of folders)")


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def made(path, content, seconds_after=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    os.utime(path, (WHEN + seconds_after, WHEN + seconds_after))
    return path


def renders(site):
    """A server folder with two files, a folder holding a third, and a link to the first."""
    folder = site.server / "renders it's"
    made(folder / "b clip.mov", b"b" * 2000, 3600)
    made(folder / "a.txt", b"alpha\n")
    made(folder / "frames" / "f1.png", b"png")
    os.utime(folder / "frames", (WHEN - 60, WHEN - 60))
    (folder / "latest").symlink_to("a.txt")
    return folder


@WAITING_36
def test_lists_each_file_directly_in_the_folder_with_size_utc_time_and_name_sorted_by_name(site, capfd):
    folder = renders(site)
    assert server_copy("ls", folder) == 0
    captured = capfd.readouterr()
    assert captured.out == ("6 2026-12-09T10:31:20Z a.txt\n"
                            "2000 2026-12-09T11:31:20Z b clip.mov\n"
                            "3 2026-12-09T10:31:20Z frames/\n"
                            "6 2026-12-09T10:31:20Z latest\n")
    assert captured.err == ""
    assert len(site.ssh_calls()) == 1


@WAITING_36
def test_json_gives_the_same_files_as_a_list_of_objects(site, capfd):
    folder = renders(site)
    assert server_copy("--json", "ls", folder) == 0
    assert json.loads(capfd.readouterr().out) == [
        {"name": "a.txt", "kind": "file", "size": 6, "modified": "2026-12-09T10:31:20Z"},
        {"name": "b clip.mov", "kind": "file", "size": 2000, "modified": "2026-12-09T11:31:20Z"},
        {"name": "frames", "kind": "folder", "size": 3, "files": 1, "modified": "2026-12-09T10:31:20Z"},
        {"name": "latest", "kind": "file", "size": 6, "modified": "2026-12-09T10:31:20Z"},
    ]


def test_an_empty_folder_lists_nothing(site, capfd):
    empty = site.server / "empty"
    empty.mkdir()
    assert server_copy("ls", empty) == 0
    assert capfd.readouterr().out == ""
    assert server_copy("--json", "ls", empty) == 0
    assert capfd.readouterr().out == "[]\n"


@WAITING_36
def test_names_and_the_folder_are_handed_over_as_data(site, capfd):
    folder = site.server / "it's a $HOME `id` \\ Zoë"
    made(folder / "it's \"Zoë\" $PATH.mov", b"z" * 3)
    assert server_copy("--json", "ls", folder) == 0
    assert json.loads(capfd.readouterr().out) == [
        {"name": "it's \"Zoë\" $PATH.mov", "kind": "file", "size": 3, "modified": "2026-12-09T10:31:20Z"}]
    assert not (site.server / "id").exists()


def test_refuses_a_folder_that_is_missing_or_is_a_file(site, capfd):
    assert server_copy("ls", site.server / "nowhere") == 155
    assert f"server-copy: {site.server / 'nowhere'} is not a folder on gex" in capfd.readouterr().err
    a_file = made(site.server / "a file.txt", b"x")
    assert server_copy("ls", a_file) == 155
    assert f"server-copy: {a_file} is not a folder on gex" in capfd.readouterr().err


def test_refuses_what_ls_does_not_take_and_connects_to_nothing(site, capfd, tmp_path):
    for args, said in ((["ls"], "ls needs one server folder"),
                       (["ls", "/a", "/b"], "ls needs one server folder"),
                       (["--replace", "ls", "/a"], "--replace is for put and get"),
                       (["--dry-run", "ls", "/a"], "--dry-run is for put, get and rm"),
                       (["--json", "put", tmp_path, "/a"], "--json is for ls")):
        assert server_copy(*args) == 2, args
        assert f"server-copy: {said}" in capfd.readouterr().err, args
    assert site.ssh_calls() == []


def test_help_names_ls_and_json(capfd):
    assert server_copy("--help") == 0
    out = capfd.readouterr().out
    assert "ls SERVER_FOLDER" in out
    assert "--json" in out
