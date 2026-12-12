"""Tier 2: server-copy get takes a server that lacks a line some other step needs, says each such line and copies home
(Miao task 52b; film-director-tools' Request 08; Settled 88; PLAN.md "The whole settings file checked at every
start", (C)). get --remove, put, ls and rm still refuse the server; get still refuses one not in known_hosts (L1)."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import no_line, remove_setting, set_setting

from servertools import servercopy


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def not_needed(site, key):
    return (f"server-copy: {site.settings}: [server gex] has no {key} line (not needed to copy files home): add "
            "one\n")


def test_get_with_no_projects_line_says_so_and_copies_home(site, capfd, tmp_path):
    remove_setting(site.settings, "projects")
    home = tmp_path / "home"
    assert server_copy("get", site.results / "a.txt", home) == 0
    out, err = capfd.readouterr()
    assert err == not_needed(site, "projects")
    assert out == f"server-copy: copied 1 file, 6 bytes from gex to {home}\n"
    assert (home / "a.txt").read_text(encoding="utf-8") == "alpha\n"


def test_get_with_no_card_line_says_so_and_copies_home(site, capfd, tmp_path):
    remove_setting(site.settings, "card")
    home = tmp_path / "home"
    assert server_copy("get", site.results / "a.txt", home) == 0
    assert capfd.readouterr().err == not_needed(site, "card")
    assert (home / "a.txt").read_text(encoding="utf-8") == "alpha\n"


def test_get_with_only_some_aws_lines_says_each_one_missing_in_order(site, capfd, tmp_path):
    set_setting(site.settings, "aws_region", "eu-north-1")
    set_setting(site.settings, "hourly_cost", "6.94 EUR")
    assert server_copy("get", site.results / "a.txt", tmp_path / "home") == 0
    assert capfd.readouterr().err == not_needed(site, "aws_instance") + not_needed(site, "aws_secret")


def test_get_with_neither_says_card_first(site, capfd, tmp_path):
    remove_setting(site.settings, "card")
    remove_setting(site.settings, "projects")
    assert server_copy("get", site.results / "a.txt", tmp_path / "home") == 0
    assert capfd.readouterr().err == not_needed(site, "card") + not_needed(site, "projects")


def test_a_dry_run_of_get_says_so_too(site, capfd, tmp_path):
    remove_setting(site.settings, "projects")
    assert server_copy("--dry-run", "get", site.results / "a.txt", tmp_path / "home") == 0
    assert capfd.readouterr().err == not_needed(site, "projects")
    assert not (tmp_path / "home").exists()


def test_a_whole_server_is_copied_from_with_nothing_said_on_stderr(site, capfd, tmp_path):
    assert server_copy("get", site.results / "a.txt", tmp_path / "home") == 0
    assert capfd.readouterr().err == ""


def test_get_still_refuses_a_server_not_in_known_hosts(site, capfd, tmp_path):
    remove_setting(site.settings, "projects")
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert server_copy("get", site.results / "a.txt", tmp_path / "home") == 151
    assert "has no line in" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_get_remove_still_refuses_a_server_with_no_card_line(site, capfd, tmp_path):
    remove_setting(site.settings, "card")
    assert server_copy("--remove", "--who", "film", "get", site.results / "a.txt", tmp_path / "home") == 150
    assert capfd.readouterr().err == no_line("server-copy", site.settings, "card")
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args", [("put", "a.txt", "/srv/x"), ("ls", "/srv"), ("--who", "film", "rm", "/srv/x")])
def test_put_ls_and_rm_still_refuse_a_server_with_no_projects_line(site, capfd, tmp_path, args):
    remove_setting(site.settings, "projects")
    (site.project / "a.txt").write_text("alpha\n", encoding="utf-8")
    assert server_copy(*args) == 150
    assert capfd.readouterr().err == no_line("server-copy", site.settings, "projects")
    assert site.ssh_calls() == []
