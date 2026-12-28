"""Tier 2: while a machine's system disk is under its layer in memory (server-setup read-only on), each verb of server-setup that would change that disk is refused: the change would be gone at the next start, and "done" had been said (gardener's Request 116, point 7).
The rule: a verb is refused, or it only reads, or it is on the list of those that may go on, each with its reason. A new verb is on none of them, and this file is red until somebody decides."""
import os

import pytest
import test_server_driver
import test_server_log
import test_server_update
from conftest import SSH_CANNOT
from test_server_first_boot import facts
from test_server_log import Answers

from servertools import (
    serverbootbase,
    serverbootcli,
    servernetworkoff,
    serverplace,
    serverreadonly,
    serversetup,
    typed,
)

LAYER = "@@layer@@ overlay\n"
MOUNTS = "overlay / overlay rw,relatime 0 0\n/dev/vda1 /media/root-ro ext4 ro,relatime 0 0\n/dev/vdb1 /data/work ext4 rw,relatime 0 0\n"
UNDONE = "the system disk is read-only under a layer in memory: what is changed now would be undone at the next start: at the machine, run {} and restart it first; nothing was changed"
OFF = ("server-setup", "read-only", "off", "--here")
ACCOUNT = ("service-account", "--here", "--user", "miao", "--log-group", "miao-logs", "--login", "ana", "--card", "/data/work/server-tools/current/card")
waits = pytest.mark.xfail(strict=True, reason="waiting for the code")

# each verb that is refused: its words, what the server answers to its first call (None: it is typed at the machine), and its exit code
REFUSED = {
    "first-boot": (("first-boot",), LAYER + facts(), 244),
    "driver install": (("driver", "install"), LAYER + test_server_driver.read_answer(), 244),
    "update": (("update",), LAYER + test_server_update.BEFORE, 244),
    "log on": (("log", "on"), LAYER + "@@end@@\n", 244),
    "log off": (("log", "off"), LAYER + test_server_log.COMPLETE, 244),          # with nothing of it there it has nothing to do
    "hold on": (("hold", "on"), LAYER, 244),
    "hold off": (("hold", "off"), LAYER, 244),
    "network open": (("network", "open", "--days", "3"), LAYER, 244),
    "network off": (("network", "off", "--here", "--dry-run"), None, 238),
    "network reopen": (("network", "reopen", "--here", "--dry-run"), None, 238),
    "log-folders": (("log-folders", "--here"), None, 244),
    "folder-links": (("folder-links", "--here", "/data/hf=/data/work/hf"), None, 244),
    "service-account": (ACCOUNT, None, 244),
}
NEW = ("hold on", "hold off", "network open", "log-folders", "folder-links", "service-account")
ELSEWHERE = {"no-traces on", "no-traces off", "read-only on", "read-only off"}          # they ask themselves: test_server_no_traces.py, test_server_read_only.py


@pytest.fixture
def layered(site, tmp_path, monkeypatch):
    """This machine, and the server that the Mac asks, under the layer."""
    (tmp_path / "root/proc").mkdir(parents=True)
    (tmp_path / "root/proc/mounts").write_text(MOUNTS, encoding="utf-8")
    for module in (serverplace, servernetworkoff, serverreadonly, serverbootbase):
        monkeypatch.setattr(module, "ROOT", tmp_path / "root", raising=False)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    (tmp_path / "answers").mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(tmp_path / "answers"))
    return Answers(tmp_path / "answers")


def setup(*words):
    return serversetup.main(list(words), now=lambda: 1_800_000_000.0)


def every_verb():
    """Each verb of the command line with each of its actions, as serververbs.called says them."""
    verbs = serversetup.build_parser()._subparsers._group_actions[0].choices
    for verb, parser in verbs.items():
        action = next((one for one in parser._actions if one.dest == "action"), None)
        if action is None or action.nargs == "?":
            yield verb
        for name in action.choices if action else ():
            yield f"{verb} {name}"


@waits
def test_somebody_has_decided_for_every_verb():
    from servertools import serververbs
    listed = [*serververbs.READS, *serververbs.ASKS_ITSELF, *serververbs.ASKED_HERE, *serververbs.MAY_GO_ON]
    assert sorted(listed) == sorted(every_verb())
    assert all(serververbs.MAY_GO_ON.values())
    assert {*serververbs.ASKS_ITSELF, *serververbs.ASKED_HERE} == {*REFUSED, *ELSEWHERE}


@pytest.mark.parametrize("verb", [pytest.param(verb, marks=waits) if verb in NEW else verb for verb in REFUSED])
def test_it_is_refused_and_nothing_else_is_asked(site, layered, capfd, verb):
    words, answer, code = REFUSED[verb]
    if answer is not None:
        layered.call(1, answer)
    assert setup(*words) == code
    out, err = capfd.readouterr()
    assert (out, "read-only under a layer in memory" in err, "nothing was changed" in err) == ("", True, True)
    assert len(site.ssh_calls()) == (0 if answer is None else 1)


@waits
@pytest.mark.parametrize("words, verb", [(("hold", "on"), "hold on"), (("hold", "off", "--dry-run"), "hold off"), (("network", "open", "--days", "3"), "network open")])
def test_what_is_said_of_a_server(site, layered, capfd, words, verb):
    layered.call(1, LAYER)
    assert setup(*words) == 244
    assert capfd.readouterr().err == f"server-setup: gex: {verb}: {UNDONE.format(typed.there(*OFF))}\n"
    assert layered.sent(1) == serverplace.LAYER_READ + "\n"


@waits
@pytest.mark.parametrize("words, verb", [(("log-folders", "--here", "--dry-run"), "log-folders"), (("network", "open", "--here", "--days", "3"), "network open"), (ACCOUNT, "service-account")])
def test_what_is_said_at_the_machine(site, layered, capfd, words, verb):
    assert setup(*words) == 244
    assert capfd.readouterr().err == f"server-setup: here: {verb}: {UNDONE.format(typed.line(*OFF))}\n"
    assert site.ssh_calls() == []


@waits
def test_mounts_that_cannot_be_read_are_not_taken_for_a_plain_disk(site, layered, tmp_path, capfd):
    (tmp_path / "root/proc/mounts").unlink()
    assert setup("log-folders", "--here") == 244
    assert capfd.readouterr().err == "server-setup: here: log-folders: /proc/mounts cannot be read (No such file or directory): nothing was changed\n"


@waits
def test_nor_is_a_server_that_answers_with_a_failure(site, layered, capfd):
    layered.call(1, "", "sudo: a password is required\n", 1)
    assert setup("hold", "on") == 244
    assert capfd.readouterr().err == "server-setup: gex: hold on: the read failed (exit 1): sudo: a password is required; nothing was changed\n"
    assert len(site.ssh_calls()) == 1


def test_an_ssh_that_cannot_be_started_is_said_as_ever(site, layered, capfd, ssh_starts):
    ssh_starts(0)
    assert setup("hold", "on") == 203
    assert capfd.readouterr().err == test_server_log.said(f"hold on: {SSH_CANNOT}: nothing was changed on the server")


@waits
def test_on_a_plain_disk_the_hold_is_read_next(site, layered, capfd):
    layered.call(1, "@@layer@@ ext4\n")
    layered.call(2, code=255)
    assert setup("hold", "on") == 203
    assert len(site.ssh_calls()) == 2


# server-boot, whose README had promised it

@waits
@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_a_memory_disk_is_not_taken_away_under_the_layer(layered, tmp_path, capfd, more):
    units = tmp_path / "root/etc/systemd/system"
    units.mkdir(parents=True)
    unit = units / "run-casual.mount"
    unit.write_text("# server-boot\n", encoding="utf-8")
    assert serverbootcli.main(["--here", "mount", "remove", "--path", "/run/casual", *more]) == 247
    assert "the system disk is read-only under a layer in memory, so this would be undone at the next start" in capfd.readouterr().err
    assert unit.exists()


@waits
def test_log_folders_status_says_that_it_reads_the_layer(layered, monkeypatch, capfd):
    from servertools import serverlogstatus
    monkeypatch.setattr(serverlogstatus, "ROOT", serverplace.ROOT)
    setup("log-folders", "status", "--here")
    assert ("server-setup: here: log-folders status: note: the system disk is read-only under a layer in memory: this is how it is until the next start; what was changed under the layer is gone then\n"
            in capfd.readouterr().out)
