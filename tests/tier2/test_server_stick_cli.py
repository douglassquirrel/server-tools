"""Tier 2: the flags of server-setup stick (question 97; PLAN.md, Settled 152): handed to serverstick, with no settings file read."""
import pytest

from servertools import serverbox, serversetup, serverstick

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

NOW = 1_800_000_000.0


@pytest.fixture
def calls(site, monkeypatch):
    """What serverstick was asked; no settings file to be found."""
    found = []
    monkeypatch.setattr(serverstick, "fill", lambda *args: found.append(("fill", *args)) or 0, raising=False)
    monkeypatch.setattr(serverstick, "check", lambda *args: found.append(("check", *args)) or 243, raising=False)
    site.settings.unlink()
    return found


def stick(*args):
    return serversetup.main(["stick", *args], now=lambda: NOW)


def test_fill_is_handed_over_with_every_flag(calls):
    assert stick("fill", "--to", "/Volumes/x", "--expect", "e.conf", "--programs", "debs", "--commit", "v1", "--dry-run") == 0
    assert calls == [("fill", "/Volumes/x", "e.conf", "debs", "v1", True, NOW)]


def test_fill_needs_no_more_than_the_drive(calls):
    assert stick("fill", "--to", "/Volumes/x") == 0
    assert calls == [("fill", "/Volumes/x", None, None, None, False, NOW)]


def test_check_is_handed_over_and_its_exit_code_comes_back(calls):
    assert stick("check", "--to", "/mnt/t7") == 243
    assert calls == [("check", "/mnt/t7")]


@pytest.mark.parametrize("flag, value", [("--expect", "e"), ("--programs", "d"), ("--commit", "v1"), ("--dry-run", None)])
def test_fills_flags_are_refused_with_check(calls, capfd, flag, value):
    assert stick("check", "--to", "/mnt/t7", flag, *([value] if value else [])) == 2
    assert capfd.readouterr() == ("", f"server-setup: {flag} is for stick fill\n")
    assert calls == []


@pytest.mark.parametrize("flag", ["--server", "--settings"])
def test_a_server_or_settings_is_refused(calls, capfd, flag):
    assert serversetup.main([flag, "gex", "stick", "check", "--to", "/mnt/t7"], now=lambda: NOW) == 2
    assert capfd.readouterr() == ("", "server-setup: stick works on a drive at this machine: it takes no --server and no --settings\n")
    assert calls == []


def test_the_drive_must_be_named(calls, capfd):
    with pytest.raises(SystemExit) as stopped:
        stick("fill")
    assert stopped.value.code == 2
    assert "the following arguments are required: --to" in capfd.readouterr().err


def test_a_shortened_flag_is_refused(calls, capfd):
    with pytest.raises(SystemExit) as stopped:
        stick("fill", "--to", "/Volumes/x", "--dry")
    assert stopped.value.code == 2
    assert "unrecognized arguments: --dry" in capfd.readouterr().err


def test_the_help_says_the_verb_and_its_exit_codes():
    assert ("server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]\n"
            "server-setup stick check --to FOLDER") in serverbox.USAGE
    assert ("  242  stick fill: refused, or the drive cannot be written: what was there is as it was\n"
            "  243  stick check: the files are not as listed, or the list cannot be read") in serverbox.EXIT_CODES
