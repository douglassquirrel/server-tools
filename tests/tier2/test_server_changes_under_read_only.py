"""Tier 2: update, driver install and first-boot are refused while the server's system disk is read-only under its layer in memory (server-setup read-only on; qiang's question
of 20 December 2026; PLAN.md, Settled 179): what they install would be gone at the next start, but a new kernel would stay on /boot, which is a partition of its own."""
import pytest
import test_server_driver
import test_server_update
from test_server_driver import HOLD_ON, Dialog
from test_server_first_boot import facts
from test_server_log import Answers

from servertools import serverdriver, serverfirstboot, serversetup, typed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


LAYER, PLAIN = "@@layer@@ overlay\n", "@@layer@@ ext4\n"
WHY = ("the system disk is read-only under a layer in memory: what is installed now is gone at the next start, but a new kernel stays on /boot without its modules: at the "
       f"machine, run {typed.there('server-setup', 'read-only', 'off', '--here')} and restart it first; nothing was changed")
UPDATE, DRIVER, FIRST = test_server_update.BEFORE, test_server_driver.read_answer(), facts()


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


def setup(*args):
    return serversetup.main(list(args))


@WAITING
@pytest.mark.parametrize("verb, answer", [(("update",), UPDATE), (("driver", "install"), DRIVER), (("first-boot",), FIRST)])
@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_it_is_refused_before_anything_is_asked_or_changed(site, answers, dialog, capfd, verb, answer, flags):
    answers.call(1, LAYER + answer)
    assert setup(*verb, *flags) == 244
    assert capfd.readouterr() == ("", f"server-setup: gex: {' '.join(verb)}: {WHY}\n")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_the_read_only_disk_is_said_before_the_hold(site, answers, dialog, capfd):
    answers.call(1, LAYER + test_server_driver.read_answer(hold=HOLD_ON))
    assert setup("driver", "install") == 244
    assert "the hold is on" not in capfd.readouterr().err


def test_on_a_plain_disk_each_goes_on_and_driver_list_works_under_the_layer(site, answers, dialog, capfd):
    for verb, answer in ((("update", "--dry-run"), PLAIN + UPDATE), (("driver", "install", "--dry-run"), PLAIN + DRIVER), (("first-boot", "--dry-run"), PLAIN + FIRST),
                         (("driver", "list"), LAYER + DRIVER)):
        answers.call(len(site.ssh_calls()) + 1, answer)
        assert setup(*verb) == 0
    assert capfd.readouterr().err == ""
    assert "@@layer@@" in serverdriver.READ and "@@layer@@" in serverfirstboot.READ


def test_the_help_says_the_exit_code():
    # the whole line: test_server_setup_help_codes.py
    assert "\n  244  read-only on or off: refused: nothing was changed; update, driver install" in serversetup.EXIT_CODES
