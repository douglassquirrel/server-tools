"""Tier 2: what stays as it is when server-copy puts a tree with a read-only folder (test_server_copy_read_only_folder.py
has what changes): the modes and the files arrive, and the option is for the server's GNU tar alone, never the Mac's."""
import subprocess

from test_server_copy_read_only_folder import server_copy, tree

from servertools import servercopy


def test_the_files_and_the_read_only_modes_arrive(site, tmp_path):
    there = site.server / "in"
    assert server_copy("put", tree(tmp_path), there) == 0
    top = there / "voice it's"
    assert (top / "fixed" / "deep" / "a").read_text(encoding="utf-8") == "fixed/deep/a\n"
    assert [(top / name).stat().st_mode & 0o777 for name in ("fixed", "fixed/deep")] == [0o555, 0o555]


def test_the_macs_own_tar_is_never_given_the_option(site, tmp_path, monkeypatch):
    here = []
    real = subprocess.Popen

    def spy(argv, *args, **more):
        if argv[0] == "tar":
            here.append(argv)
        return real(argv, *args, **more)

    monkeypatch.setattr(servercopy.subprocess, "Popen", spy)
    assert server_copy("put", tree(tmp_path), site.server / "in") == 0
    assert server_copy("get", site.server / "in" / "voice it's", tmp_path / "home") == 0
    assert len(here) == 2 and not any("--delay-directory-restore" in argv for argv in here)
