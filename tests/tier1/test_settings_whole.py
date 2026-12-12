"""Tier 1: the whole settings check, in servers.check_server (Miao task 50; film-director-tools' Request 08; Settled 88,
89; PLAN.md "The whole settings file checked at every start"). Every program but server-run refuses, before it contacts
the server, a server that lacks a line some step of server-tools needs: card, projects, and the AWS lines all or none."""
import os

import pytest

from servertools import servers

CARD = "card = /data/work/server-tools/current/card --dir /data/card-queue"
AWS = "aws_instance = i-0123456789abcdef0\naws_region = eu-north-1\naws_secret = aws-example\nhourly_cost = 6.94 EUR\n"


def settings_with(tmp_path, server_lines, name="gex"):
    folder = tmp_path / "project folder"
    (folder / "keys").mkdir(parents=True)
    (folder / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
    (folder / "known_hosts").write_text("203.0.113.7 ssh-ed25519 AAAAexample\n", encoding="utf-8")
    path = folder / "servers.conf"
    path.write_text("[project]\nlog = server log\nknown_hosts = known_hosts\n\n"
                    f"[server {name}]\naddress = 203.0.113.7\nuser = root\nkey = keys/id_example\n{server_lines}",
                    encoding="utf-8")
    return path


def check(path, name="gex", program="server-copy", **options):
    return servers.check_server(servers.read_settings(path, program), name, program, **options)


def refusal(path, name="gex", program="server-copy"):
    with pytest.raises(servers.ServerError) as caught:
        check(path, name, program)
    return caught.value.code, caught.value.message


def test_a_server_with_card_and_projects_is_taken(tmp_path):
    path = settings_with(tmp_path, f"{CARD}\nprojects = /data/work\n")
    assert check(path)["projects"] == "/data/work"


def test_a_server_with_all_four_aws_lines_is_taken(tmp_path):
    path = settings_with(tmp_path, f"{CARD}\nprojects = /data/work\n{AWS}")
    assert check(path)["aws_region"] == "eu-north-1"


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_refuses_a_server_with_no_projects_line_naming_the_file_and_the_line(tmp_path):
    path = settings_with(tmp_path, f"{CARD}\n")
    assert refusal(path) == (120, (f"server-copy: {path}: [server gex] has no projects line: add one, such as "
                                  "projects = /data/work (every step of server-tools needs it)"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_refuses_a_server_with_no_card_line_naming_the_file_and_the_line(tmp_path):
    path = settings_with(tmp_path, "projects = /data/work\n")
    assert refusal(path, program="aws-server") == (
        120, (f"aws-server: {path}: [server gex] has no card line: add one, such as card = "
             "/data/work/server-tools/current/card --dir /data/card-queue (every step of server-tools needs it)"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_with_both_missing_the_card_line_is_named_first(tmp_path):
    path = settings_with(tmp_path, "")
    assert "has no card line" in refusal(path)[1]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
@pytest.mark.parametrize(("present", "missing"), [
    ("aws_instance", "aws_region"), ("aws_region", "aws_instance"), ("hourly_cost", "aws_instance")])
def test_refuses_a_server_with_some_aws_lines_but_not_all(tmp_path, present, missing):
    line = next(line for line in AWS.splitlines() if line.startswith(present))
    path = settings_with(tmp_path, f"{CARD}\nprojects = /data/work\n{line}\n", name="aws")
    assert refusal(path, name="aws") == (
        120, (f"server-copy: {path}: [server aws] has {present} but no {missing}: a server on AWS needs aws_instance, "
             "aws_region, aws_secret and hourly_cost"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_a_missing_line_is_found_before_known_hosts_is_read(tmp_path):
    path = settings_with(tmp_path, f"{CARD}\n")
    (path.parent / "known_hosts").write_text("", encoding="utf-8")
    assert refusal(path)[0] == 120


def test_a_server_not_in_the_file_is_still_refused_first(tmp_path):
    path = settings_with(tmp_path, "")
    assert refusal(path, name="gpu")[0] == 121


def test_server_run_checks_only_the_lines_it_uses(tmp_path):
    path = settings_with(tmp_path, "")
    assert check(path, program="server-run")["card"] is None


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_need_all_false_checks_only_address_user_key_and_known_hosts(tmp_path):
    path = settings_with(tmp_path, "")
    assert check(path, need_all=False)["projects"] is None


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_missing_lines_says_each_line_missing_in_turn(tmp_path):
    path = settings_with(tmp_path, "aws_instance = i-0123456789abcdef0\n", name="aws")
    server = servers.read_settings(path, "aws-server")["servers"]["aws"]
    assert servers.missing_lines(server) == ["card", "projects", "aws_region", "aws_secret", "hourly_cost"]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 50)")
def test_missing_lines_of_a_whole_server_is_empty(tmp_path):
    path = settings_with(tmp_path, f"{CARD}\nprojects = /data/work\n")
    assert servers.missing_lines(servers.read_settings(path, "server-card")["servers"]["gex"]) == []
