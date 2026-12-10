"""Tier 1: a server's `install` line in the settings file: the folder on the server that is server-tools' own, where
`server-card install` puts card (Miao task 29; Settled 65; PLAN.md, "server-card install")."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import afterjob

GOOD = """\
[project]
log = server log
known_hosts = known_hosts

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example
card = /data/work/server-tools/current/card --dir /data/card-queue
install = /data/work/server-tools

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


def test_a_server_may_name_its_install_folder(tmp_path):
    servers = afterjob.read_settings(settings_with(tmp_path, GOOD))["servers"]
    assert servers["gex"]["install"] == "/data/work/server-tools"
    assert servers["desk"]["install"] is None


@pytest.mark.parametrize(("given", "kept"), [("/data/my tools", "/data/my tools"),
                                             ("/data/work/server-tools/", "/data/work/server-tools"),
                                             ("/srv/café it's", "/srv/café it's")])
def test_the_install_folder_is_kept_as_given_without_a_trailing_slash(tmp_path, given, kept):
    text = GOOD.replace("install = /data/work/server-tools", f"install = {given}")
    assert afterjob.read_settings(settings_with(tmp_path, text))["servers"]["gex"]["install"] == kept


@pytest.mark.parametrize("given", ["work/server-tools", "~/server-tools", "/", "/data/../etc", "/data/./x/..",
                                   "/data/a\tb"])
def test_refuses_an_install_that_is_not_an_absolute_folder_of_its_own(tmp_path, given):
    path = settings_with(tmp_path, GOOD.replace("install = /data/work/server-tools", f"install = {given}"))
    with pytest.raises(afterjob.AfterJobError) as caught:
        afterjob.read_settings(path)
    assert (caught.value.code, caught.value.message) == (
        120, (f"after-job: {path}: [server gex] install '{given}': give an absolute folder on the server that is "
             "server-tools' own, such as /data/work/server-tools"))


def test_an_empty_install_is_refused_as_any_empty_value(tmp_path):
    path = settings_with(tmp_path, GOOD.replace("install = /data/work/server-tools", "install ="))
    with pytest.raises(afterjob.AfterJobError) as caught:
        afterjob.read_settings(path)
    assert caught.value.message == f"after-job: {path}: [server gex] install is empty: write a path after it"
