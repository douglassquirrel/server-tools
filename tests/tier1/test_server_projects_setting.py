"""Tier 1: a server's `projects` line in the settings file: the folder on the server under which each project has its
own folder, PROJECTS/PROJECT, within which server-copy lets that project remove files (Miao task 37; Settled 73;
PLAN.md, "Request 04")."""


import pytest

from servertools import servers

GOOD = """\
[project]
log = server log
known_hosts = known_hosts

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example
projects = /data/work/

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


def test_a_server_may_name_its_projects_folder_without_a_trailing_slash(tmp_path):
    found = servers.read_settings(settings_with(tmp_path, GOOD), "server-copy")["servers"]
    assert found["gex"]["projects"] == "/data/work"
    assert found["desk"]["projects"] is None


def test_a_projects_folder_with_a_space_and_non_ascii_is_kept_as_written(tmp_path):
    text = GOOD.replace("projects = /data/work/", "projects = /data/our work é")
    found = servers.read_settings(settings_with(tmp_path, text), "server-copy")["servers"]
    assert found["gex"]["projects"] == "/data/our work é"


@pytest.mark.parametrize("value", ["data/work", "/", "//", "/data/../etc", "/data/./work", "/data/%h", '/data/"w"'])
def test_a_projects_line_that_is_not_an_absolute_folder_below_the_root_is_refused(tmp_path, value):
    path = settings_with(tmp_path, GOOD.replace("projects = /data/work/", f"projects = {value}"))
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "server-copy")
    assert (caught.value.code, caught.value.message) == (
        120, (f"server-copy: {path}: [server gex] projects '{value}': give an absolute folder on the server under "
             "which each project has a folder of its own, such as /data/work"))


def test_an_empty_projects_line_is_refused(tmp_path):
    path = settings_with(tmp_path, GOOD.replace("projects = /data/work/", "projects ="))
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "server-copy")
    assert caught.value.message == f"server-copy: {path}: [server gex] projects is empty: write a path after it"


def test_an_owners_section_is_refused_as_an_unknown_section(tmp_path):
    path = settings_with(tmp_path, GOOD + "\n[owners gex]\nfilm = /data/work/film\n")
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "server-copy")
    assert caught.value.message == (
        f"server-copy: {path}: unknown section [owners gex]: the sections are [project] and [server NAME]")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_install_line_is_refused_as_an_unknown_key(tmp_path):
    path = settings_with(tmp_path, GOOD.replace("projects = /data/work/", "projects = /data/work/\n"
                                                                            "install = /data/work/server-tools"))
    with pytest.raises(servers.ServerError) as caught:
        servers.read_settings(path, "server-card")
    assert (caught.value.code, caught.value.message) == (
        120, (f"server-card: {path}: [server gex] has an unknown key 'install': a server may have address, user, key, "
              "port, card, stop, state, processes, llama_swap, aws_instance, aws_region, aws_secret, nebius_instance, nebius_project, nebius_secret, hourly_cost and "
              "projects"))
