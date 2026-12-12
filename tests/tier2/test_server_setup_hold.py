"""Tier 2: the hold verb in server-setup: its arguments, help, refusals before ssh, and as a program (Miao task 64b;
Settled 104; PLAN.md "server-setup", "Phase 2", 2a). What hold itself does is in test_server_hold.py (task 64a)."""
import os
import subprocess

import pytest
from conftest import STUBS

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverhold, serversetup

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")
PATH = "/etc/apt/apt.conf.d/52server-tools-hold"
SET = ["linux-aws", "linux-image-aws", "nvidia-utils-595-server"]
FILE = ("// server-tools' server-setup hold: written by hold on, removed by hold off; hold on writes it again.\n"
        "// Keeps unattended-upgrades from the NVIDIA driver and the kernel it was built for.\n"
        "Unattended-Upgrade::Package-Blacklist {\n"
        '    "nvidia-";\n    "libnvidia-";\n    "linux-modules-nvidia-";\n    "linux-image-";\n    "linux-headers-";\n'
        + "".join(f'    "{name}$";\n' for name in SET) + "};\n")


def read_answer(held, file=None):
    text = ("@@next@@ 7.0.0-1021-aws\n@@packages@@\nnvidia-utils-595-server ii \n@@kernel@@\n"
            "linux-image-7.0.0-1021-aws\nReverse Depends:\n  linux-image-aws\nlinux-image-aws\nReverse Depends:\n"
            "  linux-aws\n@@held@@\n" + "".join(f"{h}\n" for h in held))
    return text + ("@@file@@ none\n" if file is None else "@@file@@ there\n" + file)


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return folder


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


def test_hold_status_runs_the_hold_read_and_says_it_is_complete(site, answers, capfd):
    (answers / "1").write_text(read_answer(SET, FILE), encoding="utf-8")
    assert setup("hold", "status") == 0
    out = capfd.readouterr().out
    assert out.endswith("server-setup: gex: hold complete (3 of 3 held, and our file)\n")
    [call] = site.ssh_calls()
    assert call[-1] == serverhold.READ


def test_hold_on_dry_run_is_passed_on_and_changes_nothing(site, answers, capfd):
    (answers / "1").write_text(read_answer(["linux-aws"]), encoding="utf-8")
    assert setup("hold", "on", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "server-setup: gex: hold on: would hold 2: linux-image-aws, nvidia-utils-595-server\n"
        f"server-setup: gex: hold on: would write our file {PATH}\n"
        "server-setup: gex: --dry-run: nothing was changed\n")
    assert len(site.ssh_calls()) == 1


def test_hold_off_with_the_server_named_is_passed_on(site, answers, capfd):
    (answers / "1").write_text(read_answer([]), encoding="utf-8")
    assert setup("--server", "gex", "hold", "off") == 0
    assert capfd.readouterr().out == ("server-setup: gex: hold off: already off (none of 3 held, no file of ours): "
                                      "nothing changed\n")


def test_hold_status_dry_run_is_a_bad_argument_before_any_call(site, answers, capfd):
    assert setup("hold", "status", "--dry-run") == 2
    assert capfd.readouterr() == ("", "server-setup: --dry-run is for hold on and hold off\n")
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args", [["hold"], ["hold", "maybe"], ["hold", "on", "off"], ["hold", "on", "--force"]])
def test_hold_without_one_of_status_on_off_is_a_bad_argument(site, answers, capfd, args):
    assert setup(*args) == 2
    assert site.ssh_calls() == []
    err = capfd.readouterr().err
    assert err.startswith("usage: server-setup") and "invalid choice: 'hold'" not in err


def test_a_server_not_in_known_hosts_is_refused_before_any_call(site, answers, capfd):
    (site.project / "known_hosts").write_text("198.51.100.9 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert setup("hold", "on") == 201
    assert site.ssh_calls() == []


def test_help_gives_the_hold_forms_and_its_three_codes(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "server-setup [--settings FILE] [--server NAME] hold status\n" in out
    assert "server-setup [--settings FILE] [--server NAME] hold on|off [--dry-run]" in out
    assert "  206  hold status: the hold is not complete\n" in out
    assert "  207  hold on or off: the change failed, or left the hold not as asked\n" in out
    assert "  208  hold: nothing to hold, or the kernel booted next cannot be read" in out


def test_hold_runs_as_a_program_from_a_project_folder(site, answers):
    (answers / "1").write_text(read_answer(SET, FILE), encoding="utf-8")
    done = subprocess.run([SERVER_SETUP, "hold", "status"], cwd=site.project, capture_output=True, text=True,
                          check=False, env=os.environ)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.endswith("server-setup: gex: hold complete (3 of 3 held, and our file)\n")
