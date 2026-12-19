"""Tier 2: server-setup first-boot against an invented server (qiang's Request 06 (b) and Request 11, item 1; Settled 147; PLAN.md
"server-setup first-boot"): a fresh Ubuntu server upgraded, its automatic updates off, snapd removed and kept out unless a snap needs it,
and the packages asked for installed. The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS); the OK's
dialog is the stand-in osascript. The answers are in the shape the Lima machine gave on 19 December 2026."""
import subprocess

import pytest
from test_server_driver import Dialog
from test_server_log import NOT_ANSWERING, Answers, as_user, said

from servertools import serversetup

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

UPDATES_FILE = "/etc/apt/apt.conf.d/99server-tools-no-updates"
SNAPD_FILE = "/etc/apt/preferences.d/server-tools-no-snapd"
TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer", "fwupd-refresh.timer", "motd-news.timer",
          "update-notifier-download.timer")


def facts(snapd="ii ", snaps=(), snap_list="read", kept_out="no", updates_file="no", timers=TIMERS, wanted=(), upgrades=9,
          hold="no", reboot="no", end=True):
    return "".join(f"{line}\n" for line in (
        "@@release@@ Ubuntu 26.04.1 LTS", f"@@hold@@ {hold}", f"@@snapd@@ {snapd}", f"@@snaplist@@ {snap_list}", "@@snaps@@", *snaps,
        f"@@keptout@@ {kept_out}", f"@@updatesfile@@ {updates_file}", "@@timers@@", *timers, "@@wanted@@", *wanted,
        f"@@upgrades@@ {upgrades}", f"@@reboot@@ {reboot}", *(["@@end@@"] if end else [])))


def done(**changes):
    """The server as first-boot leaves it."""
    return facts(**{"snapd": "", "kept_out": "yes", "updates_file": "yes", "timers": (), "upgrades": 0, **changes})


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


def first_boot(*args):
    return serversetup.main(["first-boot", *args], now=lambda: 1_800_000_000.0)


# The dry run: what it would do, and nothing sent but the read

def test_dry_run_says_each_step_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    assert first_boot("--package", "libgl1", "--dry-run") == 0
    assert capfd.readouterr() == (said(
        "first-boot: Ubuntu 26.04.1 LTS",
        f"first-boot: would turn automatic updates off: our file {UPDATES_FILE}, and 5 timers: {', '.join(TIMERS)}",
        f"first-boot: would remove snapd and keep it out (our file {SNAPD_FILE}): no snap needs it",
        "first-boot: would upgrade 9 packages (by the package lists as last fetched; it fetches them first)",
        "first-boot: would install 1 package: libgl1",
        "--dry-run: nothing was changed"), "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_the_read_changes_nothing_and_gives_the_packages_as_arguments(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ", "libstdc++6 ii ")))
    assert first_boot("--package", "libgl1", "--package", "libstdc++6", "--dry-run") == 0
    assert site.ssh_calls()[0][-1] == "sh -s -- libgl1 libstdc++6"
    script = answers.sent(1)
    assert "libgl1" not in script
    for word in ("purge", "apt-get install", "apt-get update", "disable", "apt-mark hold", "rm "):
        assert word not in script


def test_a_user_who_is_not_root_reads_through_sudo(site, answers, dialog, capfd):
    as_user(site, "ana")
    answers.call(1, facts())
    assert first_boot("--dry-run") == 0
    assert site.ssh_calls()[0][-1] == "sudo -n sh -s --"


def test_base_snaps_do_not_keep_snapd(site, answers, dialog, capfd):
    answers.call(1, facts(snaps=("core24", "snapd", "bare")))
    assert first_boot("--dry-run") == 0
    assert "first-boot: would remove snapd and keep it out" in capfd.readouterr().out


@pytest.mark.parametrize("snaps, words", [
    (("core22", "example-agent"), "the snap example-agent is installed"),
    (("example-agent", "another", "snapd"), "the snaps another, example-agent are installed")])
def test_snapd_is_left_when_another_snap_is_there(site, answers, dialog, capfd, snaps, words):
    answers.call(1, facts(snaps=snaps))
    assert first_boot("--dry-run") == 0
    out = capfd.readouterr().out
    assert (f"first-boot: note: snapd is left, since {words} (server-setup hold on holds its refreshes)\n" in out, "would remove" in out) \
        == (True, False)


def test_snapd_is_left_when_its_snaps_cannot_be_listed(site, answers, dialog, capfd):
    answers.call(1, facts(snap_list="failed"))
    assert first_boot("--dry-run") == 0
    out = capfd.readouterr().out
    assert ("first-boot: note: snapd is left, since its snaps could not be listed\n" in out, "would remove" in out) == (True, False)


def test_packages_there_already_are_not_installed_again(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ii ", "fio ", "cmake hi ")))
    assert first_boot("--package", "libgl1", "--package", "fio", "--package", "cmake", "--dry-run") == 0
    assert "first-boot: would install 1 package: fio\n" in capfd.readouterr().out


def test_nothing_left_to_do(site, answers, dialog, capfd):
    answers.call(1, done(wanted=("libgl1 ii ",), reboot="yes"))
    assert first_boot("--package", "libgl1") == 0
    assert capfd.readouterr() == (said(
        "first-boot: Ubuntu 26.04.1 LTS", "first-boot: note: a reboot is wanted",
        "first-boot: nothing to do: upgraded, automatic updates off, snapd kept out, 1 package installed"), "")
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


# The real thing

def test_it_asks_changes_and_reads_again(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2, "@@did@@ updates\n@@did@@ snapd\n@@did@@ upgrade\n@@did@@ packages\n")
    answers.call(3, done(wanted=("libgl1 ii ",), reboot="yes"))
    assert first_boot("--package", "libgl1") == 0
    out, err = capfd.readouterr()
    assert (out.endswith(said("first-boot: note: a reboot is wanted",
                              "first-boot: done: upgraded, automatic updates off, snapd kept out, 1 package installed")), err) == (True, "")
    [call] = dialog.calls()
    assert call[-2:] == [("Set up gex for use? It turns automatic updates off, removes snapd, upgrades 9 packages and installs libgl1. It "
                          "does not reboot."), "Set up"]
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s -- libgl1", "sh -s -- libgl1", "sh -s -- libgl1"]


def test_the_change_does_the_steps_in_order(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2)
    answers.call(3, done(wanted=("libgl1 ii ",)))
    first_boot("--package", "libgl1")
    script = answers.sent(2)
    places = [script.index(words) for words in (
        UPDATES_FILE, "systemctl disable --now apt-daily.timer", "apt-get update", "apt-get purge -y snapd", SNAPD_FILE,
        "full-upgrade", 'apt-get install -y "$@"')]
    assert (places, script.startswith("set -eu\n")) == (sorted(places), True)
    assert 'APT::Periodic::Unattended-Upgrade "0";' in script
    assert "Pin-Priority: -10" in script
    assert "libgl1" not in script
    for word in ("reboot", "autoremove", "apt-mark"):
        assert word not in script


def test_only_the_steps_wanted_are_in_the_change(site, answers, dialog, capfd):
    answers.call(1, done(upgrades=2))
    answers.call(2)
    answers.call(3, done())
    assert first_boot() == 0
    script = answers.sent(2)
    assert ("full-upgrade" in script, "purge" in script, "disable" in script, "apt-get install" in script) == (True, False, False, False)
    assert dialog.calls()[0][-2] == "Set up gex for use? It upgrades 2 packages. It does not reboot."


def test_the_script_for_a_snap_that_stays_leaves_snapd(site, answers, dialog, capfd):
    answers.call(1, facts(snaps=("example-agent",)))
    answers.call(2)
    answers.call(3, done(snapd="ii ", kept_out="no", snaps=("example-agent",)))
    assert first_boot() == 0
    assert ("purge" in answers.sent(2), SNAPD_FILE in answers.sent(2)) == (False, False)
    assert capfd.readouterr().out.endswith(said("first-boot: done: upgraded, automatic updates off, snapd left"))


@pytest.mark.parametrize("reading", [False, True])
def test_the_scripts_are_right_for_sh(site, answers, dialog, capfd, reading):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2)
    answers.call(3, done(wanted=("libgl1 ii ",)))
    first_boot("--package", "libgl1")
    checked = subprocess.run(["/bin/sh", "-n"], input=answers.sent(1 if reading else 2), capture_output=True, text=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, "")


# Refusals and failures

def test_refused_once_the_hold_is_on(site, answers, dialog, capfd):
    answers.call(1, facts(hold="yes"))
    assert first_boot() == 231
    assert capfd.readouterr() == ("", said(
        "first-boot: the hold is on, so this is no longer a first boot: use server-setup update; nothing was changed"))
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@pytest.mark.parametrize("out, err, code, words", [
    ("", "execution error: User canceled. (-128)\n", 1, "the dialog was cancelled"),
    ("button returned:, gave up:true\n", "", 0, "nobody answered the dialog in 5 minutes")])
def test_not_approved(site, answers, dialog, capfd, out, err, code, words):
    answers.call(1, facts())
    dialog.answer(out, err, code)
    assert first_boot() == 233
    assert capfd.readouterr().err == said(f"first-boot: not approved ({words}): nothing was changed")
    assert len(site.ssh_calls()) == 1


def test_a_step_that_fails_is_named_with_what_was_done_before_it(site, answers, dialog, capfd):
    answers.call(1, facts())
    answers.call(2, "@@did@@ updates\n@@did@@ fetch\n@@did@@ snapd\n", "Reading...\nE: Failed to fetch http://example.invalid/x.deb\n\n", 100)
    assert first_boot() == 232
    assert capfd.readouterr().err == said(
        "first-boot: the upgrade failed on the server (exit 100): E: Failed to fetch http://example.invalid/x.deb; done before it: updates, "
        "fetch, snapd; run first-boot again to go on")


def test_a_first_step_that_fails_says_nothing_was_done(site, answers, dialog, capfd):
    answers.call(1, facts())
    answers.call(2, code=1)
    assert first_boot() == 232
    assert capfd.readouterr().err == said(
        "first-boot: turning automatic updates off failed on the server (exit 1): it said nothing; done before it: nothing; run first-boot "
        "again to go on")


def test_a_change_that_did_not_take_is_said(site, answers, dialog, capfd):
    answers.call(1, facts(wanted=("libgl1 ",)))
    answers.call(2)
    answers.call(3, facts(upgrades=3, updates_file="yes", timers=("motd-news.timer",), wanted=("libgl1 ",)))
    assert first_boot("--package", "libgl1") == 232
    assert capfd.readouterr().err == said(
        "first-boot: not as asked afterwards: the timer motd-news.timer is still on; snapd is still there; libgl1 is not installed")


def test_upgrades_still_offered_afterwards_are_a_note(site, answers, dialog, capfd):
    answers.call(1, facts())
    answers.call(2)
    answers.call(3, done(upgrades=3))
    assert first_boot() == 0
    assert "first-boot: note: 3 upgrades are still offered: run first-boot again, or leave them\n" in capfd.readouterr().out


def test_a_read_cut_short_is_not_believed(site, answers, dialog, capfd):
    answers.call(1, facts(end=False), "sudo: a password is required\n", 1)
    assert first_boot() == 232
    assert capfd.readouterr() == ("", said(
        "first-boot: the read failed on the server (exit 1): sudo: a password is required; nothing was changed"))


def test_a_server_that_does_not_answer(site, answers, dialog, capfd):
    answers.call(1, code=255)
    assert first_boot() == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_a_connection_lost_during_the_change(site, answers, dialog, capfd):
    answers.call(1, facts())
    answers.call(2, code=255)
    assert first_boot() == 203
    assert capfd.readouterr().err == said(
        "first-boot: the server stopped answering during the change: it may still be going on; run first-boot --dry-run in a few minutes")


@pytest.mark.parametrize("bad", ["two words", "-y", "a;b", "$(x)", "Ünicode", ""])
def test_a_package_name_that_is_none_is_refused_before_any_call(site, answers, dialog, capfd, bad):
    assert first_boot(f"--package={bad}") == 2
    assert capfd.readouterr().err == f"server-setup: --package: '{bad}' is not a package name\n"
    assert site.ssh_calls() == []


def test_a_shortened_flag_is_refused(site, answers, dialog, capfd):
    assert first_boot("--pack", "libgl1") == 2
    assert "unrecognized arguments: --pack" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_help_names_the_verb_and_its_exit_codes(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "first-boot [--package NAME]... [--dry-run]" in out
    for code in ("231", "232", "233"):
        assert f"  {code}  first-boot" in out
