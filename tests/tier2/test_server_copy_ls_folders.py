"""Tier 2: server-copy ls lists folders too, so a project can pick its old ones by age (Miao task 36; Settled 68;
PLAN.md, "Request 04"): a folder's SIZE is the bytes of every file below it, its TIME the latest change of it or of
anything below it, and its name ends `/`. The stand-in ssh runs the server's side here, with the real python3."""
import json
import os
from datetime import datetime, timezone

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao (task 36: ls of folders)", allow_module_level=True)

from servertools import servercopy

WHEN = datetime(2026, 12, 9, 10, 31, 20, tzinfo=timezone.utc).timestamp()


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def at(path, seconds_after):
    os.utime(path, (WHEN + seconds_after, WHEN + seconds_after), follow_symlinks=False)


def made(path, content, seconds_after=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    at(path, seconds_after)
    return path


def jobs(site):
    """A jobs folder: J1 written to last deep inside, J2 old, J3 empty, each folder's own time set after its files."""
    top = site.server / "jobs it's"
    made(top / "J1" / "job.json", b"{}\n")
    made(top / "J1" / "out" / "deep" / "a.png", b"p" * 100, 7200)
    at(top / "J1" / "out" / "deep", 0)
    at(top / "J1" / "out", 0)
    at(top / "J1", 0)
    made(top / "J2" / "in.txt", b"in\n", -86400)
    at(top / "J2", -86400)
    (top / "J3").mkdir()
    at(top / "J3", 600)
    return top


def test_a_folder_is_listed_with_the_bytes_below_it_and_the_latest_change_below_it(site, capfd):
    top = jobs(site)
    assert server_copy("ls", top) == 0
    assert capfd.readouterr().out == ("103 2026-12-09T12:31:20Z J1/\n"
                                      "3 2026-12-08T10:31:20Z J2/\n"
                                      "0 2026-12-09T10:41:20Z J3/\n")
    assert len(site.ssh_calls()) == 1


def test_json_gives_each_folder_its_kind_and_the_count_of_files_below_it(site, capfd):
    top = jobs(site)
    assert server_copy("--json", "ls", top) == 0
    assert json.loads(capfd.readouterr().out) == [
        {"name": "J1", "kind": "folder", "size": 103, "files": 2, "modified": "2026-12-09T12:31:20Z"},
        {"name": "J2", "kind": "folder", "size": 3, "files": 1, "modified": "2026-12-08T10:31:20Z"},
        {"name": "J3", "kind": "folder", "size": 0, "files": 0, "modified": "2026-12-09T10:41:20Z"},
    ]


def test_a_folders_own_change_counts_when_it_is_the_latest(site, capfd):
    top = jobs(site)
    at(top / "J2", 3600)   # say a file was taken out of it an hour after WHEN
    assert server_copy("--json", "ls", top) == 0
    j2 = next(entry for entry in json.loads(capfd.readouterr().out) if entry["name"] == "J2")
    assert j2["modified"] == "2026-12-09T11:31:20Z"


def test_nothing_below_a_link_is_counted(site, capfd):
    top = jobs(site)
    big = made(site.server / "elsewhere" / "big.bin", b"x" * 5000, 99999).parent
    at(big, 60)
    (top / "J2" / "to-elsewhere").symlink_to(big)
    at(top / "J2" / "to-elsewhere", -86400)   # the link's own time, not its target's
    at(top / "J2", -86400)
    (top / "linked").symlink_to(big)
    assert server_copy("--json", "ls", top) == 0
    entries = {entry["name"]: entry for entry in json.loads(capfd.readouterr().out)}
    assert entries["J2"] == {"name": "J2", "kind": "folder", "size": 3, "files": 1, "modified": "2026-12-08T10:31:20Z"}
    assert entries["linked"] == {"name": "linked", "kind": "folder", "size": 0, "files": 0,
                                 "modified": "2026-12-09T10:32:20Z"}


def test_files_and_folders_are_sorted_together_by_name(site, capfd):
    top = jobs(site)
    made(top / "B notes.txt", b"n\n")
    made(top / "Z.txt", b"z\n")
    assert server_copy("ls", top) == 0
    names = [line.split(" ", 2)[2] for line in capfd.readouterr().out.splitlines()]
    assert names == ["B notes.txt", "J1/", "J2/", "J3/", "Z.txt"]


def test_a_links_own_time_below_a_folder_counts_and_never_its_targets(site, capfd):
    top = jobs(site)
    target = made(site.server / "elsewhere" / "new.bin", b"x", 99999)
    (top / "J2" / "pointer").symlink_to(target)
    at(top / "J2" / "pointer", 1800)   # the link was made half an hour after WHEN; its target is far newer
    at(top / "J2", -86400)
    assert server_copy("--json", "ls", top) == 0
    j2 = next(entry for entry in json.loads(capfd.readouterr().out) if entry["name"] == "J2")
    assert (j2["modified"], j2["size"], j2["files"]) == ("2026-12-09T11:01:20Z", 3, 1)
