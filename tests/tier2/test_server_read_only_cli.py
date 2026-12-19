"""Tier 2: the flags of server-setup read-only (qiang's Request 13; PLAN.md, Settled 154), handed to serverreadonly, with no settings file read."""
import pytest

from servertools import serverbox, serverreadonly, serversetup


@pytest.fixture
def calls(site, monkeypatch):
    found = []
    for name in ("turn_on", "status", "turn_off"):
        monkeypatch.setattr(serverreadonly, name, lambda *args, name=name: found.append((name, *args)) or 245, raising=False)
    site.settings.unlink()
    return found


def read_only(*args):
    return serversetup.main(["read-only", *args])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_verb_is_handed_over_and_its_exit_code_comes_back(calls):
    assert [read_only("on", "--here"), read_only("on", "--here", "--network-open", "--dry-run", "--work-on-the-system-disk"), read_only("status", "--here"),
            read_only("off", "--here"), read_only("off", "--here", "--dry-run")] == [245] * 5
    assert calls == [("turn_on", False, False, False), ("turn_on", True, True, True), ("status",), ("turn_off", False), ("turn_off", True)]


@pytest.mark.parametrize("args, why", [
    (("on",), "read-only runs at the machine itself: add --here there"),
    (("status",), "read-only runs at the machine itself: add --here there"),
    (("status", "--here", "--dry-run"), "--dry-run is for read-only on and off"),
    (("off", "--here", "--network-open"), "--network-open is for read-only on"),
    (("status", "--here", "--network-open"), "--network-open is for read-only on"),
])
def test_what_does_not_go_together_is_refused(calls, capfd, args, why):
    assert read_only(*args) == 2
    assert capfd.readouterr() == ("", f"server-setup: {why}\n")
    assert calls == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["off", "status"])
def test_the_work_flag_is_for_read_only_on(calls, capfd, verb):
    assert read_only(verb, "--here", "--work-on-the-system-disk") == 2
    assert capfd.readouterr() == ("", "server-setup: --work-on-the-system-disk is for read-only on\n")
    assert calls == []


@pytest.mark.parametrize("flag", ["--server", "--settings"])
def test_a_server_or_settings_is_refused(calls, capfd, flag):
    assert serversetup.main([flag, "gex", "read-only", "status", "--here"]) == 2
    assert capfd.readouterr() == ("", "server-setup: --here is this machine: it takes no --server and no --settings\n")
    assert calls == []


def test_a_shortened_flag_is_refused(calls, capfd):
    assert read_only("on", "--here", "--network") == 2
    assert "unrecognized arguments: --network" in capfd.readouterr().err
    assert calls == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_help_says_the_verbs_and_their_exit_codes():
    assert ("server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]\nserver-setup read-only status --here\n"
            "server-setup read-only off --here [--dry-run]") in serverbox.USAGE
    assert ("  244  read-only on or off: refused: nothing was changed\n"
            "  245  read-only on or off: the change failed, and was taken back; or the real system disk is still open: restart\n"
            "  246  read-only status: the system disk is not read-only, now or at the next start, or the layer in memory is nearly full, or the read failed") in serverbox.EXIT_CODES
