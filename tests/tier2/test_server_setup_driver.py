"""Tier 2: the driver verb in server-setup: its arguments, help, refusals before ssh, and as a program (Miao task 65b;
PLAN.md "server-setup", "Phase 2", 2b). What driver itself does is in test_server_driver.py (task 65a)."""
import os
import subprocess

import pytest
from conftest import STUBS

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverdriver, serversetup

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")
READ = ("@@tool@@ yes\nnvidia-driver-595-server-open, (kernel modules provided by "
        "linux-modules-nvidia-595-server-open-aws)\n@@running@@ \n@@installed@@\n@@card@@\n"
        "@@next@@ 7.0.0-1021-aws\n@@packages@@\n@@kernel@@\n@@held@@\n@@file@@ none\n")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    (folder / "1").write_text(READ, encoding="utf-8")
    dialog = tmp_path / "dialog"
    (dialog / "calls").mkdir(parents=True)
    (dialog / "answers").mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(dialog))
    return folder


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


def test_driver_list_runs_the_driver_read(site, answers, capfd):
    assert setup("driver", "list") == 0
    assert capfd.readouterr().out.endswith(
        "server-setup: gex: driver install would choose nvidia-driver-595-server-open (the newest -server-open "
        "offered)\n")
    [call] = site.ssh_calls()
    assert call[-1] == serverdriver.READ


def test_driver_install_dry_run_and_driver_are_passed_on(site, answers, capfd):
    assert setup("driver", "install", "--driver", "nvidia-driver-595-server-open", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "server-setup: gex: driver install: would install nvidia-driver-595-server-open and nvidia-utils-595-server "
        "(ubuntu-drivers install --gpgpu nvidia:595-server-open, then apt-get install -y nvidia-utils-595-server)\n"
        "server-setup: gex: --dry-run: nothing was changed\n")


def test_a_driver_named_is_passed_on_as_given(site, answers, capfd):
    assert setup("--server", "gex", "driver", "install", "--driver", "nvidia-driver-620-open") == 210
    assert "nvidia-driver-620-open is not offered here" in capfd.readouterr().err


@pytest.mark.parametrize("extra", [["--dry-run"], ["--driver", "nvidia-driver-595-server-open"]])
def test_driver_list_with_install_flags_is_a_bad_argument_before_any_call(site, answers, capfd, extra):
    assert setup("driver", "list", *extra) == 2
    assert capfd.readouterr() == ("", "server-setup: --driver and --dry-run are for driver install\n")
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args", [["driver"], ["driver", "remove"], ["driver", "list", "install"]])
def test_driver_without_list_or_install_is_a_bad_argument(site, answers, capfd, args):
    assert setup(*args) == 2
    assert site.ssh_calls() == []
    err = capfd.readouterr().err
    assert err.startswith("usage: server-setup") and "invalid choice: 'driver'" not in err


def test_a_server_not_in_known_hosts_is_refused_before_any_call(site, answers, capfd):
    (site.project / "known_hosts").write_text("198.51.100.9 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert setup("driver", "install") == 201
    assert site.ssh_calls() == []


def test_help_gives_the_driver_forms_its_six_codes_and_says_what_server_setup_is(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "server-setup [--settings FILE] [--server NAME] driver list\n" in out
    assert "server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]" in out
    for line in ("  209  driver install: the hold is on (hold off first)\n",
                 "  210  driver install: no driver to choose, or the one named is not offered or not open\n",
                 "  211  driver: ubuntu-drivers is not on the server\n",
                 "  212  driver install: the card is in use\n",
                 "  213  driver install: not approved in the dialog\n",
                 "  214  driver install: the install failed, or did not take\n"):
        assert line in out
    assert ("Set up a server from the Mac: inspect its facts, check its graphics card, record a baseline, hold its "
            "driver and kernel, and install the driver.") in out
    assert "Read a server:" not in out


def test_driver_runs_as_a_program_from_a_project_folder(site, answers):
    done = subprocess.run([SERVER_SETUP, "driver", "list"], cwd=site.project, capture_output=True, text=True,
                          check=False, env=os.environ)
    assert (done.returncode, done.stderr) == (0, "")
    assert "driver: nvidia-driver-595-server-open" in done.stdout
