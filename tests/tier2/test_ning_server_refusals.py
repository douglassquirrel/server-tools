"""Tier 2: what ning-server refuses before it asks Nebius anything (PLAN.md "ning-server", items 1, 2, 3 and 8)."""
import pytest
from conftest import set_setting

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


@XFAIL
@pytest.mark.parametrize("args", [["--serv", "ning", "state"], ["state", "--js"], ["start", "--dry"],
                                  ["stop", "--unatt"], ["let-me-in", "--kee", "198.51.100.0/24"]])
def test_a_shortened_flag_is_refused(ning_site, clock, capfd, args):
    assert ning(clock, *args) == 2
    assert ning_site.calls("nebius") == []


@XFAIL
def test_help_names_every_verb_and_the_exit_codes(clock, capfd):
    assert ning(clock, "--help") == 0
    out = capfd.readouterr().out
    for words in ("state", "start", "stop", "allow-stop", "firewall", "let-me-in", "secrets run SET -- ning-server",
                  "170", "175", "183"):
        assert words in out
    assert "stop-after" not in out


@XFAIL
@pytest.mark.parametrize("line, words", [
    ("nebius_instance = i-0123456789abcdef0", ("nebius_instance 'i-0123456789abcdef0' is not an instance id: it is "
                                               "computeinstance- and lower-case letters and digits, such as "
                                               "computeinstance-e05vmfpsxjxcphzxbm")),
    ("nebius_instance = --id", "nebius_instance '--id' is not an instance id"),
    ("nebius_project = project e00", ("nebius_project 'project e00' is not a project id: it is project- and "
                                      "lower-case letters and digits")),
    ("nebius_secret = ../secrets", "nebius_secret '../secrets' is not a secret set's name"),
    ("hourly_cost = 1,80 USD", "hourly_cost '1,80 USD' is not a cost: write a number and a currency, such as 1.80 USD"),
])
def test_refuses_a_nebius_line_not_in_its_form(ning_site, clock, capfd, line, words):
    key, value = line.split(" = ")
    set_setting(ning_site.settings, key, value)
    assert ning(clock, "state") == 170
    assert words in capfd.readouterr().err
    assert ning_site.calls("nebius") == []


@XFAIL
def test_refuses_a_server_on_aws_and_names_vmiao_server(ning_site, clock, capfd):
    ning_site.settings.write_text(ning_site.settings.read_text().replace(
        "nebius_instance = computeinstance-e00testning0001\nnebius_project = project-e00testproject01\n"
        "nebius_secret = ning-example\n",
        "aws_instance = i-0123456789abcdef0\naws_region = eu-north-1\naws_secret = aws-example\n"), encoding="utf-8")
    assert ning(clock, "state") == 170
    assert capfd.readouterr().err == (
        f"ning-server: {ning_site.settings}: [server ning] is on AWS (its aws_instance line), not on Nebius: "
        "vmiao-server is the command for it\n")
    assert ning_site.calls("nebius") == []


@XFAIL
def test_refuses_a_server_whose_address_has_no_known_host_key(ning_site, clock, capfd):
    ning_site.known_hosts.write_text("# nothing yet\n", encoding="utf-8")
    assert ning(clock, "state") == 171
    assert capfd.readouterr().err == (
        f"ning-server: server ning (203.0.113.20) has no line in {ning_site.known_hosts}: add its host key there "
        "first; ning-server never adds one\n")
    assert ning_site.calls("nebius") == []


@XFAIL
@pytest.mark.parametrize("variable", ["NEBIUS_SERVICE_ACCOUNT_ID", "NEBIUS_PUBLIC_KEY_ID", "NEBIUS_PRIVATE_KEY"])
def test_refuses_without_each_of_the_keys_values(ning_site, clock, capfd, monkeypatch, variable):
    monkeypatch.delenv(variable)
    assert ning(clock, "state") == 172
    assert capfd.readouterr().err == (
        f"ning-server: {variable} is not set: run ning-server through its secret set, as  secrets run ning-example -- "
        "ning-server state\n")
    assert ning_site.calls("nebius") == []


@XFAIL
def test_says_how_to_install_nebius_when_it_is_not_there(ning_site, clock, capfd, monkeypatch, tmp_path):
    empty = tmp_path / "no programs"
    empty.mkdir()
    monkeypatch.setenv("PATH", f"{empty}:/bin")
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err == (
        "ning-server: Nebius's command-line tool, nebius, is not installed: install it with  brew install --cask "
        "nebius\n")
