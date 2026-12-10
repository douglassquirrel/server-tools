"""Tier 2: `server-copy --who PROJECT rm SERVER_PATH...`, the verb that removes a project's own files and folders on a
server through copyremove.py (Miao task 34b; Settled 68; PLAN.md, "Request 04"). The stand-in ssh runs the server's
side here; `disk` (conftest) is film's two folders on the invented server, and a folder that is nobody's."""
import os
import subprocess

import pytest
from conftest import STUBS

from servertools import servercopy

SERVER_COPY = str(STUBS.parent.parent / "server-copy")
WAITING_35 = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1",
                                reason="waiting for Miao (task 35: get --remove)")


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def test_rm_removes_the_projects_files_and_says_so(site, disk, capfd):
    jobs, clips, _other = disk
    assert server_copy("--who", "film", "rm", jobs / "J1", clips / "c1.mp4") == 0
    assert not (jobs / "J1").exists() and not (clips / "c1.mp4").exists()
    assert capfd.readouterr().out == (
        f"server-copy: removed {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
        f"server-copy: removed {clips / 'c1.mp4'} on gex (a file: 5 bytes)\n")


def test_rm_with_dry_run_removes_nothing(site, disk, capfd):
    jobs, _clips, _other = disk
    assert server_copy("--dry-run", "--who", "film", "rm", jobs / "J1") == 0
    assert (jobs / "J1" / "job.json").exists()
    assert capfd.readouterr().out.endswith("server-copy: nothing was removed (a dry run)\n")


def test_rm_passes_on_the_refusals_of_removing(site, disk, capfd):
    jobs, _clips, other = disk
    assert server_copy("--who", "film", "rm", other / "keep.txt") == 158
    assert "is not inside film's folders on gex" in capfd.readouterr().err
    assert site.ssh_calls() == []
    assert server_copy("--who", "film", "rm", jobs / "J9") == 155
    assert capfd.readouterr().err == f"server-copy: {jobs / 'J9'} is not on gex; nothing was removed\n"


@pytest.mark.parametrize("args, said", [
    (["rm", "/x/jobs/J1"], "rm needs --who PROJECT, the project whose files these are"),
    (["--who", "film", "rm"], "rm needs at least one server path to remove"),
    (["--replace", "--who", "film", "rm", "/x/jobs/J1"], "--replace is for put and get"),
    (["--json", "--who", "film", "rm", "/x/jobs/J1"], "--json is for ls"),
    pytest.param(["--who", "film", "ls", "/x"], "--who is for rm and get --remove", marks=WAITING_35),
    pytest.param(["--who", "film", "get", "/x/a", "/home"], "--who is for rm and get --remove", marks=WAITING_35),
    pytest.param(["--who", "film", "put", "/home/a", "/x"], "--who is for rm and get --remove", marks=WAITING_35),
])
def test_rm_refuses_what_it_does_not_take_before_connecting(site, disk, capfd, args, said):
    assert server_copy(*args) == 2
    assert capfd.readouterr().err == f"server-copy: {said}\n"
    assert site.ssh_calls() == []


def test_help_names_rm_who_and_the_new_exit_codes(capfd):
    assert server_copy("--help") == 0
    out = capfd.readouterr().out
    assert "server-copy [--settings FILE] [--server NAME] [--dry-run] --who PROJECT rm SERVER_PATH..." in out
    assert "--who PROJECT" in out
    assert "158  rm: not this project's to remove" in out
    assert "159  rm: a removal failed part way" in out
    assert "155  a path to copy or remove is missing" in out


def test_the_server_copy_file_removes_as_a_program(site, disk):
    jobs, _clips, _other = disk
    done = subprocess.run([SERVER_COPY, "--who", "film", "rm", str(jobs / "J2")],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert done.stdout == f"server-copy: removed {jobs / 'J2'} on gex (a folder: 1 file, 3 bytes)\n"
    assert not (jobs / "J2").exists()
