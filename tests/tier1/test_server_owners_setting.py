"""Tier 1: the map of whose folder is whose on a server, a settings section `[owners SERVER]` with a line for each
project, `PROJECT = FOLDER FOLDER ...`: the folders within which server-copy lets that project remove files (Miao task
33; Settled 68; PLAN.md, "Request 04")."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao (task 33: the map of whose folder is whose)", allow_module_level=True)

from servertools import servers

GOOD = """\
[project]
log = server log
known_hosts = known_hosts

[owners gex]
film-director-tools = /data/work/film-director-tools/jobs /data/clips/
local-llm-trial = '/data/work/trial results' /data/work/trial/clips-é

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example

[server desk]
address = desk.example.test
user = ana
key = keys/id_example
"""


def settings_with(tmp_path, text):
    folder = tmp_path / "project folder"
    (folder / "keys").mkdir(parents=True)
    (folder / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
    (folder / "known_hosts").write_text("203.0.113.7 ssh-ed25519 AAAAexample\n", encoding="utf-8")
    path = folder / "servers.conf"
    path.write_text(text, encoding="utf-8")
    return path


def refusal(path):
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "server-copy")
    return caught.value.code, caught.value.message


def test_each_projects_folders_are_read_for_its_server(tmp_path):
    settings = servers.read_settings(settings_with(tmp_path, GOOD), "server-copy")
    assert settings["servers"]["gex"]["owners"] == {
        "film-director-tools": ["/data/work/film-director-tools/jobs", "/data/clips"],
        "local-llm-trial": ["/data/work/trial results", "/data/work/trial/clips-é"],
    }


def test_a_server_with_no_owners_section_has_none(tmp_path):
    settings = servers.read_settings(settings_with(tmp_path, GOOD), "server-copy")
    assert settings["servers"]["desk"]["owners"] == {}


def test_the_section_may_come_after_its_server(tmp_path):
    first, _, rest = GOOD.partition("[owners gex]\n")
    owners, _, servers_part = rest.partition("\n[server gex]")
    text = first + "[server gex]" + servers_part + "\n[owners gex]\n" + owners + "\n"
    settings = servers.read_settings(settings_with(tmp_path, text), "server-copy")
    assert settings["servers"]["gex"]["owners"]["film-director-tools"] == [
        "/data/work/film-director-tools/jobs", "/data/clips"]


@pytest.mark.parametrize("change, problem", [
    (("[owners gex]", "[owners gpu]"),
     "[owners gpu] names no server in this file: add [server gpu] first"),
    (("film-director-tools = ", "-film = "),
     "[owners gex] '-film': a project's name is letters, digits, '.', '_' and '-', beginning with a letter or digit"),
    (("film-director-tools = /data/work/film-director-tools/jobs /data/clips/", "film-director-tools ="),
     "[owners gex] film-director-tools names no folder: write its folders after it"),
    (("/data/clips/", "/data/clips 'unclosed"),
     ("[owners gex] film-director-tools: \"/data/work/film-director-tools/jobs /data/clips 'unclosed\" cannot be "
     "split into words: No closing quotation")),
])
def test_a_wrong_owners_section_is_refused_naming_what_is_wrong(tmp_path, change, problem):
    path = settings_with(tmp_path, GOOD.replace(*change))
    assert refusal(path) == (120, f"server-copy: {path}: {problem}")


@pytest.mark.parametrize("folder", ["data/clips", "/", "//", "/data/../etc", "/data/./clips", "/data/%h",
                                    "/data/cl\x7fips"])
def test_a_folder_that_is_not_a_plain_absolute_folder_below_the_root_is_refused(tmp_path, folder):
    path = settings_with(tmp_path, GOOD.replace("/data/clips/", folder))
    assert refusal(path) == (
        120, (f"server-copy: {path}: [owners gex] film-director-tools: '{folder}' is not an absolute folder below / on "
             "the server (no . or .. part, no %, \" or control character)"))
