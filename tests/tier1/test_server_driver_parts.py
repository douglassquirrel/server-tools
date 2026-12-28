"""Tier 1: server-setup driver's pure parts: reading the server's answer, a driver's facts and state, the choice, and
the install's script (Miao task 65a; PLAN.md "server-setup", "Phase 2", 2b). The answers are invented, in the form
seen on aws on 12 December 2026."""
import shlex

import pytest

from servertools import serverdriver

OFFERED = ["nvidia-driver-595-server-open, (kernel modules provided by linux-modules-nvidia-595-server-open-aws)",
           "nvidia-driver-620-server-open, (kernel modules provided by linux-modules-nvidia-620-server-open-aws)",
           "nvidia-driver-580-server-open, (kernel modules provided by linux-modules-nvidia-580-server-open-aws)",
           "nvidia-driver-595-server, (kernel modules provided by linux-modules-nvidia-595-server-aws)",
           "nvidia-driver-620-open, (kernel modules provided by linux-modules-nvidia-620-open-aws)",
           "nvidia-driver-580, (kernel modules provided by linux-modules-nvidia-580-aws)"]
HOLD = "@@next@@ 7.0.0-1021-aws\n@@packages@@\nnvidia-utils-595-server hi \n@@kernel@@\n@@held@@\nnvidia-utils-595-server\n@@file@@ none\n"


def answer(tool=True, offered=tuple(OFFERED), running="595.112.07",
           installed=("nvidia-headless-no-dkms-595-server-open hi ",), card=(), hold=HOLD):
    """The driver read's answer as the server prints it, hold's own read after it."""
    text = f"@@tool@@ {'yes' if tool else 'no'}\n" + "".join(f"{o}\n" for o in offered)
    text += f"@@running@@ {running}\n@@installed@@\n" + "".join(f"{i}\n" for i in installed)
    return text + "@@card@@\n" + "".join(f"{c}\n" for c in card) + hold


# read_drivers

def test_reads_each_part_and_stops_at_holds_read():
    facts = serverdriver.read_drivers(answer(installed=("nvidia-headless-no-dkms-595-server-open hi ",
                                                        "nvidia-driver-580 un "), card=("4242", "4343")))
    assert facts == {
        "tool": True,
        "offered": [("nvidia-driver-595-server-open", "linux-modules-nvidia-595-server-open-aws"),
                    ("nvidia-driver-620-server-open", "linux-modules-nvidia-620-server-open-aws"),
                    ("nvidia-driver-580-server-open", "linux-modules-nvidia-580-server-open-aws"),
                    ("nvidia-driver-595-server", "linux-modules-nvidia-595-server-aws"),
                    ("nvidia-driver-620-open", "linux-modules-nvidia-620-open-aws"),
                    ("nvidia-driver-580", "linux-modules-nvidia-580-aws")],
        "running": "595.112.07",
        "installed": ["nvidia-headless-no-dkms-595-server-open"],
        "card": ["4242", "4343"]}


def test_no_tool_no_driver_running_and_none_offered():
    facts = serverdriver.read_drivers(answer(tool=False, offered=(), running="", installed=()))
    assert facts == {"tool": False, "offered": [], "running": "", "installed": [], "card": []}


def test_an_offered_line_without_modules_and_one_not_a_name():
    facts = serverdriver.read_drivers(answer(offered=["nvidia-driver-595-server-open", "$(reboot), (x)", "",
                                                      "ERROR:root:aplay command not found"]))
    assert facts["offered"] == [("nvidia-driver-595-server-open", "")]


def test_lines_of_holds_read_are_never_taken_for_the_card_or_installed():
    facts = serverdriver.read_drivers(answer(hold=HOLD + "nvidia-headless-no-dkms-620-server-open hi \n4444\n"))
    assert facts["card"] == [] and facts["installed"] == ["nvidia-headless-no-dkms-595-server-open"]


# driver_facts

@pytest.mark.parametrize("name, suffix, branch, is_open, utils", [
    ("nvidia-driver-595-server-open", "595-server-open", "595", True, "nvidia-utils-595-server"),
    ("nvidia-driver-595-server", "595-server", "595", False, "nvidia-utils-595-server"),
    ("nvidia-driver-620-open", "620-open", "620", True, "nvidia-utils-620"),
    ("nvidia-driver-580", "580", "580", False, "nvidia-utils-580")])
def test_a_drivers_facts_from_its_name(name, suffix, branch, is_open, utils):
    assert serverdriver.driver_facts(name) == {"suffix": suffix, "branch": branch, "open": is_open, "utils": utils}


# driver_state

def test_a_driver_installed_by_its_headless_package_and_running_by_its_branch():
    facts = serverdriver.read_drivers(answer())
    assert serverdriver.driver_state(facts, "nvidia-driver-595-server-open") == "installed, running 595.112.07"
    assert serverdriver.driver_state(facts, "nvidia-driver-620-server-open") == ""


def test_installed_but_not_running_and_installed_by_its_own_name():
    facts = serverdriver.read_drivers(answer(running="", installed=("nvidia-driver-620-open ii ",)))
    assert serverdriver.driver_state(facts, "nvidia-driver-620-open") == "installed"
    facts = serverdriver.read_drivers(answer(running="620.10.01", installed=("nvidia-driver-620-open ii ",)))
    assert serverdriver.driver_state(facts, "nvidia-driver-620-open") == "installed, running 620.10.01"


def test_a_driver_not_installed_is_not_running_whatever_runs():
    facts = serverdriver.read_drivers(answer(installed=("nvidia-driver-595-server-open un ",)))
    assert serverdriver.driver_state(facts, "nvidia-driver-595-server-open") == ""


# choose

def test_without_a_name_the_installed_open_driver_comes_first():
    whole = ("nvidia-headless-no-dkms-595-server-open hi ", "linux-modules-nvidia-595-server-open-aws hi ", "nvidia-utils-595-server hi ")
    facts = serverdriver.read_drivers(answer(installed=whole))
    assert serverdriver.choose(facts, None) == ("nvidia-driver-595-server-open", "installed already")


def test_without_a_name_or_one_installed_the_newest_server_open_by_branch():
    facts = serverdriver.read_drivers(answer(running="", installed=()))
    assert serverdriver.choose(facts, None) == ("nvidia-driver-620-server-open", "the newest -server-open offered")


def test_an_installed_driver_not_open_is_passed_over():
    facts = serverdriver.read_drivers(answer(installed=("nvidia-headless-no-dkms-595-server hi ",)))
    assert serverdriver.choose(facts, None) == ("nvidia-driver-620-server-open", "the newest -server-open offered")


def test_with_no_server_open_offered_there_is_none_to_choose():
    facts = serverdriver.read_drivers(answer(offered=OFFERED[3:], installed=()))
    assert serverdriver.choose(facts, None) == (None, "no -server-open driver is offered: name one with --driver")


def test_a_name_given_offered_and_open_is_taken():
    facts = serverdriver.read_drivers(answer())
    assert serverdriver.choose(facts, "nvidia-driver-620-open") == ("nvidia-driver-620-open", "named with --driver")


@pytest.mark.parametrize("wanted, words", [
    ("nvidia-driver-999-server-open",
     "nvidia-driver-999-server-open is not offered here: server-setup driver list says what is"),
    ("it's; reboot", "it's; reboot is not offered here: server-setup driver list says what is"),
    ("nvidia-driver-595-server", "nvidia-driver-595-server is not an open driver: the card needs the open kernel module")])
def test_a_name_not_offered_or_not_open_is_refused(wanted, words):
    assert serverdriver.choose(serverdriver.read_drivers(answer()), wanted) == (None, words)


# install_script

def test_the_install_script_is_ubuntus_own_install_then_the_utils():
    assert serverdriver.install_script("595-server-open", "nvidia-utils-595-server") == (
        "ubuntu-drivers install --gpgpu nvidia:595-server-open && DEBIAN_FRONTEND=noninteractive apt-get install -y "
        "nvidia-utils-595-server\n")


def test_the_install_script_quotes_what_it_is_given():
    script = serverdriver.install_script("5 9'5", "$(x)")
    assert script == (f"ubuntu-drivers install --gpgpu {shlex.quote('nvidia:5 9' + chr(39) + '5')} && "
                      f"DEBIAN_FRONTEND=noninteractive apt-get install -y {shlex.quote('$(x)')}\n")


# the read and the dialog

def test_the_read_asks_for_each_part_reads_only_and_ends_with_holds_read():
    read = serverdriver.READ
    for part in ("@@tool@@", "@@running@@", "@@installed@@", "@@card@@", "ubuntu-drivers list --gpgpu",
                 "/proc/driver/nvidia/version", "nvidia-smi --query-compute-apps=pid --format=csv,noheader"):
        assert part in read
    assert read.endswith("; " + serverdriver.serverhold.READ)
    own = read[:-len(serverdriver.serverhold.READ)]
    for change in ("ubuntu-drivers install", "apt-get", "apt-mark", "rm ", "mv ", " > "):
        assert change not in own


def test_the_dialog_is_aws_servers_with_cancel_the_default():
    assert serverdriver.DIALOG == [
        "on run argv",
        ('display dialog (item 1 of argv) buttons {"Cancel", (item 2 of argv)} default button "Cancel" cancel button '
        '"Cancel" with icon caution giving up after 300'),
        "end run"]
    assert serverdriver.TIME_LIMIT == 120 and serverdriver.INSTALL_TIME_LIMIT == 1800


# with --packages FOLDER: the read's own line when apt cannot read the folder's index, and the install's script from the folder

def test_reads_the_line_that_says_apt_could_not_read_the_folders_index():
    facts = serverdriver.read_drivers("@@index@@ E: Some index files failed to download.\n" + answer())
    assert facts["index"] == "E: Some index files failed to download." and len(facts["offered"]) == 6
    assert "index" not in serverdriver.read_drivers(answer())


def test_the_install_script_from_a_folder_quotes_what_it_is_given_and_never_names_the_folder():
    script = serverdriver.install_script("5 9'5", "$(x)", True)
    assert script.startswith("packages=$1\n") and 'ln -s "$packages" "$one/from"\n' in script
    assert script.endswith(f"update >/dev/null && ubuntu-drivers install --gpgpu {shlex.quote('nvidia:5 9' + chr(39) + '5')} && "
                           f"DEBIAN_FRONTEND=noninteractive apt-get install -y {shlex.quote('$(x)')}\n")
