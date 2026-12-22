"""Tier 1: the settings file's optional default server (PLAN.md "A default server in the settings file", Settled 215)."""
import pytest

from servertools import servers

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
TWO = """\
[project]
log = server log
known_hosts = known_hosts
{default}
[server vmiao]
address = 203.0.113.7
user = root
key = keys/id_example

[server ning]
address = 203.0.113.20
user = squirrel
key = keys/id_example
"""


def settings(tmp_path, default="", text=TWO):
    path = tmp_path / "servers.conf"
    path.write_text(text.format(default=default), encoding="utf-8")
    return servers.read_settings(path, "server-card")


@XFAIL
def test_reads_the_default(tmp_path):
    assert settings(tmp_path, "default = vmiao\n")["default"] == "vmiao"


@XFAIL
def test_without_a_default_it_is_none(tmp_path):
    assert settings(tmp_path)["default"] is None


@XFAIL
def test_a_default_that_names_no_server_in_the_file_is_refused(tmp_path):
    with pytest.raises(servers.ServerError) as caught:
        settings(tmp_path, "default = desk\n")
    assert caught.value.code == 120
    assert caught.value.message.endswith(
        "[project] default 'desk' names no server in this file (it has: ning, vmiao)")


@XFAIL
def test_the_default_may_name_the_only_server(tmp_path):
    one = TWO.split("\n[server ning]")[0] + "\n"
    assert settings(tmp_path, "default = vmiao\n", text=one)["default"] == "vmiao"


@XFAIL
def test_a_default_with_another_word_is_refused(tmp_path):
    with pytest.raises(servers.ServerError) as caught:
        settings(tmp_path, "default = vmiao ning\n")
    assert caught.value.message.endswith(
        "[project] default 'vmiao ning' names no server in this file (it has: ning, vmiao)")


def test_project_still_refuses_other_unknown_keys(tmp_path):
    with pytest.raises(servers.ServerError) as caught:
        settings(tmp_path, "colour = blue\n")
    assert "unknown key 'colour'" in caught.value.message


@XFAIL
def test_the_server_used_is_the_one_named_else_the_only_one_else_the_default(tmp_path):
    # PLAN.md "A default server in the settings file", item 2: one rule, in servers.py, for every command
    with_default = settings(tmp_path, "default = ning\n")
    assert servers.chosen_server(with_default, "vmiao") == "vmiao"
    assert servers.chosen_server(with_default, None) == "ning"
    assert servers.chosen_server(settings(tmp_path), None) is None
    one = TWO.split("\n[server ning]")[0] + "\n"
    assert servers.chosen_server(settings(tmp_path, text=one), None) == "vmiao"
