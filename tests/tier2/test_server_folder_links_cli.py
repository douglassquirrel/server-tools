"""Tier 2: the flags of server-setup folder-links (open question 109; Settled 159), handed to serverfolderlinks, with no settings file read."""
import pytest

from servertools import serverbox, serverfolderlinks, serversetup

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

HF, QUEUE = "/data/hf=/data/work/hf", "/data/card-queue=/data/work/card-queue"


@pytest.fixture
def calls(site, monkeypatch):
    found = []
    monkeypatch.setattr(serverfolderlinks, "folder_links", lambda *args: found.append(args) or 248, raising=False)
    site.settings.unlink()
    return found


def folder_links(*args):
    return serversetup.main(["folder-links", *args])


def test_the_pairs_and_the_flags_are_handed_over_and_the_exit_code_comes_back(calls):
    assert [folder_links("--here", HF), folder_links("--here", HF, QUEUE, "--dry-run", "--work-on-the-system-disk")] == [248, 248]
    assert calls == [([HF], False, False), ([HF, QUEUE], True, True)]


def test_a_pair_with_odd_characters_arrives_as_it_was_written(calls):
    odd = "/data/h f=/data/work/it's $HOME \"q\" é"
    assert folder_links("--here", odd) == 248
    assert calls == [([odd], False, False)]


def test_without_here_it_is_refused(calls, capfd):
    assert folder_links(HF) == 2
    assert capfd.readouterr() == ("", "server-setup: folder-links runs at the machine itself: add --here there\n")
    assert calls == []


@pytest.mark.parametrize("flags", [["--server", "gex"], ["--settings", "x.conf"]])
def test_a_server_or_settings_is_refused_with_here(calls, capfd, flags):
    assert serversetup.main([*flags, "folder-links", "--here", HF]) == 2
    assert capfd.readouterr() == ("", "server-setup: --here is this machine: it takes no --server and no --settings\n")
    assert calls == []


def test_no_pair_is_refused(calls, capfd):
    assert folder_links("--here") == 2
    assert "the following arguments are required: pairs" in capfd.readouterr().err
    assert calls == []


@pytest.mark.parametrize("flag", ["--dry", "--work-on", "--work-on-the-system"])
def test_a_shortened_flag_is_refused(calls, capfd, flag):
    assert folder_links("--here", HF, flag) == 2
    assert "unrecognized arguments" in capfd.readouterr().err
    assert calls == []


def test_the_help_says_the_verb_and_its_exit_codes():
    assert "server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]" in serverbox.USAGE
    assert ("  247  folder-links: refused: nothing was changed\n"
            "  248  folder-links: a folder or a link could not be made, as it says") in serverbox.EXIT_CODES
