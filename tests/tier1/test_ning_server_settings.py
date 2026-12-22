"""Tier 1: a server's Nebius lines in the shared settings file, read by servers.py (PLAN.md "ning-server", item 1)."""
import pytest

from servertools import servers

NEBIUS = """\
[project]
log = server log
known_hosts = known_hosts

[server ning]
address = 203.0.113.20
user = squirrel
key = keys/id_example
nebius_instance = computeinstance-e00testning0001
nebius_project = project-e00testproject01
nebius_secret = ning-example
hourly_cost = 1.80 USD
card = /data/work/server-tools/current/card --dir /data/card-queue
projects = /data/work
"""


def settings(tmp_path, text=NEBIUS, program="ning-server"):
    path = tmp_path / "servers.conf"
    path.write_text(text, encoding="utf-8")
    return servers.read_settings(path, program)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_shared_reader_takes_the_nebius_lines(tmp_path):
    server = settings(tmp_path)["servers"]["ning"]
    assert {key: server[key] for key in ("nebius_instance", "nebius_project", "nebius_secret", "hourly_cost")} == {
        "nebius_instance": "computeinstance-e00testning0001", "nebius_project": "project-e00testproject01",
        "nebius_secret": "ning-example", "hourly_cost": "1.80 USD"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("program", ["server-run", "server-copy", "server-card", "ning-server"])
def test_a_whole_nebius_server_is_whole_for_every_command(tmp_path, program):
    read = settings(tmp_path, program=program)
    servers.check_whole(read, "ning", program, read["servers"]["ning"])   # raises nothing


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_aws_lines_are_still_none_on_a_nebius_server_and_the_reverse(tmp_path):
    text = NEBIUS + ("\n[server aws]\naddress = 203.0.113.7\nuser = root\nkey = keys/id_example\n"
                     "aws_instance = i-0123456789abcdef0\naws_region = eu-north-1\naws_secret = aws-example\n"
                     "hourly_cost = 6.94 EUR\ncard = /c\nprojects = /data/work\n")
    read = settings(tmp_path, text)
    assert [read["servers"]["ning"][key] for key in ("aws_instance", "aws_region", "aws_secret")] == [None] * 3
    assert [read["servers"]["aws"][key] for key in ("nebius_instance", "nebius_project", "nebius_secret")] == [None] * 3
    servers.check_whole(read, "aws", "vmiao-server", read["servers"]["aws"])   # still whole


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("dropped, first", [
    ("nebius_project", "nebius_project"), ("nebius_secret", "nebius_secret"), ("hourly_cost", "hourly_cost")])
def test_a_partial_set_of_nebius_lines_is_refused(tmp_path, dropped, first):
    text = "".join(line for line in NEBIUS.splitlines(keepends=True) if not line.startswith(dropped))
    read = settings(tmp_path, text)
    with pytest.raises(servers.ServerError) as caught:
        servers.check_whole(read, "ning", "ning-server", read["servers"]["ning"])
    assert (caught.value.code, str(caught.value)) == (120, (
        f"ning-server: {tmp_path / 'servers.conf'}: [server ning] has nebius_instance but no {first}: a server on "
        "Nebius needs nebius_instance, nebius_project, nebius_secret and hourly_cost"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_both_on_aws_and_on_nebius_is_refused(tmp_path):
    text = NEBIUS.replace("hourly_cost", "aws_instance = i-0123456789abcdef0\naws_region = eu-north-1\n"
                                         "aws_secret = aws-example\nhourly_cost")
    read = settings(tmp_path, text)
    with pytest.raises(servers.ServerError) as caught:
        servers.check_whole(read, "ning", "ning-server", read["servers"]["ning"])
    assert (caught.value.code, str(caught.value)) == (120, (
        f"ning-server: {tmp_path / 'servers.conf'}: [server ning] has both aws_ and nebius_ lines: a server is on "
        "AWS (vmiao-server) or on Nebius (ning-server), not both"))
