"""Tier 1: after-job's settings file, the server check (L1), the ssh line and the quoting."""
import shlex
import unicodedata

import pytest

from servertools import afterjob

GOOD = """\
[project]
log = server log
known_hosts = known_hosts

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example
card = /srv/card/card --dir '/srv/card queue'
stop = secrets run aws -- python3 tools/stop.py stop
state = python3 tools/stop.py state
projects = /srv/work

[server desk]
address = desk.example.test
user = ana
key = ~/keys/desk key
port = 2222
card = /srv/card/card --dir /srv/queue
projects = /srv/work
"""


def write_files(tmp_path, text=GOOD, known_hosts="203.0.113.7 ssh-ed25519 AAAAexample\n"):
    folder = tmp_path / "project folder"
    (folder / "keys").mkdir(parents=True)
    (folder / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
    if known_hosts is not None:
        (folder / "known_hosts").write_text(known_hosts, encoding="utf-8")
    path = folder / "servers.conf"
    path.write_text(text, encoding="utf-8")
    return path


def refusal(call):
    with pytest.raises(afterjob.AfterJobError) as caught:
        call()
    return caught.value.code, caught.value.message




def test_reads_the_project_and_each_server_with_paths_from_the_settings_folder(tmp_path):
    path = write_files(tmp_path)
    settings = afterjob.read_settings(path)
    folder = path.parent
    assert settings["log"] == folder / "server log"
    assert settings["known_hosts"] == folder / "known_hosts"
    assert settings["servers"]["gex"] == {
        "address": "203.0.113.7", "user": "root", "key": folder / "keys" / "id_example", "port": 22,
        "card": ["/srv/card/card", "--dir", "/srv/card queue"],
        "stop": ["secrets", "run", "aws", "--", "python3", "tools/stop.py", "stop"],
        "state": ["python3", "tools/stop.py", "state"], "processes": None, "llama_swap": None,
        "aws_instance": None, "aws_region": None, "aws_secret": None, "hourly_cost": None,
        "projects": "/srv/work",
    }
    desk = settings["servers"]["desk"]
    assert (desk["port"], desk["card"], desk["stop"]) == (2222, ["/srv/card/card", "--dir", "/srv/queue"], None)
    assert str(desk["key"]).startswith(str(afterjob.Path.home()))


def test_refuses_a_settings_file_that_does_not_exist(tmp_path):
    missing = tmp_path / "servers.conf"
    assert refusal(lambda: afterjob.read_settings(missing)) == (
        120, (f"after-job: there is no settings file {missing}: give --settings FILE, or set SERVER_TOOLS_SETTINGS "
             "to the file; to write one, see the README"))


def test_refuses_a_settings_file_that_is_not_settings(tmp_path):
    path = write_files(tmp_path, "address = 1.2.3.4\n")
    code, message = refusal(lambda: afterjob.read_settings(path))
    assert code == 120
    assert message.startswith(f"after-job: {path} cannot be read as settings: ")


@pytest.mark.parametrize("change, message", [
    pytest.param(("[server gex]", "[servers gex]"),
                 "unknown section [servers gex]: the sections are [project] and [server NAME]",
                 ),
    (("known_hosts = known_hosts\n", ""), "[project] needs log and known_hosts"),
    (("log = server log\n", "log = server log\ncolour = red\n"),
     "[project] has an unknown key 'colour': it has log and known_hosts"),
    pytest.param(("user = root\n", ""), (
        "[server gex] needs address, user and key, and may have port, card, stop, state, processes, llama_swap, "
        "aws_instance, aws_region, aws_secret, nebius_instance, nebius_project, nebius_secret, hourly_cost and projects"), marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    pytest.param(("user = root\n", "user = root\nhost = x\n"), (
        "[server gex] has an unknown key 'host': a server may have address, user, key, port, card, stop, state, "
        "processes, llama_swap, aws_instance, aws_region, aws_secret, nebius_instance, nebius_project, nebius_secret, hourly_cost and projects"), marks=pytest.mark.xfail(strict=True, reason="waiting for the code")),
    (("[server gex]", "[server -gex]"),
     "[server -gex]: a name is letters, digits, '.', '_' and '-', beginning with a letter or digit"),
    (("203.0.113.7", "-oProxyCommand=x"),
     ("[server gex] address '-oProxyCommand=x': an address is letters, digits, '.', ':' and '-', "
     "beginning with a letter or digit")),
    (("user = root", "user = -l"),
     ("[server gex] user '-l': a user is letters, digits, '.', '_' and '-', beginning with a "
     "letter or '_'")),
    (("port = 2222", "port = 70000"), "[server desk] port '70000': a port is a number, 1 to 65535"),
    (("key = keys/id_example", "key = keys/%h"),
     "[server gex] key 'keys/%h': a path may not have %, \" or a control character in it"),
    (("log = server log", "log ="), "[project] log is empty: write a path after it"),
    (("key = keys/id_example", "key = "), "[server gex] key is empty: write a path after it"),
    (("state = python3 tools/stop.py state", "state = python3 'unclosed"),
     "[server gex] state: \"python3 'unclosed\" cannot be split into words: No closing quotation"),
])
def test_refuses_a_wrong_settings_file_naming_what_is_wrong(tmp_path, change, message):
    path = write_files(tmp_path, GOOD.replace(*change))
    assert refusal(lambda: afterjob.read_settings(path)) == (120, f"after-job: {path}: {message}")


def test_refuses_a_server_not_in_the_settings_naming_those_that_are(tmp_path):
    settings = afterjob.read_settings(write_files(tmp_path))
    assert refusal(lambda: afterjob.check_server(settings, "gpu")) == (
        121, "after-job: there is no server 'gpu' in the settings file: it has desk, gex")


def test_accepts_a_server_with_its_line_in_known_hosts(tmp_path):
    settings = afterjob.read_settings(write_files(
        tmp_path, known_hosts="# a comment\nother,203.0.113.7 ssh-ed25519 AAAA\n"))
    assert afterjob.check_server(settings, "gex")["address"] == "203.0.113.7"


@pytest.mark.parametrize("known_hosts", [
    "203.0.113.70 ssh-ed25519 AAAA\n", "# 203.0.113.7 ssh-ed25519 AAAA\n",
    "|1|hashed= ssh-ed25519 AAAA\n", "@revoked 203.0.113.7 ssh-ed25519 AAAA\n", "",
])
def test_refuses_a_server_with_no_line_of_its_own_in_known_hosts(tmp_path, known_hosts):
    path = write_files(tmp_path, known_hosts=known_hosts)
    settings = afterjob.read_settings(path)
    assert refusal(lambda: afterjob.check_server(settings, "gex")) == (
        121, (f"after-job: server gex (203.0.113.7) has no line in {path.parent / 'known_hosts'}: "
             "add its host key there first; after-job never adds one"))


def test_a_server_on_another_port_needs_its_bracketed_line(tmp_path):
    text = GOOD.replace("key = ~/keys/desk key", "key = keys/id_example")
    path = write_files(tmp_path, text, known_hosts="desk.example.test ssh-ed25519 AAAA\n")
    settings = afterjob.read_settings(path)
    assert refusal(lambda: afterjob.check_server(settings, "desk"))[0] == 121
    (path.parent / "known_hosts").write_text("[desk.example.test]:2222 ssh-ed25519 AAAA\n",
                                             encoding="utf-8")
    assert afterjob.check_server(settings, "desk")["port"] == 2222


def test_refuses_a_server_when_known_hosts_cannot_be_read_saying_so(tmp_path):
    path = write_files(tmp_path, known_hosts=None)
    settings = afterjob.read_settings(path)
    code, message = refusal(lambda: afterjob.check_server(settings, "gex"))
    assert code == 121
    assert message.startswith(f"after-job: {path.parent / 'known_hosts'} cannot be read (")


def test_refuses_a_server_whose_key_cannot_be_read(tmp_path):
    path = write_files(tmp_path)
    (path.parent / "keys" / "id_example").unlink()
    settings = afterjob.read_settings(path)
    assert refusal(lambda: afterjob.check_server(settings, "gex")) == (
        122, (f"after-job: the key {path.parent / 'keys' / 'id_example'} for server gex cannot be "
             "read: check the path in the settings file"))


def test_starts_ssh_exactly_as_the_task_gives_it_with_a_connect_timeout(tmp_path):
    path = write_files(tmp_path)
    settings = afterjob.read_settings(path)
    server = afterjob.check_server(settings, "gex")
    folder = path.parent
    assert afterjob.ssh_argv(settings, server, "who") == [
        "ssh", "-F", "/dev/null", "-i", str(folder / "keys" / "id_example"),
        "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", f'UserKnownHostsFile="{folder / "known_hosts"}"', "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=6", "-o", "ConnectTimeout=30",
        "-p", "22", "-T", "--", "root@203.0.113.7", "who",
    ]


def test_quotes_each_part_of_a_command_for_the_servers_shell():
    nfd = unicodedata.normalize("NFD", "Zoë")
    parts = ["tail", "-n", "5", "it's \"quoted\"", "back\\slash", "new\nline", "$HOME `id`",
             "</script>", "Zoë", nfd, "a b", "", ";rm -rf ~"]
    assert shlex.split(afterjob.remote(parts)) == parts


def test_refuses_a_settings_file_with_no_project_section(tmp_path):
    path = write_files(tmp_path, GOOD.replace("[project]\nlog = server log\nknown_hosts = known_hosts\n",
                                              ""))
    assert refusal(lambda: afterjob.read_settings(path)) == (
        120, f"after-job: {path}: [project] needs log and known_hosts")


def test_a_server_may_name_the_command_that_lists_the_processes_using_the_card(tmp_path):
    text = GOOD.replace("state = python3 tools/stop.py state\n",
                        "state = python3 tools/stop.py state\n"
                        "processes = nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader\n")
    settings = afterjob.read_settings(write_files(tmp_path, text))
    assert settings["servers"]["gex"]["processes"] == [
        "nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"]
    assert settings["servers"]["desk"]["processes"] is None
