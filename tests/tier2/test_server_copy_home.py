"""Tier 2: server-copy home, the verb (Miao task 72b; Settled 110; PLAN.md "server-copy home", "How it is built").
servercopy hands home's paths and flags to copyhome.home (task 72a), here replaced by a recorder, so these tests pin
only the command line: the verb, its flags, its refusals, the server found leniently as for get, the help, and no flag
taken from its first letters (shared rule 7)."""
import inspect

import pytest
from conftest import remove_setting

from servertools import copyhome, servercopy
from servertools.copybase import Refused

REAL_HOME = copyhome.home


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args], clock=lambda: 0.0)   # so that a slow machine adds no line on the progress


@pytest.fixture
def calls(monkeypatch):
    """Each call of copyhome.home, its arguments bound to their names; it copies nothing."""
    made = []

    def record(*args, **kwargs):
        made.append(dict(inspect.signature(REAL_HOME).bind(*args, **kwargs).arguments))

    monkeypatch.setattr(copyhome, "home", record)
    return made


def flags(call):
    return (list(call["sources"]), call["local_folder"], list(call.get("excludes", ())), call.get("check", False),
            call.get("dry_run", False))


def test_home_hands_every_server_path_and_the_local_folder_to_copyhome(site, calls, tmp_path, capfd):
    local = tmp_path / "home results"
    assert server_copy("home", "/data/work/a", "/data/work/b c", local) == 0
    [call] = calls
    assert flags(call) == (["/data/work/a", "/data/work/b c"], str(local), [], False, False)
    assert call["name"] == "gex"
    assert (call["server"]["address"], call["server"]["user"], call["server"]["port"]) == ("203.0.113.7", "root", 22)
    assert str(call["settings"]["known_hosts"]).endswith("known_hosts")
    assert capfd.readouterr() == ("", "")
    assert [ssh[-1] for ssh in site.ssh_calls()] == ["true"]      # whether the server answers, asked once (Request 17)


def test_exclude_again_for_more_and_check_come_after_the_verb(site, calls, tmp_path):
    local = tmp_path / "home"
    assert server_copy("home", "--exclude", "*.safetensors", "--exclude", "big dir/", "--check", "/data/work/a",
                       local) == 0
    assert flags(calls[0]) == (["/data/work/a"], str(local), ["*.safetensors", "big dir/"], True, False)


def test_flags_may_come_between_the_paths_too(site, calls, tmp_path):
    local = tmp_path / "home"
    assert server_copy("home", "/data/work/a", "--exclude", "*.bin", "/data/work/b", local) == 0
    assert flags(calls[0]) == (["/data/work/a", "/data/work/b"], str(local), ["*.bin"], False, False)


def test_dry_run_is_handed_on(site, calls, tmp_path):
    local = tmp_path / "home"
    assert server_copy("--dry-run", "home", "/data/work/a", local) == 0
    assert flags(calls[0]) == (["/data/work/a"], str(local), [], False, True)


def test_a_refusal_from_copyhome_is_said_and_its_code_returned(site, monkeypatch, tmp_path, capfd):
    def refuse(*args, **kwargs):
        raise Refused("server-copy: the copy of /data/work/a from gex is not complete (rsync exit 23): gone; run it "
                      "again to carry on", 161)

    monkeypatch.setattr(copyhome, "home", refuse)
    assert server_copy("home", "/data/work/a", tmp_path / "home") == 161
    assert capfd.readouterr() == ("", ("server-copy: the copy of /data/work/a from gex is not complete (rsync exit "
                                       "23): gone; run it again to carry on\n"))


def test_home_takes_a_server_lacking_a_line_only_other_steps_need_as_get_does(site, calls, tmp_path, capfd):
    remove_setting(site.settings, "projects")
    assert server_copy("home", "/data/work/a", tmp_path / "home") == 0
    assert capfd.readouterr().err == (f"server-copy: {site.settings}: [server gex] has no projects line (not needed "
                                      "to copy files home): add one\n")
    assert len(calls) == 1


def test_home_still_refuses_a_server_not_in_known_hosts(site, calls, tmp_path, capfd):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert server_copy("home", "/data/work/a", tmp_path / "home") == 151
    assert "has no line in" in capfd.readouterr().err
    assert calls == []


def test_home_needs_a_server_path_and_then_the_local_folder(site, calls, capfd):
    assert server_copy("home", "/data/work/a") == 2
    assert capfd.readouterr().err == ("server-copy: home needs at least one path to copy and then the folder to copy "
                                      "into\n")
    assert calls == []


@pytest.mark.parametrize("args, said", [
    (("--replace", "home"), "server-copy: --replace is for put and get"),
    (("--remove", "--who", "film", "home"), "server-copy: --remove is for get"),
    (("--who", "film", "home"), "server-copy: --who is for rm and get --remove"),
    (("--json", "home"), "server-copy: --json is for ls"),
])
def test_flags_of_the_other_verbs_are_refused_with_home(site, calls, tmp_path, capfd, args, said):
    assert server_copy(*args, "/data/work/a", tmp_path / "home") == 2
    assert capfd.readouterr().err == said + "\n"
    assert calls == []


@pytest.mark.parametrize("verb", ["put", "get"])
def test_exclude_and_check_are_for_home_only(site, calls, tmp_path, capfd, verb):
    assert server_copy(verb, "--exclude", "*.bin", "/data/work/a", tmp_path / "home") == 2
    assert capfd.readouterr().err == "server-copy: --exclude is for home\n"
    assert server_copy(verb, "--check", "/data/work/a", tmp_path / "home") == 2
    assert capfd.readouterr().err == "server-copy: --check is for home\n"
    assert site.ssh_calls() == []


def test_exclude_and_check_are_refused_with_ls_and_rm_too(site, calls, capfd):
    assert server_copy("--exclude", "*.bin", "ls", "/data/work") == 2
    assert capfd.readouterr().err == "server-copy: --exclude is for home\n"
    assert server_copy("--check", "--who", "film", "rm", "/data/work/a") == 2
    assert capfd.readouterr().err == "server-copy: --check is for home\n"
    assert site.ssh_calls() == []


def test_dry_run_with_ls_names_home_among_the_verbs_it_is_for(site, capfd):
    assert server_copy("--dry-run", "ls", "/data/work") == 2
    assert capfd.readouterr().err == "server-copy: --dry-run is for put, get, home and rm\n"


def test_a_verb_that_is_none_of_them_names_home_among_them(site, capfd):
    assert server_copy("send", "a", "b") == 2
    assert capfd.readouterr().err == "server-copy: 'send' is not put, get, home, ls or rm\n"


def test_help_gives_homes_form_its_flags_and_its_exit_codes(capfd):
    assert server_copy("--help") == 0
    out = capfd.readouterr().out
    assert ("server-copy [--settings FILE] [--server NAME] [--dry-run] home [--exclude PATTERN]... [--check] "
            "[--verbose] SERVER_PATH... LOCAL_FOLDER") in out
    assert "--exclude PATTERN" in out
    assert "--check" in out
    assert "  160  home: there is no rsync on this Mac (/usr/bin/rsync)\n" in out
    assert "  161  home: the copy is not complete (rsync exit 23 or 24): run it again to carry on\n" in out
    assert "  162  home: rsync failed in another way (the message gives its words)" in out


@pytest.mark.parametrize("short, whole", [("--dry", "--dry-run"), ("--serv", "--server"), ("--repl", "--replace"),
                                          ("--exc", "--exclude"), ("--che", "--check")])
def test_no_flag_is_taken_from_its_first_letters(site, calls, tmp_path, capfd, short, whole):
    args = [short, "gex"] if whole == "--server" else [short]
    assert server_copy(*args, "get", "/data/work/a", tmp_path / "home") == 2
    assert f"unrecognized arguments: {short}" in capfd.readouterr().err
    assert site.ssh_calls() == []
    assert calls == []
