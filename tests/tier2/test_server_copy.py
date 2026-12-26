"""Tier 2: server-copy copies files and folders to and from a server, by tar over the checked ssh.

The stand-in ssh (tests/stubs/ssh) runs the command for the server here, with sh, so the server's disk is a folder
of the test's own and the real tar and python3 answer.
"""
import subprocess
import sys

import pytest
from conftest import STUBS

from servertools import copyagain, servercopy

SERVER_COPY = str(STUBS.parent.parent / "server-copy")


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args], clock=lambda: 0.0)   # so that a slow machine adds no line on the progress


# ---- the command line ----

def test_help_names_both_forms_every_flag_and_the_exit_codes(capfd):
    assert server_copy("--help") == 0
    out = capfd.readouterr().out
    for word in ("put", "get", "--settings", "--server", "--dry-run", "--replace"):
        assert word in out
    for code in ("150", "151", "152", "153", "154", "155", "156", "157"):
        assert code in out


def test_refuses_a_verb_that_is_not_put_get_or_ls(site, capfd):
    assert server_copy("send", "a", "b") == 2
    assert "server-copy: 'send' is not put, get, " in capfd.readouterr().err  # the whole list: test_server_copy_home.py
    assert site.ssh_calls() == []


def test_refuses_put_or_get_without_both_a_path_and_a_folder(site, capfd):
    for direction in ("put", "get"):
        assert server_copy(direction, "only-one") == 2
        assert "needs at least one path to copy and then the folder to copy into" in capfd.readouterr().err
    assert site.ssh_calls() == []


# ---- get ----

def test_get_copies_a_folder_and_a_file_into_a_folder_it_makes_and_says_how_much(site, capfd, tmp_path):
    home = tmp_path / "clips here"
    assert server_copy("get", site.results, site.results / "a.txt", home) == 0
    assert (home / "results it's" / "sub" / "b.txt").read_text(encoding="utf-8") == "beta beta\n"
    assert (home / "results it's" / "model.safetensors").read_text(encoding="utf-8") == "big\n"
    assert (home / "a.txt").read_text(encoding="utf-8") == "alpha\n"
    out = capfd.readouterr().out
    assert out == f"server-copy: copied 4 files, 26 bytes from gex to {home}\n"


def test_get_hands_awkward_names_to_the_server_as_data(site, tmp_path):
    awkward = site.server / "it's a $HOME `id` \\ Zoë\nnew line"
    awkward.write_text("odd\n", encoding="utf-8")
    home = tmp_path / "home"
    assert server_copy("get", awkward, home) == 0
    assert (home / awkward.name).read_text(encoding="utf-8") == "odd\n"
    assert not (site.server / "id").exists()


# ---- put ----

def local_things(tmp_path):
    """A folder and a file here to put on the server."""
    beat = tmp_path / "beat 03"
    (beat / "frames").mkdir(parents=True)
    (beat / "frames" / "start.png").write_bytes(b"\x89PNG not really\n")
    (beat / "job.json").write_text('{"scene": 3}\n', encoding="utf-8")
    voice = tmp_path / "voice it's.wav"
    voice.write_bytes(b"RIFF....")
    return beat, voice


def test_put_copies_a_folder_and_a_file_into_a_server_folder_it_makes_and_says_how_much(site, capfd, tmp_path):
    beat, voice = local_things(tmp_path)
    there = site.server / "incoming $HOME"
    assert server_copy("put", beat, voice, there) == 0
    assert (there / "beat 03" / "frames" / "start.png").read_bytes() == b"\x89PNG not really\n"
    assert (there / "beat 03" / "job.json").read_text(encoding="utf-8") == '{"scene": 3}\n'
    assert (there / "voice it's.wav").read_bytes() == b"RIFF...."
    assert capfd.readouterr().out == f"server-copy: copied 3 files, 37 bytes to {there} on gex\n"


def test_put_has_the_server_unpack_and_this_mac_pack(site, tmp_path):
    beat, _voice = local_things(tmp_path)
    assert server_copy("put", beat, site.server / "in") == 0
    commands = [call[-1] for call in site.ssh_calls()]
    assert any('"-xf", "-"' in command for command in commands), commands
    assert not any(" -cf -" in command for command in commands), commands


# ---- refused before anything is copied ----

def test_put_refuses_a_local_path_that_is_missing_and_connects_to_nothing(site, capfd, tmp_path):
    assert server_copy("put", tmp_path / "no such clip.mp4", site.server / "in") == 155
    assert f"server-copy: {tmp_path / 'no such clip.mp4'} is not here" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_get_refuses_a_server_path_that_is_missing_and_copies_nothing(site, capfd, tmp_path):
    home = tmp_path / "home"
    assert server_copy("get", site.results, site.server / "gone", home) == 155
    assert f"server-copy: {site.server / 'gone'} is not a file or folder on gex" in capfd.readouterr().err
    assert not home.exists()
    assert len(site.ssh_calls()) == 1


def test_put_refuses_names_already_in_the_server_folder_naming_them_all(site, capfd, tmp_path):
    beat, voice = local_things(tmp_path)
    there = site.server / "in"
    (there / "beat 03").mkdir(parents=True)
    (there / "voice it's.wav").write_bytes(b"older")
    assert server_copy("put", beat, voice, there) == 154
    err = capfd.readouterr().err
    assert "already in" in err and "'beat 03'" in err and "\"voice it's.wav\"" in err and "--replace" in err
    assert (there / "voice it's.wav").read_bytes() == b"older"
    assert list((there / "beat 03").iterdir()) == []


def test_put_with_replace_writes_over_files_of_the_same_name_and_deletes_nothing(site, tmp_path):
    beat, voice = local_things(tmp_path)
    there = site.server / "in"
    (there / "beat 03").mkdir(parents=True)
    (there / "beat 03" / "keep.txt").write_text("mine\n", encoding="utf-8")
    (there / "voice it's.wav").write_bytes(b"older")
    assert server_copy("--replace", "put", beat, voice, there) == 0
    assert (there / "voice it's.wav").read_bytes() == b"RIFF...."
    assert (there / "beat 03" / "keep.txt").read_text(encoding="utf-8") == "mine\n"


def test_get_refuses_names_already_in_the_local_folder_and_replace_writes_over_them(site, capfd, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "a.txt").write_text("mine\n", encoding="utf-8")
    assert server_copy("get", site.results / "a.txt", home) == 154
    assert "already in" in capfd.readouterr().err
    assert (home / "a.txt").read_text(encoding="utf-8") == "mine\n"
    assert server_copy("--replace", "get", site.results / "a.txt", home) == 0
    assert (home / "a.txt").read_text(encoding="utf-8") == "alpha\n"


def test_the_settings_and_the_server_are_checked_as_server_card_checks_them(site, capfd, tmp_path):
    beat, _voice = local_things(tmp_path)
    assert server_copy("--server", "nope", "put", beat, site.server) == 151
    assert "there is no server 'nope'" in capfd.readouterr().err
    (site.project / "keys" / "id_example").unlink()
    assert server_copy("put", beat, site.server) == 152
    capfd.readouterr()
    site.settings.write_text(site.settings.read_text(encoding="utf-8")
                             + "\n[server lab]\naddress = 203.0.113.8\nuser = root\nkey = k\n", encoding="utf-8")
    assert server_copy("put", beat, site.server) == 150
    assert "name one with --server (gex, lab)" in capfd.readouterr().err
    assert site.ssh_calls() == []


# ---- failures while copying ----

def test_a_server_that_cannot_be_reached_is_its_own_error_and_nothing_is_copied(site, capfd, tmp_path, monkeypatch):
    site.ssh_fails.write_text("50\n", encoding="utf-8")       # it tries for two minutes (test_server_copy_start.py)
    monkeypatch.setattr(copyagain, "START_LIMIT", 0)
    home = tmp_path / "home"
    assert server_copy("get", site.results, home) == 153
    err = capfd.readouterr().err
    assert "server-copy: cannot reach server gex (ssh exit 255)" in err and "never starts a server" in err
    assert not home.exists()


def test_a_connection_lost_during_a_get_is_153_and_says_the_copy_is_not_complete(site, capfd, tmp_path, monkeypatch):
    big = site.server / "big"
    big.mkdir()
    (big / "clip.bin").write_bytes(b"x" * 200000)
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", " -cf - ")
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "70000")
    site.ssh_fails.write_text("50\n", encoding="utf-8")       # each time it tries again too (test_server_copy_again.py)
    monkeypatch.setattr(copyagain.Clock, "sleep", staticmethod(lambda seconds: None))
    assert server_copy("get", big, tmp_path / "home") == 153
    err = capfd.readouterr().err
    assert f"server-copy: the connection to gex was lost while copying {big}: the copy is not complete" in err


def test_tar_failing_on_the_server_is_156(site, capfd, tmp_path):
    secret = site.results / "unreadable.txt"
    secret.write_text("no\n", encoding="utf-8")
    secret.chmod(0)
    try:
        assert server_copy("get", site.results, tmp_path / "home") == 156
    finally:
        secret.chmod(0o600)
    assert f"server-copy: the copy of {site.results} failed (tar on gex: exit " in capfd.readouterr().err


def test_a_copy_that_arrives_short_is_157_naming_the_file(site, capfd, tmp_path, monkeypatch):
    beat, voice = local_things(tmp_path)
    real = servercopy.ask_server

    def shorter(settings, server, question):
        answer = real(settings, server, question)
        if question["op"] == "files":
            answer = [[path, size - 1 if path.endswith("job.json") else size] for path, size in answer]
        return answer

    monkeypatch.setattr(servercopy, "ask_server", shorter)
    there = site.server / "in"
    assert server_copy("put", beat, voice, there) == 157
    err = capfd.readouterr().err
    assert f"server-copy: the copy to {there} on gex is not complete: 1 file missing or of another size" in err
    assert "beat 03/job.json" in err


def test_a_check_on_the_server_that_fails_is_156(site, capfd, tmp_path, monkeypatch):
    monkeypatch.setattr(servercopy, "LOOK", "raise SystemExit(3)")
    assert server_copy("get", site.results, tmp_path / "home") == 156
    assert "server-copy: the check on gex failed (python3 there: exit 3)" in capfd.readouterr().err


# ---- the dry run, and the program itself ----

def test_a_dry_run_of_put_checks_the_server_says_what_it_would_copy_and_copies_nothing(site, capfd, tmp_path):
    beat, voice = local_things(tmp_path)
    there = site.server / "in"
    assert server_copy("--dry-run", "put", beat, voice, there) == 0
    assert capfd.readouterr().out == (f"server-copy: would copy {beat}, {voice} to {there} on gex "
                                      "(3 files, 37 bytes)\n")
    assert not there.exists()
    assert len(site.ssh_calls()) == 1


def test_a_dry_run_of_get_says_what_it_would_copy_and_makes_nothing(site, capfd, tmp_path):
    home = tmp_path / "home"
    assert server_copy("--dry-run", "get", site.results, home) == 0
    assert capfd.readouterr().out == f"server-copy: would copy {site.results} from gex to {home} (3 files, 20 bytes)\n"
    assert not home.exists()
    assert all(" -cf - " not in call[-1] for call in site.ssh_calls())


def test_a_dry_run_still_refuses_a_name_already_there(site, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "a.txt").write_text("mine\n", encoding="utf-8")
    assert server_copy("--dry-run", "get", site.results / "a.txt", home) == 154


def test_the_server_copy_file_runs_as_a_program(site, tmp_path):
    done = subprocess.run([SERVER_COPY, "get", str(site.results / "a.txt"), str(tmp_path / "home")],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert done.stdout == f"server-copy: copied 1 file, 6 bytes from gex to {tmp_path / 'home'}\n"


def test_tar_failing_here_is_156_and_says_it_was_here(site, capfd, tmp_path):
    beat, _voice = local_things(tmp_path)
    secret = beat / "unreadable.txt"
    secret.write_text("no\n", encoding="utf-8")
    secret.chmod(0)
    try:
        assert server_copy("put", beat, site.server / "in") == 156
    finally:
        secret.chmod(0o600)
    assert f"server-copy: the copy of {beat} failed (tar here: exit " in capfd.readouterr().err


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS's extended attributes, set with its xattr")
def test_put_sends_no_macos_extended_attributes_or_apple_double_files(site, tmp_path, monkeypatch):
    beat, _voice = local_things(tmp_path)
    tagged = beat / "job.json"
    subprocess.run(["/usr/bin/xattr", "-w", "org.example.test", "invented", str(tagged)], check=True)
    sent = tmp_path / "what ssh was sent"
    monkeypatch.setenv("AFTER_TEST_SSH_STDIN", str(sent))
    assert server_copy("put", beat, site.server / "in") == 0
    archive = sent.read_bytes()
    assert b"job.json" in archive
    assert b"xattr" not in archive and b"org.example.test" not in archive
    assert b"._job.json" not in archive


def test_with_several_servers_the_default_is_used(site, capfd, tmp_path):
    # PLAN.md "A default server in the settings file" (Settled 215): as if --server gex were given
    text = site.settings.read_text(encoding="utf-8") + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = k\n"
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1), encoding="utf-8")
    home = tmp_path / "here"
    assert server_copy("get", site.results / "a.txt", home) == 0
    assert capfd.readouterr().out == f"server-copy: copied 1 file, 6 bytes from gex to {home}\n"
    assert (home / "a.txt").read_text(encoding="utf-8") == "alpha\n"
