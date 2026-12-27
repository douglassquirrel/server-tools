"""Tier 2: `server-setup log on` under the read-only layer (PLAN.md, "server-setup log on: refused under the read-only layer"). After
`server-setup read-only on` and a restart the system disk is read-only under a layer in memory, so what log on writes would be gone at the next
start, and the command log with it. The log's read asks what `/` is, as first-boot's, driver install's and update's do; log on refuses (244)
before anything is looked at, asked or changed, once there is something it would change; so does log off, which the next start would undo. `log status` is as before.

The stand-in ssh answers each call in turn and keeps what each was sent (as in test_server_log_change.py)."""
import pytest
from test_server_log import COMPLETE, COMPLETE_LINES, FRESH, READ, Answers, said
from test_server_log_change import Dialog

from servertools import serverlog, serverplace, serversetup, typed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


LAYER = "@@layer@@ overlay\n"
REFUSED = ("server-setup: gex: log on: the system disk is read-only under a layer in memory: what log on writes now would be gone at the next "
           f"start, and the command log with it: at the machine, run {typed.there('server-setup', 'read-only', 'off', '--here')} and restart it first; nothing was changed\n")
REFUSED_OFF = ("server-setup: gex: log off: the system disk is read-only under a layer in memory: what log off takes away now would be back at the next start: "
               f"at the machine, run {typed.there('server-setup', 'read-only', 'off', '--here')} and restart it first; nothing was changed\n")
FOLDER = "/mnt/t7/it's $HOME/packages"


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    return Dialog(folder)


def log(site, *args):
    return serversetup.main(["--settings", str(site.settings), "log", *args])


# the read

def test_the_read_asks_what_the_system_disk_is_last_but_for_its_true():
    assert serverlog.READ.endswith(serverplace.LAYER_READ + "\ntrue\n")
    assert serverlog.READ.count("@@layer@@") == 1


def test_the_facts_say_layered_when_the_system_disk_is_under_its_layer():
    assert serverlog.read_log(COMPLETE + LAYER)["layered"] is True
    assert serverlog.read_log(LAYER + FRESH)["layered"] is True


@pytest.mark.parametrize("line", ["", "@@layer@@ ext4\n", "@@layer@@ \n", "@@layer@@ overlayfs\n", "@@layer@@ overlay and more\n"])
def test_the_facts_say_nothing_of_a_layer_otherwise(line):
    """A disk that is not under the layer, and an older read's answer: the facts are as they were."""
    assert serverlog.read_log(COMPLETE + line) == serverlog.read_log(COMPLETE)
    assert "layered" not in serverlog.read_log(COMPLETE + line)


# log on

@WAITING
@pytest.mark.parametrize("more", [(), ("--dry-run",), ("--packages", FOLDER), ("--packages", FOLDER, "--dry-run")])
def test_under_the_layer_log_on_is_refused_before_anything_is_looked_at_asked_or_changed(site, answers, dialog, capfd, more):
    answers.call(1, FRESH + LAYER)
    assert log(site, "on", *more) == 244
    assert capfd.readouterr() == ("", REFUSED)
    assert ([call[-1] for call in site.ssh_calls()], dialog.calls()) == (["sh -s"], [])
    assert answers.sent(1) == READ


def test_under_the_layer_a_log_already_complete_is_still_said_to_be(site, answers, dialog, capfd):
    """Nothing would be written, so there is nothing to refuse."""
    answers.call(1, COMPLETE + LAYER)
    assert log(site, "on") == 0
    assert capfd.readouterr() == (said("log on: already complete (9 of 9): nothing changed"), "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_on_a_system_disk_that_is_not_under_the_layer_log_on_goes_on(site, answers, dialog, capfd):
    answers.call(1, FRESH + "@@layer@@ ext4\n")
    assert log(site, "on", "--dry-run") == 0
    out, err = capfd.readouterr()
    assert (out.splitlines()[-1], err) == ("server-setup: gex: --dry-run: nothing was changed", "")


# the others are as before

def test_under_the_layer_log_status_says_what_is_there(site, answers, capfd):
    answers.call(1, COMPLETE + LAYER)
    assert log(site, "status") == 0
    assert capfd.readouterr() == (said(*COMPLETE_LINES, "log complete (9 of 9)"), "")


# log off

@WAITING
@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_under_the_layer_log_off_is_refused_too(site, answers, dialog, capfd, more):
    """It said "log off: done", and the next start undid it (gardener's reading of 7be9521, 27 December 2026, B3)."""
    answers.call(1, COMPLETE + LAYER)
    assert log(site, "off", *more) == 244
    assert capfd.readouterr() == ("", REFUSED_OFF)
    assert len(site.ssh_calls()) == 1


def test_under_the_layer_a_log_that_is_off_already_is_still_said_to_be(site, answers, dialog, capfd):
    answers.call(1, FRESH + LAYER)
    assert log(site, "off") == 0
    assert "log off: already off" in capfd.readouterr().out
