"""Tier 2: server-settings check reads the settings file and checks each server as every program does, contacting
nothing (Miao task 51; film-director-tools' Request 08; Settled 88; PLAN.md "The whole settings file checked at every
start, and server-settings check", (B)).

The servers are invented; the stand-in ssh records any call, and none is made."""
import os
import shutil
import subprocess

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import STUBS, no_line, remove_setting, set_setting

from servertools import serversettings

SERVER_SETTINGS = str(STUBS.parent.parent / "server-settings")
AWS_LINES = (("aws_instance", "i-0123456789abcdef0"), ("aws_region", "eu-north-1"), ("aws_secret", "aws-example"),
             ("hourly_cost", "6.94 EUR"))
ODD_FOLDER = "it's $HOME \"q\" \\ é"


def server_settings(*args):
    return serversettings.main(list(args))


def right(path, name="gex", aws=False):
    lines = "card, projects and the AWS lines" if aws else "card and projects"
    return f"server-settings: {path} is right: server {name} has address, user, key, {lines}\n"


def add_server(site, name, address="203.0.113.8"):
    """A second, whole server after gex in the settings file, and its line in known_hosts."""
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text + f"\n[server {name}]\naddress = {address}\nuser = ana\nkey = keys/id_example\n"
                             "card = card --dir /data/card-queue\nprojects = /data/work\n", encoding="utf-8")
    known_hosts = site.project / "known_hosts"
    known_hosts.write_text(known_hosts.read_text(encoding="utf-8") + f"{address} ssh-ed25519 AAAAsecond\n",
                           encoding="utf-8")


def test_says_a_whole_server_is_right_and_exits_0(site, capfd):
    assert server_settings("check") == 0
    assert capfd.readouterr() == (right(site.settings), "")


def test_a_server_with_the_four_aws_lines_is_said_to_have_them(site, capfd):
    for key, value in AWS_LINES:
        set_setting(site.settings, key, value)
    assert server_settings("check") == 0
    assert capfd.readouterr().out == right(site.settings, aws=True)


def test_checks_every_server_a_line_each_in_the_order_of_the_file(site, capfd):
    add_server(site, "abc")
    assert server_settings("check") == 0
    assert capfd.readouterr().out == right(site.settings) + right(site.settings, "abc")


def test_with_server_checks_only_the_one_named(site, capfd):
    add_server(site, "abc")
    lines = site.settings.read_text(encoding="utf-8").splitlines()
    site.settings.write_text("\n".join(line for line in lines if not line.startswith("projects = /")) +
                             "\nprojects = /data/work\n", encoding="utf-8")   # gex now has no projects line
    assert server_settings("check", "--server", "abc") == 0
    assert capfd.readouterr() == (right(site.settings, "abc"), "")


def test_refuses_a_server_with_no_projects_line_with_190(site, capfd):
    remove_setting(site.settings, "projects")
    assert server_settings("check") == 190
    assert capfd.readouterr() == ("", no_line("server-settings", site.settings, "projects"))


def test_refuses_a_server_with_no_card_line_with_190(site, capfd):
    remove_setting(site.settings, "card")
    assert server_settings("check") == 190
    assert capfd.readouterr() == ("", no_line("server-settings", site.settings, "card"))


def test_refuses_a_server_with_only_some_of_the_aws_lines_with_190(site, capfd):
    set_setting(site.settings, "aws_region", "eu-north-1")
    assert server_settings("check") == 190
    assert capfd.readouterr() == ("", (
        f"server-settings: {site.settings}: [server gex] has aws_region but no aws_instance: a server on AWS needs "
        "aws_instance, aws_region, aws_secret and hourly_cost\n"))


def test_with_the_second_server_wrong_the_first_is_not_said_to_be_right(site, capfd):
    add_server(site, "abc")
    lines = site.settings.read_text(encoding="utf-8").splitlines()
    site.settings.write_text("\n".join(line for line in lines if line != "projects = /data/work") + "\n",
                             encoding="utf-8")   # abc, the second, now has no projects line; gex is whole
    assert server_settings("check") == 190
    assert capfd.readouterr() == ("", no_line("server-settings", site.settings, "projects", server="abc"))


def test_refuses_a_server_not_in_the_settings_with_191(site, capfd):
    assert server_settings("check", "--server", "gpu") == 191
    assert capfd.readouterr() == ("", "server-settings: there is no server 'gpu' in the settings file: it has gex\n")


def test_refuses_a_server_not_in_known_hosts_with_191(site, capfd):
    known_hosts = site.project / "known_hosts"
    known_hosts.write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert server_settings("check") == 191
    assert capfd.readouterr() == ("", (
        f"server-settings: server gex (203.0.113.7) has no line in {known_hosts}: add its host key there first; "
        "server-settings never adds one\n"))


def test_refuses_a_key_that_cannot_be_read_with_192(site, capfd):
    key = site.project / "keys" / "id_example"
    key.unlink()
    assert server_settings("check") == 192
    assert capfd.readouterr() == ("", (
        f"server-settings: the key {key} for server gex cannot be read: check the path in the settings file\n"))


def test_refuses_a_missing_settings_file_with_190(site, capfd, tmp_path):
    assert server_settings("check", "--settings", str(tmp_path / "nowhere.conf")) == 190
    assert capfd.readouterr() == ("", (
        f"server-settings: there is no settings file {tmp_path / 'nowhere.conf'}: give --settings FILE, or set "
        "SERVER_TOOLS_SETTINGS to the file; to write one, see the README\n"))


def test_refuses_a_settings_file_that_names_no_server_with_190(site, capfd):
    site.settings.write_text("[project]\nlog = server log\nknown_hosts = known_hosts\n", encoding="utf-8")
    assert server_settings("check") == 190
    assert capfd.readouterr() == ("", f"server-settings: {site.settings} names no server\n")


def test_reads_the_file_given_with_settings_whatever_its_path_holds(site, capfd, tmp_path, monkeypatch):
    odd = tmp_path / ODD_FOLDER
    shutil.copytree(site.project, odd)
    monkeypatch.chdir(tmp_path)
    assert server_settings("check", "--settings", str(odd / "servers.conf")) == 0
    assert capfd.readouterr().out == right(odd / "servers.conf")


def test_reads_the_file_named_by_server_tools_settings_when_none_is_given(site, capfd, tmp_path, monkeypatch):
    odd = tmp_path / ODD_FOLDER
    shutil.copytree(site.project, odd)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SERVER_TOOLS_SETTINGS", str(odd / "servers.conf"))
    assert server_settings("check") == 0
    assert capfd.readouterr().out == right(odd / "servers.conf")


def test_contacts_no_server(site, capfd):
    assert server_settings("check") == 0
    remove_setting(site.settings, "projects")
    assert server_settings("check") == 190
    assert site.ssh_calls() == []


def test_writes_nothing_not_even_a_log(site, capfd):
    before = {path: path.read_bytes() for path in site.project.rglob("*") if path.is_file()}
    assert server_settings("check") == 0
    assert {path: path.read_bytes() for path in site.project.rglob("*") if path.is_file()} == before
    assert not (site.project / "server log").exists()


def test_help_names_check_its_flags_and_every_exit_code(capfd):
    assert server_settings("--help") == 0
    out = capfd.readouterr().out
    for words in ("check", "--settings", "--server"):
        assert words in out
    for code in ("  0 ", "  2 ", "  190 ", "  191 ", "  192 "):
        assert f"\n{code}" in out, f"--help does not name exit code {code.strip()}"


@pytest.mark.parametrize("args", [(), ("fix",), ("check", "--colour"), ("check", "extra")])
def test_bad_arguments_are_exit_2(site, capfd, args):
    assert server_settings(*args) == 2
    assert capfd.readouterr().out == ""


def test_runs_as_a_program_from_a_project_folder(site):
    done = subprocess.run([SERVER_SETTINGS, "check"], cwd=site.project, capture_output=True, text=True, check=False,
                          timeout=60)
    assert (done.returncode, done.stdout, done.stderr) == (0, right(site.settings), "")


def test_a_refusal_as_a_program_is_its_message_and_no_traceback(site):
    remove_setting(site.settings, "card")
    done = subprocess.run([SERVER_SETTINGS, "check"], cwd=site.project, capture_output=True, text=True, check=False,
                          timeout=60)
    assert (done.returncode, done.stdout, done.stderr) == (190, "", no_line("server-settings", site.settings, "card"))
