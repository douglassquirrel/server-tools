"""Tier 2: the update verb in server-setup: its arguments, help, refusals before ssh, and as a program (Miao task 66b;
PLAN.md "server-setup", "Phase 2", 2c). What update itself does is in test_server_update.py (task 66a)."""
import os
import subprocess

import pytest
from conftest import STUBS

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serversetup, serverupdate

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")
NOTHING = ("@@boot@@ 8f0b40c2\n@@kernel_now@@ 7.0.0-1021-aws\n@@sim@@\n@@heldnew@@\n@@nextmodule@@ \n"
           "@@driverversion@@ \n@@tool@@ yes\n@@running@@ \n@@installed@@\n@@card@@\n@@next@@ 7.0.0-1021-aws\n"
           "@@packages@@\n@@kernel@@\nlinux-image-aws\n@@held@@\n@@file@@ none\n")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    (folder / "1").write_text(NOTHING, encoding="utf-8")
    dialog = tmp_path / "dialog"
    (dialog / "calls").mkdir(parents=True)
    (dialog / "answers").mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(dialog))
    return folder


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


def test_update_runs_the_update_read(site, answers, capfd):
    assert setup("update") == 0
    assert capfd.readouterr().out == ("server-setup: gex: update: nothing to update, and the server runs its newest "
                                      "kernel: nothing was changed\n")
    [call] = site.ssh_calls()
    assert call[-1] == serverupdate.READ


def test_update_dry_run_is_passed_on(site, answers, capfd):
    (answers / "1").write_text(NOTHING.replace("@@kernel_now@@ 7.0.0-1021-aws", "@@kernel_now@@ 7.0.0-1018-aws"),
                               encoding="utf-8")
    assert setup("--server", "gex", "update", "--dry-run") == 0
    assert capfd.readouterr().out.endswith("server-setup: gex: --dry-run: nothing was changed\n")


@pytest.mark.parametrize("args", [["update", "now"], ["update", "--driver", "x"]])
def test_update_takes_nothing_but_dry_run(site, answers, capfd, args):
    assert setup(*args) == 2
    assert site.ssh_calls() == []
    err = capfd.readouterr().err
    assert err.startswith("usage: server-setup") and "invalid choice: 'update'" not in err


@pytest.mark.parametrize("args", [["--sett", "servers.conf", "update"], ["--serv", "gex", "update"],
                                  ["update", "--dry"], ["hold", "on", "--dry"], ["check", "--ca", "RTX"],
                                  ["driver", "install", "--driv", "x"]])
def test_no_flag_is_taken_from_its_first_letters(site, answers, capfd, args):
    # Shared rule 7 (12 December 2026): a shortened flag is refused, never read as the flag it begins.
    assert setup(*args) == 2
    assert site.ssh_calls() == []
    assert capfd.readouterr().err.startswith("usage: server-setup")


def test_a_server_not_in_known_hosts_is_refused_before_any_call(site, answers, capfd):
    (site.project / "known_hosts").write_text("198.51.100.9 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert setup("update") == 201
    assert site.ssh_calls() == []


def test_help_gives_the_update_form_and_its_codes(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "server-setup [--settings FILE] [--server NAME] update [--dry-run]" in out
    for line in ("  212  driver install or update: the card is in use\n",
                 "  213  driver install or update: not approved in the dialog\n",
                 "  215  update: the upgrade failed (the hold put back)\n",
                 "  216  update: the next kernel's NVIDIA module is not the driver's (not rebooted, the hold put back)\n",
                 "  217  update: the server did not come back within 10 minutes of the reboot\n",
                 "  218  update: back, but not as expected\n"):
        assert line in out
    assert ("Set up a server from the Mac: inspect its facts, check its graphics card, record a baseline, hold its "
            "driver and kernel, install the driver, and update it all deliberately.") in out


def test_update_runs_as_a_program_from_a_project_folder(site, answers):
    done = subprocess.run([SERVER_SETUP, "update"], cwd=site.project, capture_output=True, text=True, check=False,
                          env=os.environ)
    assert (done.returncode, done.stderr) == (0, "")
    assert "nothing to update" in done.stdout
