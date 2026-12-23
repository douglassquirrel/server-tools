"""Tier 2: `server-setup update --here --packages FOLDER`: the deliberate update of a machine with no network, at its own keyboard, from a folder of
packages on a drive plugged into it (qiang's Request 27; PLAN.md, "Packages from a drive"; Settled 220). As root; no ssh, no settings file, no
dialog (a typed word), and no restart of its own: it says to restart. The read simulates the upgrade with the folder as apt's only source; a look
at the folder (test_server_log_on_packages.py says how) comes before the word is asked; the hold is let go, the upgrade made from the folder
alone, the next kernel's NVIDIA module matched to the driver, and the hold put back. The folder's path goes to each script as an argument.

sh is a stand-in (tests/stubs/here, first on PATH only here): it records its arguments and answers each call in turn, keeping what it was sent.
Two tests run the read's script and the upgrade's script themselves against the stand-in apt-get of tests/stubs/packages. The answers of the read
are test_server_update.py's."""
import os
import subprocess
from pathlib import Path

import pytest
from conftest import STUBS
from test_server_job_here import Here
from test_server_log_on_packages import FOLDER, SOURCE, UPDATE, look_script
from test_server_update import (
    AFTER_UPGRADE,
    BEFORE,
    FILE,
    HELD,
    HOLD_OFF_SCRIPT,
    hold_part,
    read_answer,
)

from servertools import (
    serverbox,
    serverhold,
    servernetworkoff,
    serverplace,
    serversetup,
    serverupdate,
)

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

REFUSED, NOT_LISTED = 185, 188
AS_LISTED = "430 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)"
LOOKED = f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@would@@ 0\n@@upgrades@@ 3\n"
NOTHING = "nothing was installed, nothing was changed"
ALONE = f"from {FOLDER} on the server alone"
QUESTION = (f"Update this machine from {FOLDER} alone? 4 packages change, and the hold is let go and put back. Nothing restarts it: restart it "
            "yourself afterwards. Type update to go on: ")
UPGRADE = "DEBIAN_FRONTEND=noninteractive apt-get $from -y -q -o Dpkg::Options::=--force-confold dist-upgrade"
HOLD_ON_SCRIPT = serverhold.change_script("on", HELD, FILE.splitlines(), serverhold.HOLD_FILE)
HELD_AGAIN = hold_part("7.0.0-1024-aws")
DONE = ("update: done: upgraded, and the hold is on; nothing was restarted: restart this machine now, then server-setup accept --here (and "
        "server-setup read-only on --here, if it was on before)")
ORDER = ("update: the order on a machine whose system disk is read-only: close the private drives; server-setup read-only off --here and restart; "
         "this update; restart; server-setup accept --here; server-setup read-only on --here")


def read_script():
    """Today's read, begun by the folder made apt's only source: the simulated upgrade and each held package's candidate come from it alone."""
    simulated, candidate = "apt-get -s -q dist-upgrade", "apt-cache policy"
    assert serverupdate.READ.count(simulated) == 1 and serverupdate.READ.count(candidate) == 1
    read = serverupdate.READ.replace(simulated, "apt-get $from -s -q dist-upgrade").replace(candidate, "apt-cache $from policy")
    lines = ["packages=$1", *SOURCE, f'if ! {UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi', read]
    return "\n".join(lines) + "\n"


def upgrade_script(hold_off=HOLD_OFF_SCRIPT):
    chain = f"{UPDATE} >/dev/null && {UPGRADE}"
    return "\n".join(["packages=$1", *SOURCE, f"{hold_off} && {chain}" if hold_off else chain]) + "\n"


def said(*lines):
    return "".join(f"server-setup: here: {line}\n" for line in lines)


class Keyboard:
    def __init__(self):
        self.typed, self.asked = ["update"], []

    def ask(self, words):
        self.asked.append(words)
        if not self.typed:
            raise EOFError
        return self.typed.pop(0)


@pytest.fixture
def here(tmp_path, monkeypatch):
    found = Here(tmp_path, monkeypatch)
    found.keyboard = Keyboard()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(servernetworkoff, "ask", found.keyboard.ask)
    monkeypatch.chdir(tmp_path)                  # a folder with no settings file: none is read
    return found


def update(*more):
    return serversetup.main(["update", "--here", "--packages", FOLDER, *more], now=lambda: 1_800_000_000.0)


def whole(here, before=BEFORE, after=AFTER_UPGRADE, held=HELD_AGAIN):
    """The read, the look, the upgrade, the read again, the hold put back, the hold read."""
    here.answers.call(1, before)
    here.answers.call(2, LOOKED)
    here.answers.call(3)
    here.answers.call(4, after)
    here.answers.call(5)
    here.answers.call(6, held)


def words_of(here):
    return [call[2:] for call in here.sh_calls()]


# The whole update, at the keyboard.

@waiting
def test_it_reads_looks_asks_upgrades_from_the_folder_matches_the_module_and_puts_the_hold_back(here, capfd):
    whole(here)
    assert update() == 0
    assert capfd.readouterr() == (said(
        f"update: {FOLDER} on the server: {AS_LISTED}",
        f"update: upgraded {ALONE}",
        "update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 595.112.07, as the driver",
        "hold complete (3 of 3 held, and our file)", DONE), "")
    assert [call[:2] for call in here.sh_calls()] == [["-s", "--"]] * 6 and here.sudo_calls() == []
    assert words_of(here) == [[FOLDER], [FOLDER], [FOLDER], [FOLDER], [], []]
    sent = [here.answers.sent(number) for number in range(1, 7)]
    assert sent == [read_script(), look_script(), upgrade_script(), read_script(), HOLD_ON_SCRIPT, serverhold.READ + "\n"]
    assert here.keyboard.asked == [QUESTION]


@waiting
def test_the_folders_path_is_in_no_script_only_an_argument_and_no_ssh_is_called(here, site):
    whole(here)
    assert update() == 0
    for number in range(1, 7):
        assert "t7" not in here.answers.sent(number) and "$HOME" not in here.answers.sent(number)
    assert site.ssh_calls() == []


@waiting
@pytest.mark.parametrize("which", [1, 3])
def test_the_scripts_are_right_for_sh(here, which):
    whole(here)
    assert update() == 0
    checked = subprocess.run(["/bin/sh", "-n"], input=here.answers.sent(which), capture_output=True, text=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, "")


@waiting
def test_with_no_hold_on_the_upgrade_lets_nothing_go(here):
    whole(here, before=read_answer(held=(), file=None))
    assert update() == 0
    assert here.answers.sent(3) == upgrade_script(hold_off=None)


@waiting
def test_with_no_nvidia_driver_there_is_no_module_to_match(here, capfd):
    whole(here, after=read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, next_module="", driver_version=""))
    assert update() == 0
    assert said("update: no NVIDIA driver installed: no module to match") in capfd.readouterr().out


@waiting
def test_dry_run_reads_and_looks_says_what_would_change_and_asks_nothing(here, capfd):
    here.answers.call(1, read_answer(heldnew=("nvidia-utils-595-server 595.112.07-0ubuntu1 595.114.02-0ubuntu1", "linux-aws 7.0.0-1021.21 (none)")))
    here.answers.call(2, LOOKED)
    assert update("--dry-run") == 0
    assert capfd.readouterr() == (said(
        f"update: {FOLDER} on the server: {AS_LISTED}",
        f"update: would change 4 packages (1 new, 2 upgraded, 1 removed), {ALONE}",
        "update: held, newer offered: nvidia-utils-595-server 595.112.07-0ubuntu1 -> 595.114.02-0ubuntu1",
        "update: then the hold put back; nothing restarts the machine: restart it yourself afterwards (running kernel 7.0.0-1018-aws now)",
        "--dry-run: nothing was changed"), "")
    assert words_of(here) == [[FOLDER], [FOLDER]] and here.keyboard.asked == []


@waiting
def test_the_question_counts_the_held_packages_that_would_change_too(here):
    whole(here, before=read_answer(heldnew=("nvidia-utils-595-server 595.112.07-0ubuntu1 595.114.02-0ubuntu1",)))
    assert update() == 0
    assert here.keyboard.asked == [QUESTION.replace("4 packages change", "5 packages change")]


# Refused before anything is changed.

def refused(here, capfd, *lines, calls=1, out=""):
    assert capfd.readouterr() == (out, "".join(f"server-setup: here: {line}\n" for line in lines))
    assert len(here.sh_calls()) == calls and here.keyboard.asked == []
    return True


@waiting
def test_it_needs_root(here, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert update() == REFUSED
    assert refused(here, capfd, "update: it needs root: run it with sudo in front; nothing was changed", calls=0)


@waiting
def test_a_read_that_fails_is_refused_with_its_last_words(here, capfd):
    here.answers.call(1, "", err="mktemp: failed to create directory via template\n", code=1)
    assert update() == REFUSED
    assert refused(here, capfd, "update: the read failed (exit 1): mktemp: failed to create directory via template; nothing was changed")


@waiting
def test_under_the_read_only_layer_it_is_refused_with_the_order_to_follow(here, capfd):
    here.answers.call(1, "@@layer@@ overlay\n" + BEFORE)
    assert update() == 244
    assert refused(here, capfd, f"update: {serverplace.LAYERED}", ORDER)


@waiting
def test_an_index_apt_cannot_read_is_refused_with_apts_last_words(here, capfd):
    here.answers.call(1, "@@index@@ E: Some index files failed to download.\n" + read_answer(sim=()))
    assert update() == NOT_LISTED
    assert refused(here, capfd, f"update: apt cannot read the index of {FOLDER} on the server (E: Some index files failed to download.): {NOTHING}")


@waiting
def test_while_the_card_is_in_use_nothing_is_changed(here, capfd):
    here.answers.call(1, read_answer(card=("4242", "4343")))
    assert update() == 212
    assert refused(here, capfd, "the card is in use (2 processes): nothing was changed")


@waiting
def test_with_nothing_in_the_folder_to_change_it_says_so_and_looks_no_further(here, capfd):
    here.answers.call(1, read_answer(sim=(), kernel_now="7.0.0-1021-aws"))
    assert update() == 0
    assert refused(here, capfd, out=said("update: nothing to update, and the server runs its newest kernel: nothing was changed"))


@waiting
def test_a_folder_that_is_not_as_listed_is_refused_before_the_word_is_asked(here, capfd):
    here.answers.call(1, BEFORE)
    here.answers.call(2, "@@check@@ 188\n", err=("server-setup: packages: libc6_2.43-3_amd64.deb is not the file listed: its SHA-256 is different\n"
                                                "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n"))
    assert update() == NOT_LISTED
    assert refused(here, capfd, "update: packages: libc6_2.43-3_amd64.deb is not the file listed: its SHA-256 is different",
                   "update: packages: NOT as listed: 1 problem: nothing from this folder is to be installed",
                   f"update: {FOLDER} on the server is not as listed: {NOTHING}", calls=2)


@waiting
@pytest.mark.parametrize("typed", [["no"], ["Update now"], []])
def test_anything_but_the_word_is_213_and_changes_nothing(here, capfd, typed):
    whole(here)
    here.keyboard.typed = typed
    assert update() == 213
    assert capfd.readouterr() == (said(f"update: {FOLDER} on the server: {AS_LISTED}"),
                                  "server-setup: here: update: not confirmed: nothing was changed\n")
    assert len(here.sh_calls()) == 2 and here.keyboard.asked == [QUESTION]


# After the word: what can go wrong, and the hold put back each time.

@waiting
def test_an_upgrade_that_fails_is_215_and_the_hold_is_put_back(here, capfd):
    here.answers.call(1, BEFORE)
    here.answers.call(2, LOOKED)
    here.answers.call(3, err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    here.answers.call(4, hold_part("7.0.0-1021-aws", held=(), file=None))
    here.answers.call(5)
    here.answers.call(6, hold_part("7.0.0-1021-aws"))
    assert update() == 215
    out, err = capfd.readouterr()
    assert out == said(f"update: {FOLDER} on the server: {AS_LISTED}", "hold complete (3 of 3 held, and our file)")
    assert err == ("server-setup: here: update: the upgrade failed (exit 100): E: Sub-process /usr/bin/dpkg returned an error code (1); the hold "
                   "was put back\n")
    assert [here.answers.sent(number) for number in (4, 5, 6)] == [serverhold.READ + "\n", HOLD_ON_SCRIPT, serverhold.READ + "\n"]


@waiting
def test_a_next_kernel_whose_module_is_not_the_drivers_is_216_and_the_hold_is_put_back(here, capfd):
    whole(here, after=read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, next_module="595.110.01"))
    assert update() == 216
    out, err = capfd.readouterr()
    assert out.endswith(said(f"update: upgraded {ALONE}", "hold complete (3 of 3 held, and our file)"))
    assert err == ("server-setup: here: update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 595.110.01, not 595.112.07 as the "
                   "driver: do not restart this machine; the hold was put back\n")


@waiting
def test_a_hold_that_is_not_complete_afterwards_is_207(here, capfd):
    whole(here, held=hold_part("7.0.0-1024-aws", held=("linux-aws",)))
    assert update() == 207
    out, err = capfd.readouterr()
    assert "hold not complete (1 of 3 held" in out and DONE not in out
    assert err == "server-setup: here: update: upgraded, but the hold is not complete, as said above: run this update again\n"


@waiting
def test_a_machine_that_cannot_be_read_after_the_upgrade_is_207(here, capfd):
    whole(here)
    here.answers.call(4, "", err="sh: 1: apt-get: Input/output error\n", code=2)
    assert update() == 207
    assert capfd.readouterr().err == ("server-setup: here: update: the upgrade was made, but this machine could not be read again (exit 2): the "
                                      "hold may be off: run this update again\n")
    assert len(here.sh_calls()) == 4


# The read's script and the upgrade's script, run here against the stand-in apt-get.

@pytest.fixture
def world(tmp_path, monkeypatch):
    world = tmp_path / "world"
    (world / "pool").mkdir(parents=True)
    (world / "pool" / "libc6_2.43-3_amd64.deb").write_bytes(b"libc6, invented\n")
    (world / "upgrades").write_text("Inst libc6 [2.43-2] (2.43-3 stand-in [amd64])\nConf libc6 (2.43-3 stand-in [amd64])\n", encoding="utf-8")
    folder = tmp_path / "drive it's $HOME" / "packages"
    folder.mkdir(parents=True)
    monkeypatch.setenv("PACKAGES_TEST_DIR", str(world))
    monkeypatch.setenv("PATH", f"{STUBS / 'packages'}:/usr/bin:/bin")
    return folder, world


def run_here(script, folder):
    before = set(Path("/tmp").glob("server-tools-packages.*"))
    done = subprocess.run(["sh", "-s", "--", str(folder)], input=script, capture_output=True, text=True, check=False)
    assert set(Path("/tmp").glob("server-tools-packages.*")) == before         # its temporary folder is gone
    return done


def apt_calls(world):
    return [call.split("\n  ") for call in (world / "calls").read_text(encoding="utf-8").rstrip("\n").split("\napt-get\n  ")]


@waiting
def test_the_read_run_here_simulates_the_upgrade_from_the_folder_alone(world):
    folder, world = world
    done = run_here(__import__("servertools.serverupdatehere", fromlist=["x"]).read_script(), folder)
    assert "@@sim@@\nInst libc6 [2.43-2] (2.43-3 stand-in [amd64])\n@@heldnew@@\n" in done.stdout and "@@index@@" not in done.stdout
    source = (world / "sources-seen").read_text(encoding="utf-8")
    assert source.startswith("deb [trusted=yes] file:/tmp/server-tools-packages.") and source.endswith("/from ./\n")
    index, simulated = apt_calls(world)[:2]
    assert index[-1] == "update" and simulated[-3:] == ["-s", "-q", "dist-upgrade"]
    for call in (index, simulated):
        assert any(word.startswith("Dir::Etc::sourcelist=/tmp/server-tools-packages.") for word in call) and "Dir::Etc::sourceparts=-" in call
    assert str(folder) not in (world / "calls").read_text(encoding="utf-8")


@waiting
def test_the_upgrade_run_here_reads_the_folders_index_then_upgrades_from_it_alone_and_stops_where_a_step_fails(world):
    folder, world = world
    module = __import__("servertools.serverupdatehere", fromlist=["x"])
    done = run_here(module.upgrade_script(None), folder)
    assert done.returncode == 0
    index, upgrade = apt_calls(world)
    assert index[-1] == "update" and upgrade[-5:] == ["-y", "-q", "-o", "Dpkg::Options::=--force-confold", "dist-upgrade"]
    assert any(word.startswith("Dir::Etc::sourcelist=/tmp/server-tools-packages.") for word in upgrade)
    (world / "calls").unlink()
    (world / "update.code").write_text("100", encoding="utf-8")
    (world / "update.err").write_text("E: Some index files failed to download.\n", encoding="utf-8")
    done = run_here(module.upgrade_script(None), folder)
    assert (done.returncode, done.stderr) == (100, "E: Some index files failed to download.\n")
    assert len(apt_calls(world)) == 1


# The command line.

@pytest.fixture
def handed(here, monkeypatch):
    found = []
    module = __import__("servertools.serverupdatehere", fromlist=["x"])
    monkeypatch.setattr(module, "update_here", lambda *args: found.append(args) or 0)
    return found


def setup(*args):
    return serversetup.main(list(args), now=lambda: 1_800_000_000.0)


@waiting
def test_update_here_hands_the_folder_over_and_reads_no_settings_file(handed):
    assert setup("update", "--here", "--packages", FOLDER, "--dry-run") == 0
    assert handed == [(FOLDER, True)]


@waiting
@pytest.mark.parametrize("args, words", [
    (("update", "--here"), "update --here takes its packages from a folder on this machine: add --packages FOLDER"),
    (("update", "--packages", FOLDER), "update --packages runs at the machine's own keyboard: add --here there"),
    (("update", "--here", "--packages", "packages"), "--packages FOLDER is the folder's path on the server: it begins with /"),
    (("--server", "gex", "update", "--here", "--packages", FOLDER), serverbox.NOT_HERE),
    (("--settings", "servers.conf", "update", "--here", "--packages", FOLDER), serverbox.NOT_HERE)])
def test_flags_that_do_not_go_together_are_refused_before_anything_is_read(here, capfd, args, words):
    assert setup(*args) == 2
    assert capfd.readouterr() == ("", f"server-setup: {words}\n")
    assert here.sh_calls() == []


def test_a_shortened_flag_is_refused(here):
    assert setup("update", "--here", "--pack", FOLDER) == 2
    assert here.sh_calls() == []


@waiting
def test_the_help_names_the_form_and_its_exit_code(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert ("server-setup [--settings FILE] [--server NAME] update [--dry-run]\n"
            "server-setup update --here --packages FOLDER [--dry-run]\n") in out
    assert "  185  update --here: refused before anything was changed (it needs root, or the read failed)\n" in out
