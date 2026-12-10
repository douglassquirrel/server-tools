"""Tier 2: `server-copy --remove --who PROJECT get SERVER_PATH... LOCAL_FOLDER` copies home, then removes what it
copied on the server, only once the copy is checked at both ends (Miao task 35; Settled 68; PLAN.md, "Request 04").
The stand-in ssh runs the server's side here; `disk` (conftest) is film's two folders on the invented server."""
import os

import pytest

from servertools import servercopy


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def test_copies_home_then_removes_on_the_server(site, disk, capfd, tmp_path):
    jobs, clips, _other = disk
    home = tmp_path / "home"
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", clips / "c1.mp4", home) == 0
    assert (home / "J1" / "out" / "a.png").read_text(encoding="utf-8") == "pixels\n"
    assert (home / "c1.mp4").read_text(encoding="utf-8") == "clip\n"
    assert not (jobs / "J1").exists() and not (clips / "c1.mp4").exists()
    assert capfd.readouterr().out == (
        f"server-copy: copied 3 files, 15 bytes from gex to {home}\n"
        f"server-copy: removed {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
        f"server-copy: removed {clips / 'c1.mp4'} on gex (a file: 5 bytes)\n")


def test_a_dry_run_copies_and_removes_nothing(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    home = tmp_path / "home"
    assert server_copy("--dry-run", "--remove", "--who", "film", "get", jobs / "J1", home) == 0
    assert not home.exists()
    assert (jobs / "J1" / "job.json").exists()
    assert capfd.readouterr().out == (
        f"server-copy: would copy {jobs / 'J1'} from gex to {home} (2 files, 10 bytes)\n"
        f"server-copy: would remove {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"
        "server-copy: nothing was removed (a dry run)\n")


def test_a_path_outside_the_projects_folders_is_refused_before_anything_is_copied(site, disk, capfd, tmp_path):
    jobs, _clips, other = disk
    home = tmp_path / "home"
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", other / "keep.txt", home) == 158
    assert "is not inside film's folder on gex" in capfd.readouterr().err
    assert not home.exists()
    assert site.ssh_calls() == []


def test_a_copy_that_arrives_short_removes_nothing(site, disk, capfd, tmp_path, monkeypatch):
    jobs, _clips, _other = disk
    real = servercopy.ask_server

    def longer(settings, server, question):
        answer = real(settings, server, question)
        if question["op"] == "files":
            answer = [[path, size + 1] for path, size in answer]
        return answer

    monkeypatch.setattr(servercopy, "ask_server", longer)
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", tmp_path / "home") == 157
    assert "server-copy: removed" not in capfd.readouterr().out
    assert (jobs / "J1" / "job.json").exists()


def test_a_name_already_home_refuses_and_removes_nothing(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    home = tmp_path / "home"
    (home / "J1").mkdir(parents=True)
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", home) == 154
    assert (jobs / "J1" / "job.json").exists()


def test_a_link_leading_outside_is_copied_but_not_removed(site, disk, capfd, tmp_path):
    jobs, _clips, other = disk
    link = jobs / "out-link"
    link.symlink_to(other / "keep.txt")
    assert server_copy("--remove", "--who", "film", "get", link, tmp_path / "home") == 158
    captured = capfd.readouterr()
    assert captured.out.startswith("server-copy: copied 1 file")
    assert captured.err == (
        f"server-copy: {link} on gex leads outside film's folder {jobs.parent} by a link; nothing was removed\n")
    assert os.path.lexists(link)
    assert (other / "keep.txt").read_text(encoding="utf-8") == "keep\n"


def test_awkward_names_are_copied_and_removed_as_data(site, disk, tmp_path):
    jobs, _clips, _other = disk
    awkward = jobs / "it's \"$HOME\" 100% `id` Zoë"
    awkward.write_text("odd\n", encoding="utf-8")
    assert server_copy("--remove", "--who", "film", "get", awkward, tmp_path / "home") == 0
    assert (tmp_path / "home" / awkward.name).read_text(encoding="utf-8") == "odd\n"
    assert not awkward.exists()


@pytest.mark.parametrize("args, said", [
    (["--remove", "--who", "film", "put", "/home/a", "/x"], "--remove is for get"),
    (["--remove", "ls", "/x"], "--remove is for get"),
    (["--remove", "--who", "film", "rm", "/x/a"], "--remove is for get"),
    (["--remove", "get", "/x/a", "/home"], "get --remove needs --who PROJECT, the project whose files these are"),
    (["--who", "film", "get", "/x/a", "/home"], "--who is for rm and get --remove"),
])
def test_refuses_what_get_remove_does_not_take_before_connecting(site, disk, capfd, args, said):
    assert server_copy(*args) == 2
    assert capfd.readouterr().err == f"server-copy: {said}\n"
    assert site.ssh_calls() == []


def test_help_names_get_remove(capfd):
    assert server_copy("--help") == 0
    out = capfd.readouterr().out
    assert "server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] --remove --who PROJECT get" in out
    assert "--remove" in out


# ---- the project's own folder by convention, PROJECTS/PROJECT (Miao task 39; Settled 73) ----

def without(site, start):
    """The settings with every line beginning `start` taken out, and the [owners gex] section too."""
    text = site.settings.read_text(encoding="utf-8").split("\n[owners gex]")[0]
    site.settings.write_text("".join(line for line in text.splitlines(keepends=True) if not line.startswith(start))
                             + "\n", encoding="utf-8")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 39)")
def test_get_remove_needs_no_owners_section(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    without(site, "nothing to take out")
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", tmp_path / "home") == 0
    assert (tmp_path / "home" / "J1" / "job.json").exists()
    assert not (jobs / "J1").exists()


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 39)")
def test_get_remove_with_no_projects_line_is_refused_before_anything_is_copied(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    without(site, "projects =")
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", tmp_path / "home") == 158
    assert capfd.readouterr().err == (
        "server-copy: the settings name no projects folder for server gex: add a line projects = FOLDER (such as "
        "/data/work) under [server gex]; nothing was removed\n")
    assert site.ssh_calls() == []
    assert not (tmp_path / "home").exists()


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 39)")
def test_get_remove_with_a_who_that_is_not_a_projects_name_is_refused_before_connecting(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    assert server_copy("--remove", "--who", "../film", "get", jobs / "J1", tmp_path / "home") == 158
    assert "server-copy: '../film' is not a project's name" in capfd.readouterr().err
    assert site.ssh_calls() == []
