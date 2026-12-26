"""Tier 2: `server-copy --run-as USER` (Request 24 round 2; qiang's question of 21 December 2026, Squirrel: "add --run-as miao to server-run and server-copy, as
server-job already has"). Every command that server-copy runs on the server (tar, mkdir, the python3 that looks at files, the one that removes) is run as USER
through `sudo -n -u USER -- sh -c COMMAND`, so what is written there is USER's, not the login's. Nothing else about a copy changes.

The stand-in ssh runs the server's command here with sh; the stand-in sudo (tests/stubs/sudo-as) records its call and then runs what follows its own words."""
import json
import os
import shlex

import pytest
from conftest import STUBS

from servertools import servercopy


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args], clock=lambda: 0.0)   # so that a slow machine adds no line on the progress


@pytest.fixture
def sudo_log(site, monkeypatch, tmp_path):
    log = tmp_path / "sudo calls"
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-as'}:{os.environ['PATH']}")
    monkeypatch.setenv("RUNAS_TEST_SUDO_LOG", str(log))

    def calls():
        if not log.exists():
            return []
        return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]
    return calls


def commands(site):
    """The command each ssh call asked the server's shell to run."""
    return [call[-1] for call in site.ssh_calls()]


def things(tmp_path):
    folder = tmp_path / "mac"
    (folder / "beat 03").mkdir(parents=True)
    (folder / "beat 03" / "job.json").write_text('{"scene": 3}\n', encoding="utf-8")
    (folder / "voice it's.wav").write_bytes(b"RIFF....")
    return folder / "beat 03", folder / "voice it's.wav"


def test_put_runs_every_command_on_the_server_as_the_user_and_the_files_arrive(site, sudo_log, capfd, tmp_path):
    beat, voice = things(tmp_path)
    there = site.server / "incoming $HOME"
    assert server_copy("--run-as", "miao", "put", beat, voice, there) == 0
    assert (there / "beat 03" / "job.json").read_text(encoding="utf-8") == '{"scene": 3}\n'
    assert (there / "voice it's.wav").read_bytes() == b"RIFF...."
    assert capfd.readouterr().out == f"server-copy: copied 2 files, 21 bytes to {there} on gex\n"
    assert len(commands(site)) == 4   # the look, one mkdir-and-tar for each of the two paths, the check afterwards
    for command in commands(site):
        assert shlex.split(command)[:7] == ["sudo", "-n", "-u", "miao", "--", "sh", "-c"], command
    assert len(sudo_log()) == len(commands(site))
    assert all(call[:3] == ["-n", "-u", "miao"] for call in sudo_log())


def test_get_runs_every_command_on_the_server_as_the_user(site, sudo_log, capfd, tmp_path):
    folder = site.server / "results it's"
    here = tmp_path / "back"
    assert server_copy("--run-as", "miao", "get", folder / "a.txt", here) == 0
    assert (here / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    assert all(shlex.split(command)[:7] == ["sudo", "-n", "-u", "miao", "--", "sh", "-c"] for command in commands(site))
    assert sudo_log() and capfd.readouterr().err == ""


def test_ls_runs_as_the_user_and_lists_as_before(site, sudo_log, capfd):
    assert server_copy("--run-as", "miao", "--json", "ls", site.server / "results it's") == 0
    names = [entry["name"] for entry in json.loads(capfd.readouterr().out)]
    assert names == ["a.txt", "model.safetensors", "sub"]
    [command] = commands(site)
    assert shlex.split(command)[:7] == ["sudo", "-n", "-u", "miao", "--", "sh", "-c"]


def test_rm_runs_as_the_user_and_removes_as_before(site, sudo_log, disk, capfd):
    jobs, _clips, _other = disk
    assert server_copy("--run-as", "miao", "--who", "film", "rm", jobs / "J1") == 0
    assert not (jobs / "J1").exists()
    assert (jobs / "J2" / "in.txt").exists()
    assert sudo_log() and all(shlex.split(c)[:5] == ["sudo", "-n", "-u", "miao", "--"] for c in commands(site))


def test_get_remove_runs_both_the_copy_and_the_removal_as_the_user(site, sudo_log, disk, tmp_path):
    jobs, _clips, _other = disk
    assert server_copy("--run-as", "miao", "--remove", "--who", "film", "get", jobs / "J2", tmp_path / "back") == 0
    assert (tmp_path / "back" / "J2" / "in.txt").exists() and not (jobs / "J2").exists()
    assert all(shlex.split(c)[:5] == ["sudo", "-n", "-u", "miao", "--"] for c in commands(site))


def test_a_dry_run_asks_its_questions_as_the_user_too_and_copies_nothing(site, sudo_log, tmp_path, capfd):
    beat, voice = things(tmp_path)
    there = site.server / "incoming"
    assert server_copy("--run-as", "miao", "--dry-run", "put", beat, voice, there) == 0
    assert not there.exists()
    assert commands(site) and all(shlex.split(c)[:5] == ["sudo", "-n", "-u", "miao", "--"] for c in commands(site))
    assert "would copy" in capfd.readouterr().out


def test_without_run_as_sudo_is_never_used(site, sudo_log, tmp_path):
    beat, voice = things(tmp_path)
    assert server_copy("put", beat, voice, site.server / "incoming") == 0
    assert sudo_log() == []
    assert not any(shlex.split(command)[0] == "sudo" for command in commands(site))          # the program that is sent names it, in a line for a person to type


def test_home_is_refused_with_run_as_before_anything_is_asked(site, sudo_log, capfd, tmp_path):
    assert server_copy("--run-as", "miao", "home", site.server / "results it's", tmp_path) == 2
    assert capfd.readouterr().err == "server-copy: --run-as is for put, get, ls and rm\n"
    assert site.ssh_calls() == []


@pytest.mark.parametrize("name", ["", "Miao", "1miao", "-x", "mi ao", "miao;id", "$(id)", "a" * 32, "zoë"])
def test_a_user_name_that_is_not_plain_is_refused_before_anything_is_asked(site, sudo_log, capfd, tmp_path, name):
    beat, _voice = things(tmp_path)
    assert server_copy(f"--run-as={name}", "put", beat, site.server / "incoming") == 2
    assert capfd.readouterr().err == (f"server-copy: --run-as {name}: give 1 to 31 of a-z, 0-9, _ and -, "
                                      "beginning with a letter\n")
    assert site.ssh_calls() == [] and sudo_log() == []


def test_a_sudo_that_refuses_is_said_plainly_and_nothing_is_copied(site, sudo_log, monkeypatch, capfd, tmp_path):
    monkeypatch.setenv("RUNAS_TEST_SUDO_REFUSES", "yes")
    beat, voice = things(tmp_path)
    there = site.server / "incoming"
    code = server_copy("--run-as", "miao", "put", beat, voice, there)
    assert code != 0
    err = capfd.readouterr().err
    assert "\nserver-copy: " in "\n" + err and "Traceback" not in err
    assert not (there / "voice it's.wav").exists()


def test_a_shortened_run_as_is_refused(site, capfd, tmp_path):
    beat, _voice = things(tmp_path)
    assert server_copy("--run", "miao", "put", beat, site.server / "incoming") == 2
    assert site.ssh_calls() == []
