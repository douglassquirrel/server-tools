"""Tier 2: every call of ssh that server-setup makes: what the server says may be no text, and ssh itself may not start. Words, never a
traceback, and after a change the words say what was made. (The command log's calls: test_server_log_change.py.) The stand-in ssh answers each
call in turn from a folder (AFTER_TEST_SSH_ANSWERS); ssh_starts lets it start for the first so many calls only."""
import subprocess

import pytest
import test_server_driver
import test_server_first_boot
import test_server_hold
import test_server_update
from conftest import SSH_CANNOT
from test_server_driver import Dialog
from test_server_log import Answers, said

from servertools import servers, serversetup, serverupdate

# each verb's first call, as (its words, what it is called in a message)
VERBS = [(("inspect",), "inspect"), (("check",), "check"), (("baseline", "--out", "records"), "baseline"),
         (("hold", "status"), "hold status"), (("hold", "on"), "hold on"), (("hold", "off"), "hold off"),
         (("driver", "list"), "driver list"), (("driver", "install"), "driver install"),
         (("driver", "install", "--packages", "/data/work/packages"), "driver install"), (("update",), "update"),
         (("block", "status"), "block status"), (("block", "on"), "block on"), (("block", "keep"), "block keep"), (("block", "off"), "block off"),
         (("block", "report"), "block report"), (("names", "start"), "names start"), (("names", "stop"), "names stop"),
         (("names", "report"), "names report"), (("memlog", "start"), "memlog start"), (("memlog", "stop"), "memlog stop"),
         (("memlog", "report"), "memlog report"), (("freeze", "--out", "records"), "freeze"), (("first-boot",), "first-boot"), (("accept",), "accept"),
         (("network", "status"), "network status"), (("network", "open", "--days", "3"), "network open")]


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def approve(tmp_path, monkeypatch):
    """The dialog's answer: the button that is named."""
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    dialog = Dialog(folder)
    return lambda button: dialog.answer(f"button returned:{button}, gave up:false\n")


def setup(*words):
    return serversetup.main(list(words), now=lambda: 1_800_000_000.0)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("words, called", VERBS)
def test_a_first_call_whose_ssh_cannot_be_started_is_203_and_changed_nothing(site, answers, capfd, ssh_starts, words, called):
    ssh_starts(0)
    assert setup(*words) == 203
    assert capfd.readouterr() == ("", said(f"{called}: {SSH_CANNOT}: nothing was changed on the server"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("words, first, button", [
    (("hold", "on"), test_server_hold.PARTLY, None), (("hold", "off"), test_server_hold.COMPLETE, None),
    (("driver", "install"), test_server_driver.read_answer(**test_server_driver.FRESH), "Install"),
    (("update",), test_server_update.BEFORE, "Update"), (("block", "on"), "@@on@@ no\n", "Block"),
    (("first-boot",), test_server_first_boot.facts(), "Set up")])
def test_a_change_whose_ssh_cannot_be_started_was_not_made(site, answers, approve, capfd, ssh_starts, words, first, button):
    approve(button)
    answers.call(1, first)
    ssh_starts(1)
    assert setup(*words) == 203
    assert capfd.readouterr().err == said(f"{' '.join(words)}: {SSH_CANNOT}: nothing was changed on the server")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("words, called", VERBS)
def test_a_first_answer_that_is_no_text_is_told_as_any_other(site, answers, capfd, words, called):
    said_of = []
    for byte in (b"?", b"\xe9"):
        (answers.folder / "count").unlink(missing_ok=True)
        answers.call(1, code=3)
        (answers.folder / "1").write_bytes(b"caf" + byte + b"\n")
        (answers.folder / "1.err").write_bytes(b"caf" + byte + b": refused\n")
        code = setup(*words)
        out, err = capfd.readouterr()
        said_of.append((code, out.replace("caf\ufffd", "caf?"), err.replace("caf\ufffd", "caf?")))
    assert said_of[0] == said_of[1]
    assert said_of[0][0] != 0


# after a change, what was made is said with it

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_hold_that_cannot_be_read_again_was_made(site, answers, capfd, ssh_starts):
    answers.call(1, test_server_hold.PARTLY)
    ssh_starts(2)
    assert setup("hold", "on") == 203
    assert capfd.readouterr().err == said(f"hold on: the change was made, but {SSH_CANNOT}, so it could not be read again; see server-setup hold status")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("action, first", [("on", "PARTLY"), ("off", "COMPLETE")])
def test_a_hold_that_failed_and_cannot_be_read_again_may_be_half_changed(site, answers, capfd, ssh_starts, action, first):
    answers.call(1, getattr(test_server_hold, first))
    answers.call(2, err="E: Could not get lock\n", code=100)
    ssh_starts(2)
    assert setup("hold", action) == 203
    assert capfd.readouterr().err == said(
        f"hold {action}: the change failed on the server (exit 100): E: Could not get lock",
        f"hold {action}: some of it may have been made, but {SSH_CANNOT}, so it could not be read again; see server-setup hold status")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_driver_that_cannot_be_read_again_was_installed(site, answers, approve, capfd, ssh_starts):
    approve("Install")
    answers.call(1, test_server_driver.read_answer(**test_server_driver.FRESH))
    ssh_starts(2)
    assert setup("driver", "install") == 203
    assert capfd.readouterr().err == said(
        f"driver install: the install was made, but {SSH_CANNOT}, so it could not be read again; see server-setup driver list")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_first_boot_that_cannot_be_read_again_was_made(site, answers, approve, capfd, ssh_starts):
    approve("Set up")
    answers.call(1, test_server_first_boot.facts())
    ssh_starts(2)
    assert setup("first-boot") == 203
    assert capfd.readouterr().err == said(
        f"first-boot: the change was made, but {SSH_CANNOT}, so it could not be read again; run first-boot --dry-run to see how the server is left")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_block_whose_proof_cannot_be_started_says_why_and_goes_by_itself(site, answers, approve, capfd, ssh_starts):
    approve("Block")
    answers.call(1, "@@on@@ no\n")
    answers.call(2, "@@on@@\n")
    ssh_starts(2)
    assert setup("block", "on") == 226
    assert capfd.readouterr().err == said(
        f"block on: a new ssh call did not come through ({SSH_CANNOT}): the block goes by itself within 90 minutes")


# update makes one change after another: each may be the one whose ssh does not start

LEFT = ("the update is not finished; put the hold back with server-setup hold on, then run server-setup update again if the server has not "
        "restarted since")


def update(site):
    settings = servers.read_settings(site.settings, "server-setup")
    clock = test_server_update.Clock()
    return serverupdate.update(settings, servers.check_server(settings, "gex", "server-setup"), "gex", clock=clock.clock, sleep=clock.sleep)


@pytest.fixture
def update_answers(answers, approve):
    """An update that goes well, the hold's own three calls after the read again: 1 read, 2 upgrade, 3 read, 4 to 6 the hold, 7 restart, 8 and 9
    the polls, 10 the read when back."""
    approve("Update")
    there = test_server_update
    unheld, held = there.hold_part("7.0.0-1024-aws", (), None), there.hold_part("7.0.0-1024-aws")
    for number, text in ((1, there.BEFORE), (3, there.AFTER_UPGRADE), (4, unheld), (6, held), (8, f"{there.OLD}\n"), (9, f"{there.NEW}\n"),
                         (10, there.BACK)):
        answers.call(number, text)
    return answers


def test_the_update_itself_goes_well(site, update_answers, capfd):
    assert update(site) == 0
    assert capfd.readouterr().err == ""
    assert len(site.ssh_calls()) == 10


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("begun", [2, 3, 4, 6, 9])          # not 5: that is the hold's own read again, which tells of itself
def test_an_update_whose_ssh_cannot_be_started_after_the_upgrade_says_what_is_left(site, update_answers, capfd, ssh_starts, begun):
    ssh_starts(begun)
    assert update(site) == 203
    out, err = capfd.readouterr()
    assert "update: upgraded\n" in out
    assert err.splitlines()[-1] + "\n" == said(f"update: the upgrade was made, but {SSH_CANNOT}: {LEFT}")
    assert "nothing was changed" not in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_failed_upgrade_is_told_although_the_hold_cannot_be_put_back(site, update_answers, capfd, ssh_starts):
    update_answers.call(2, err="E: dpkg was interrupted\n", code=100)
    ssh_starts(2)
    assert update(site) == 215
    assert capfd.readouterr().err == said(
        f"update: the upgrade failed on the server (exit 100): E: dpkg was interrupted; the hold may be off ({SSH_CANNOT}): look with server-setup "
        "hold status, and put it back with server-setup hold on")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_look_whose_ssh_cannot_be_started_does_not_end_the_wait_for_the_restart(site, update_answers, capfd, ssh_starts):
    ssh_starts(7, fails=1)
    assert update(site) == 0
    assert capfd.readouterr().err == ""


# at the machine itself there is no ssh: sh or sudo that cannot be started is an exit code and its words, so that each step tells of it as of any failure

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("euid, program", [(0, "sh"), (501, "sudo")])
def test_at_the_box_a_program_that_cannot_be_started_is_127_in_words(monkeypatch, euid, program):
    from servertools import serverplace

    def run(argv, *_args, **_more):
        assert argv[0] == program
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(serverplace.os, "geteuid", lambda: euid)
    assert serverplace.Place("here").ask("true\n") == (127, "", f"{program} cannot be started (No such file or directory)")
