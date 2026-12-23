"""Tier 2: `server-setup first-boot --packages FOLDER`: the full upgrade, the packages named and ufw from a folder of packages on the server (a drive
plugged into it) and from nowhere else, with no network (PLAN.md, "Packages from a drive"; Settled 219). After the read, one more ssh call looks at
the folder (test_server_log_on_packages.py says how): it must be as listed and hold each package to be installed, and it says how many packages
a full upgrade from the folder alone would change, which is the count first-boot then plans with. The change gives apt that folder as its only
source and never fetches the package lists from the network. The folder's path goes to the server as an argument, never in a script.

The stand-in ssh answers each call in turn and keeps what each was sent; the answers of the read are as test_server_first_boot.py makes them."""
import subprocess

import pytest
from test_server_driver import Dialog
from test_server_first_boot import SNAPD_FILE, TIMERS, UPDATES_FILE, done, facts, first_boot
from test_server_first_boot_ufw import with_ufw
from test_server_log import Answers, as_user, said
from test_server_log_on_packages import FOLDER, SOURCE, UPDATE, command, look_script

from servertools import serverfirstboot, serversetup

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

AS_LISTED = "430 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)"
ALONE = f"from {FOLDER} on the server alone"
NOTHING = "nothing was installed, nothing was changed"
SOURCE_STEP = "".join(f"{line}\n" for line in SOURCE) + f"{UPDATE} >/dev/null\n" + 'apt="$apt $from"\n' + "echo '@@did@@ fetch'\n"
# The whole change for a fresh server and one package, with the folder: today's steps, the folder's index read in place of the network's lists.
CHANGE = (serverfirstboot.START + "packages=$1; shift\n" + serverfirstboot.UPDATES_OFF
          + f"systemctl disable --now {' '.join(TIMERS)} >/dev/null 2>&1\n" + "echo '@@did@@ updates'\n" + SOURCE_STEP
          + serverfirstboot.SNAPD_OUT + "echo '@@did@@ snapd'\n" + "apt-get full-upgrade -y $apt >/dev/null\n" + "echo '@@did@@ upgrade'\n"
          + 'apt-get install -y "$@" $apt >/dev/null\n' + "echo '@@did@@ packages'\n")


def looked(*there, absent=(), would=0, upgrades=12):
    lines = [f"server-setup: packages: {AS_LISTED}", "@@check@@ 0", *(f"@@there@@ {name}" for name in there),
             *(f"@@absent@@ {name}" for name in absent), f"@@would@@ {would}", f"@@upgrades@@ {upgrades}"]
    return "".join(f"{line}\n" for line in lines)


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
    found = Dialog(folder)
    found.answer("button returned:Set up, gave up:false\n")
    return found


def fresh(answers, change="@@did@@ updates\n@@did@@ fetch\n@@did@@ snapd\n@@did@@ upgrade\n@@did@@ packages\n", after=None):
    """A fresh server asked for libgl1: the read, the look, the change, the read again."""
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2, looked("libgl1", would=4))
    answers.call(3, change)
    answers.call(4, done(wanted=("libgl1 ii ",)) if after is None else after)


# The dry run: the read and the look, and what would come from the folder.

@waiting
def test_dry_run_looks_at_the_folder_and_counts_the_upgrade_from_it(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",), upgrades=9))
    answers.call(2, looked("libgl1", would=4, upgrades=12))
    assert first_boot("--package", "libgl1", "--packages", FOLDER, "--dry-run") == 0
    assert capfd.readouterr() == (said(
        "first-boot: Ubuntu 26.04.1 LTS",
        f"first-boot: {FOLDER} on the server: {AS_LISTED}",
        f"first-boot: would turn automatic updates off: our file {UPDATES_FILE}, and 5 timers: {', '.join(TIMERS)}",
        f"first-boot: would remove snapd and keep it out (our file {SNAPD_FILE}): no snap needs it",
        f"first-boot: would upgrade 12 packages ({ALONE})",
        f"first-boot: would install 1 package: libgl1 ({ALONE})",
        "--dry-run: nothing was changed"), "")
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s -- libgl1", command(FOLDER, "libgl1")]
    assert (answers.sent(1), answers.sent(2)) == (serverfirstboot.READ, look_script())
    assert dialog.calls() == []


@waiting
def test_only_the_packages_not_installed_are_looked_for(site, answers, dialog):
    answers.call(1, facts(wanted=("libgl1 ", "ffmpeg ii ", "bubblewrap ")))
    answers.call(2, looked("libgl1", "bubblewrap", would=6))
    assert first_boot("--package", "libgl1", "--package", "ffmpeg", "--package", "bubblewrap", "--packages", FOLDER, "--dry-run") == 0
    assert site.ssh_calls()[1][-1] == command(FOLDER, "libgl1", "bubblewrap")


@waiting
def test_with_nothing_to_install_the_folder_is_still_looked_at_for_the_upgrade(site, answers, dialog, capfd):
    answers.call(1, done(upgrades=9))
    answers.call(2, looked(upgrades=0))
    assert first_boot("--packages", FOLDER) == 0
    assert capfd.readouterr().out == said("first-boot: Ubuntu 26.04.1 LTS", f"first-boot: {FOLDER} on the server: {AS_LISTED}",
                                          "first-boot: nothing to do: upgraded, automatic updates off, snapd kept out")
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s --", command(FOLDER)]
    assert dialog.calls() == []


# The change: every step that asks apt asks it for the folder alone.

@waiting
def test_it_reads_looks_asks_changes_from_the_folder_and_reads_again(site, answers, dialog, capfd):
    fresh(answers)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 0
    out, err = capfd.readouterr()
    assert (out.endswith(said("first-boot: done: upgraded, automatic updates off, snapd kept out, 1 package installed")), err) == (True, "")
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s -- libgl1", command(FOLDER, "libgl1"), command(FOLDER, "libgl1"), "sh -s -- libgl1"]
    assert answers.sent(3) == CHANGE
    [call] = dialog.calls()
    assert call[-2] == ("Set up gex for use? It turns automatic updates off, removes snapd, upgrades 12 packages and installs libgl1. It does "
                        "not reboot.")


@waiting
def test_no_step_fetches_from_the_network_and_the_folders_path_is_in_no_script(site, answers, dialog):
    fresh(answers)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 0
    script = answers.sent(3)
    assert "apt-get update $apt" not in script
    assert [line for line in script.splitlines() if line.startswith("apt-get ") and "$apt" not in line and "$from" not in line] == []
    for number in (1, 2, 3, 4):
        assert "t7" not in answers.sent(number) and "$HOME" not in answers.sent(number) and "libgl1" not in answers.sent(number)


@waiting
def test_an_upgrade_alone_comes_from_the_folder(site, answers, dialog):
    answers.call(1, done(upgrades=0))
    answers.call(2, looked(upgrades=3))
    answers.call(3)
    answers.call(4, done())
    assert first_boot("--packages", FOLDER) == 0
    assert answers.sent(3) == (serverfirstboot.START + "packages=$1; shift\n" + SOURCE_STEP + "apt-get full-upgrade -y $apt >/dev/null\n"
                               + "echo '@@did@@ upgrade'\n")
    assert dialog.calls()[0][-2] == "Set up gex for use? It upgrades 3 packages. It does not reboot."


@waiting
def test_a_change_that_asks_apt_nothing_makes_no_source(site, answers, dialog):
    answers.call(1, facts(snapd="", kept_out="yes", upgrades=0))
    answers.call(2, looked(upgrades=0))
    answers.call(3)
    answers.call(4, done())
    assert first_boot("--packages", FOLDER) == 0
    script = answers.sent(3)
    assert script.startswith(serverfirstboot.START + "packages=$1; shift\n")
    assert ("mktemp" in script, "apt-get" in script, site.ssh_calls()[2][-1]) == (False, False, command(FOLDER))


@waiting
def test_a_firewall_program_that_is_missing_is_looked_for_and_comes_from_the_folder(site, answers, dialog):
    answers.call(1, with_ufw(done(), package=""))
    answers.call(2, looked("ufw", would=1, upgrades=0))
    answers.call(3)
    answers.call(4, with_ufw(done(), status="Status: active"))
    assert first_boot("--packages", FOLDER) == 0
    assert site.ssh_calls()[1][-1] == command(FOLDER, "ufw")
    script = answers.sent(3)
    assert script.index(SOURCE_STEP) < script.index("apt-get install -y ufw $apt >/dev/null\n") < script.index("ufw --force enable")


@waiting
def test_as_another_user_the_look_and_the_change_go_through_sudo(site, answers, dialog):
    as_user(site, "ana")
    fresh(answers)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 0
    calls = [call[-1] for call in site.ssh_calls()]
    assert calls[1:3] == [command(FOLDER, "libgl1", user="ana"), command(FOLDER, "libgl1", user="ana")]


@waiting
def test_upgrades_the_servers_own_lists_still_offer_are_not_said_afterwards(site, answers, dialog, capfd):
    fresh(answers, after=done(wanted=("libgl1 ii ",), upgrades=9))
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 0
    out = capfd.readouterr().out
    assert "still offered" not in out
    assert out.endswith(said("first-boot: done: upgraded, automatic updates off, snapd kept out, 1 package installed"))


@waiting
@pytest.mark.parametrize("which", ["the look", "the change"])
def test_the_scripts_are_right_for_sh(site, answers, dialog, which):
    fresh(answers)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 0
    checked = subprocess.run(["/bin/sh", "-n"], input=answers.sent(2 if which == "the look" else 3), capture_output=True, text=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, "")


# Refused after the look, before the OK: nothing is installed and nothing is changed.

def refused(site, dialog, capfd, *lines):
    out, err = capfd.readouterr()
    assert out == said("first-boot: Ubuntu 26.04.1 LTS")
    assert err == "".join(f"server-setup: gex: {line}\n" for line in lines)
    assert len(site.ssh_calls()) == 2 and dialog.calls() == []
    return True


@waiting
def test_a_folder_that_is_not_as_listed_is_refused_with_the_checks_own_words(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2, "@@check@@ 188\n", err=("server-setup: packages: libgl1_1.7.0-1_amd64.deb is listed and is not there\n"
                                           "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n"))
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 188
    assert refused(site, dialog, capfd, "first-boot: packages: libgl1_1.7.0-1_amd64.deb is listed and is not there",
                   "first-boot: packages: NOT as listed: 1 problem: nothing from this folder is to be installed",
                   f"first-boot: {FOLDER} on the server is not as listed: {NOTHING}")


@waiting
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_a_package_that_is_not_in_the_folder_is_named(site, answers, dialog, capfd, dry_run):
    answers.call(1, facts(wanted=("libgl1 ", "ffmpeg ")))
    answers.call(2, looked("libgl1", absent=("ffmpeg",)))
    assert first_boot("--package", "libgl1", "--package", "ffmpeg", "--packages", FOLDER, *dry_run) == 189
    assert refused(site, dialog, capfd, f"first-boot: not in {FOLDER} on the server, or something it needs is not: ffmpeg: {NOTHING}; make the "
                                        "folder again with it (server-setup packages fetch)")


@waiting
def test_a_look_that_fails_on_the_server_is_a_read_that_failed(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2, "", err="mktemp: failed to create directory\n", code=1)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 232
    assert refused(site, dialog, capfd, f"first-boot: the read failed (exit 1): mktemp: failed to create directory: the look at {FOLDER}; "
                                        f"{NOTHING}")


@waiting
def test_under_the_read_only_layer_it_is_refused_before_the_folder_is_looked_at(site, answers, dialog, capfd):
    answers.call(1, "@@layer@@ overlay\n" + facts(wanted=("libgl1 ",)))
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 244
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@waiting
def test_once_the_hold_is_on_it_is_refused_before_the_folder_is_looked_at(site, answers, dialog, capfd):
    answers.call(1, facts(hold="yes"))
    assert first_boot("--packages", FOLDER) == 231
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@waiting
def test_the_folders_index_that_cannot_be_read_at_the_change_is_the_step_named(site, answers, dialog, capfd):
    fresh(answers, change="@@did@@ updates\n")
    answers.call(3, "@@did@@ updates\n", err="E: Some index files failed to download.\n", code=100)
    assert first_boot("--package", "libgl1", "--packages", FOLDER) == 232
    assert capfd.readouterr().err == ("server-setup: gex: first-boot: reading the index of the folder of packages failed on the server (exit 100): "
                                      "E: Some index files failed to download.; done before it: updates; run first-boot again to go on\n")


# The command line.

@waiting
@pytest.mark.parametrize("folder", ["packages", "./packages", "~/t7/packages", "libgl1", ""])
def test_a_folder_that_is_not_a_whole_path_on_the_server_is_refused_before_any_call(site, answers, dialog, capfd, folder):
    assert first_boot("--packages", folder) == 2
    assert capfd.readouterr().err == "server-setup: --packages FOLDER is the folder's path on the server: it begins with /\n"
    assert site.ssh_calls() == []


def test_a_shortened_flag_is_refused(site, answers, dialog):
    assert first_boot("--packag", FOLDER) == 2
    assert site.ssh_calls() == []


@waiting
def test_the_help_names_the_flag(capfd):
    assert serversetup.main(["--help"]) == 0
    assert "server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--packages FOLDER] [--dry-run]\n" in capfd.readouterr().out
