"""Tier 2: the flags of server-setup service-account (Request 22; Settled 191 and 192), handed to serveraccount, with no settings file read."""
import pytest

from servertools import serveraccount, serversetup

FLAGS = ["--here", "--user", "miao", "--log-group", "miao-logs", "--login", "squirrel", "--card", "/opt/server-tools/current/card"]


@pytest.fixture
def calls(site, monkeypatch):
    found = []
    monkeypatch.setattr(serveraccount, "service_account", lambda *args: found.append(args) or 230)
    site.settings.unlink()
    return found


def account(*args):
    return serversetup.main(["service-account", *args])



def test_the_names_the_path_and_the_flag_are_handed_over_and_the_exit_code_comes_back(calls):
    assert [account(*FLAGS), account(*FLAGS, "--dry-run")] == [230, 230]
    assert calls == [("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", False),
                     ("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", True)]



def test_odd_characters_arrive_as_they_were_written(calls):
    assert account("--here", "--user", "a'b", "--log-group", "$(x)", "--login", "é\"q", "--card", "/opt/it's") == 230
    assert calls == [("a'b", "$(x)", "é\"q", "/opt/it's", False)]



def test_without_here_it_is_refused(calls, capfd):
    assert account(*FLAGS[1:]) == 2
    assert capfd.readouterr() == ("", "server-setup: service-account runs at the machine itself: add --here there\n")
    assert calls == []



@pytest.mark.parametrize("flags", [["--server", "gex"], ["--settings", "x.conf"]])
def test_a_server_or_settings_is_refused_with_here(calls, capfd, flags):
    assert serversetup.main([*flags, "service-account", *FLAGS]) == 2
    assert capfd.readouterr() == ("", "server-setup: --here is this machine: it takes no --server and no --settings\n")
    assert calls == []



@pytest.mark.parametrize("missing", ["--user", "--log-group", "--login", "--card"])
def test_each_name_and_the_path_must_be_given(calls, capfd, missing):
    at = FLAGS.index(missing)
    assert account(*FLAGS[:at], *FLAGS[at + 2:]) == 2
    assert f"the following arguments are required: {missing}" in capfd.readouterr().err
    assert calls == []



def test_a_shortened_flag_is_refused(calls, capfd):
    assert account(*FLAGS, "--dry") == 2
    assert "unrecognized arguments: --dry" in capfd.readouterr().err
    assert calls == []


def test_read_journal_is_handed_over_as_a_keyword_and_without_it_the_call_is_as_before(site, monkeypatch):
    found = []
    monkeypatch.setattr(serveraccount, "service_account", lambda *args, **kw: found.append((args, kw)) or 230)
    site.settings.unlink()
    assert [account(*FLAGS, "--read-journal"), account(*FLAGS)] == [230, 230]
    assert found == [(("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", False), {"read_journal": True}),
                     (("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", False), {})]


def test_any_command_is_handed_over_as_a_keyword_and_without_it_the_call_is_as_before(site, monkeypatch):
    found = []
    monkeypatch.setattr(serveraccount, "service_account", lambda *args, **kw: found.append((args, kw)) or 230)
    site.settings.unlink()
    assert [account(*FLAGS, "--any-command"), account(*FLAGS, "--read-journal", "--any-command"), account(*FLAGS)] == [230, 230, 230]
    args = ("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", False)
    assert found == [(args, {"any_command": True}), (args, {"read_journal": True, "any_command": True}), (args, {})]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_home_is_handed_over_as_a_keyword_and_without_it_the_call_is_as_before(site, monkeypatch):
    found = []
    monkeypatch.setattr(serveraccount, "service_account", lambda *args, **kw: found.append((args, kw)) or 230)
    site.settings.unlink()
    assert [account(*FLAGS, "--home", "/data/work/miao-home"), account(*FLAGS, "--read-journal", "--home", "/it's"), account(*FLAGS)] == [230, 230, 230]
    args = ("miao", "miao-logs", "squirrel", "/opt/server-tools/current/card", False)
    assert found == [(args, {"home": "/data/work/miao-home"}), (args, {"read_journal": True, "home": "/it's"}), (args, {})]


def test_home_needs_a_folder_and_a_shortened_flag_is_refused(calls, capfd):
    assert account(*FLAGS, "--home") == 2
    assert account(*FLAGS, "--hom", "/x") == 2
    assert calls == []
    assert "--home" in capfd.readouterr().err
