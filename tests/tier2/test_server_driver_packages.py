"""Tier 2: `server-setup driver install --packages FOLDER`: the NVIDIA driver and its utilities installed from a folder of packages on the server (a
drive plugged into it) and from nowhere else, with no network (PLAN.md, "Packages from a drive"; Settled 219, 222). The read is sent as a script
with the folder as its argument, so that `ubuntu-drivers list` is asked with the folder as apt's only source (through APT_CONFIG, which names a
file in a temporary folder): the driver chosen is one the folder offers. Then one more ssh call looks at the folder
(test_server_log_on_packages.py says how): it must be as listed and hold the driver's packages. The install gives ubuntu-drivers, and the apt-get
it starts, that folder as their only source. The folder's path goes to the server as an argument, never in a script.

The stand-in ssh answers each call in turn and keeps what each was sent (as in test_server_driver.py). Three tests run the read's script and the
install's script themselves, here, against the stand-in apt-get and ubuntu-drivers of tests/stubs/packages. The folder's path has a space, an
apostrophe and a $."""
import importlib
import subprocess
from pathlib import Path

import pytest
from conftest import STUBS
from test_server_driver import AFTER, FRESH, HOLD_ON, OFFERED, Answers, Dialog, read_answer, said
from test_server_log import as_user
from test_server_log_on_packages import FOLDER, SOURCE, command, look_script

from servertools import serverdriver, serverplace, servers, serversetup

NOT_LISTED, NOT_THERE = 188, 189
AS_LISTED = "43 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)"
NOTHING = "nothing was installed, nothing was changed"
NAMES = ("nvidia-headless-no-dkms-620-server-open", "linux-modules-nvidia-620-server-open-aws", "nvidia-utils-620-server")
ALONE = f"from {FOLDER} on the server alone"
WORDS = f"Install the NVIDIA driver nvidia-driver-620-server-open on gex, {ALONE}? The card changes to it at the next reboot."
HINT = ("it offers a driver only when the folder holds the driver's own package (nvidia-driver-NAME: name it to server-setup packages fetch as "
        "well) and the driver is for this card")
# The file APT_CONFIG names: the options SOURCE gives apt-get on its command line, for a program that starts apt itself.
CONFIG = ['cat > "$one/apt.conf" <<SERVER_TOOLS_APT_ENDS', 'Dir::Etc::sourcelist "$one/only.list";', 'Dir::Etc::sourceparts "-";',
          'Dir::State::lists "$one/lists";', 'Dir::Cache "$one/cache";', 'Acquire::Languages "none";', 'APT::Sandbox::User "root";',
          "SERVER_TOOLS_APT_ENDS"]
WITH = 'APT_CONFIG="$one/apt.conf"'
INDEX = "apt-get -q -o APT::Update::Error-Mode=any update"


def read_script():
    """Today's read, begun by the folder made apt's only source, with `ubuntu-drivers list` (and nothing else of the read) given it."""
    today = "ubuntu-drivers list --gpgpu 2>&1 1>&3"
    assert serverdriver.READ.count(today) == 1
    lines = ["packages=$1", *SOURCE, *CONFIG,
             f'if ! {WITH} {INDEX} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi',
             serverdriver.READ.replace(today, f"{WITH} {today}")]
    return "\n".join(lines) + "\n"


def install_script(suffix="620-server-open", utils="nvidia-utils-620-server"):
    """Today's install, begun by the folder made apt's only source for every program the script starts."""
    lines = ["packages=$1", *SOURCE, *CONFIG, f"export {WITH}",
             f"{INDEX} >/dev/null && ubuntu-drivers install --gpgpu nvidia:{suffix} && DEBIAN_FRONTEND=noninteractive apt-get install -y {utils}"]
    return "\n".join(lines) + "\n"


def looked(*there, absent=(), would=14):
    lines = [f"server-setup: packages: {AS_LISTED}", "@@check@@ 0", *(f"@@there@@ {name}" for name in there),
             *(f"@@absent@@ {name}" for name in absent), f"@@would@@ {would}", "@@upgrades@@ 0"]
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
    return Dialog(folder)


def driver(site, wanted=None, dry_run=False, folder=FOLDER):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverdriver.driver(settings, server, "gex", "install", wanted, dry_run, folder)


def fresh(answers, first=None, second=None, after=AFTER):
    """A server with no driver: the read from the folder, the look, the install, the read again."""
    answers.call(1, read_answer(**FRESH) if first is None else first)
    answers.call(2, looked(*NAMES) if second is None else second)
    answers.call(3)
    answers.call(4, after)


# The read from the folder, the look, the install from the folder alone, the read again.

def test_it_reads_from_the_folder_looks_asks_installs_from_it_alone_and_reads_again(site, answers, dialog, capfd):
    fresh(answers)
    assert driver(site) == 0
    assert capfd.readouterr() == (said(
        f"driver install: {FOLDER} on the server: {AS_LISTED}",
        "driver install: installed nvidia-driver-620-server-open and nvidia-utils-620-server",
        "driver install: reboot for the new driver, then server-setup check, then server-setup hold on"), "")
    assert [call[-1] for call in site.ssh_calls()] == [command(FOLDER), command(FOLDER, *NAMES), command(FOLDER), serverdriver.READ]
    assert (answers.sent(1), answers.sent(2), answers.sent(3), answers.sent(4)) == (read_script(), look_script(), install_script(), "")
    [call] = dialog.calls()
    assert call[-2:] == [WORDS, "Install"]


def test_the_folders_path_is_in_no_script_only_an_argument(site, answers, dialog):
    fresh(answers)
    assert driver(site) == 0
    for number in (1, 2, 3):
        assert "t7" not in answers.sent(number) and "$HOME" not in answers.sent(number)


def test_as_another_user_the_read_is_as_that_user_and_the_look_and_install_go_through_sudo(site, answers, dialog):
    as_user(site, "ana")
    fresh(answers)
    assert driver(site) == 0
    calls = [call[-1] for call in site.ssh_calls()]
    assert calls[:3] == [command(FOLDER), command(FOLDER, *NAMES, user="ana"), command(FOLDER, user="ana")]


def test_a_driver_named_is_looked_for_and_installed_from_the_folder(site, answers, dialog):
    names = ("nvidia-headless-no-dkms-620-open", "linux-modules-nvidia-620-open-aws", "nvidia-utils-620")
    fresh(answers, second=looked(*names), after=read_answer(installed=("nvidia-headless-no-dkms-620-open ii ",)))
    assert driver(site, "nvidia-driver-620-open") == 0
    assert site.ssh_calls()[1][-1] == command(FOLDER, *names)
    assert answers.sent(3) == install_script("620-open", "nvidia-utils-620")


def test_a_driver_offered_with_no_modules_package_is_looked_for_without_one(site, answers, dialog):
    offered = ("nvidia-driver-620-server-open", "nvidia-driver-595-server-open, (kernel modules provided by None)")
    names = (NAMES[0], NAMES[2])
    fresh(answers, first=read_answer(offered=offered, **FRESH), second=looked(*names))
    assert driver(site) == 0
    assert site.ssh_calls()[1][-1] == command(FOLDER, *names)


def test_dry_run_reads_and_looks_says_from_where_and_changes_nothing(site, answers, dialog, capfd):
    fresh(answers)
    assert driver(site, dry_run=True) == 0
    assert capfd.readouterr() == (said(
        f"driver install: {FOLDER} on the server: {AS_LISTED}",
        f"driver install: would install nvidia-driver-620-server-open and nvidia-utils-620-server, {ALONE} (14 packages with what they need; "
        "ubuntu-drivers install --gpgpu nvidia:620-server-open, then apt-get install -y nvidia-utils-620-server)",
        "--dry-run: nothing was changed"), "")
    assert [call[-1] for call in site.ssh_calls()] == [command(FOLDER), command(FOLDER, *NAMES)]
    assert dialog.calls() == []


def test_dry_run_of_one_package_says_one(site, answers, dialog, capfd):
    fresh(answers, second=looked(*NAMES, would=1))
    assert driver(site, dry_run=True) == 0
    assert f"{ALONE} (1 package with what it needs; ubuntu-drivers install" in capfd.readouterr().out


@pytest.mark.parametrize("which", [1, 3])
def test_the_scripts_are_right_for_sh(site, answers, dialog, which):
    fresh(answers)
    assert driver(site) == 0
    checked = subprocess.run(["/bin/sh", "-n"], input=answers.sent(which), capture_output=True, text=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, "")


# Refused at the read: one call, nothing looked at, nothing installed.

def refused(site, dialog, capfd, *lines, calls=1, out=""):
    assert capfd.readouterr() == (out, "".join(f"server-setup: gex: {line}\n" for line in lines))
    assert len(site.ssh_calls()) == calls and dialog.calls() == []
    return True


def test_an_index_apt_cannot_read_at_the_read_is_refused_with_apts_last_words(site, answers, dialog, capfd):
    answers.call(1, "@@index@@ E: Some index files failed to download.\n" + read_answer(offered=(), **FRESH))
    assert driver(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"driver install: apt cannot read the index of {FOLDER} on the server (E: Some index files failed to "
                                        f"download.): {NOTHING}")


def test_under_the_read_only_layer_it_is_refused_before_anything_is_said_of_the_folder(site, answers, dialog, capfd):
    answers.call(1, "@@index@@ E: Some index files failed to download.\n@@layer@@ overlay\n" + read_answer(offered=(), **FRESH))
    assert driver(site) == 244
    assert refused(site, dialog, capfd, f"driver install: {serverplace.LAYERED}")
    assert site.ssh_calls()[0][-1] == command(FOLDER)


def test_a_folder_that_offers_no_driver_is_210_and_says_what_a_folder_must_hold(site, answers, dialog, capfd):
    answers.call(1, read_answer(offered=(), **FRESH))
    assert driver(site) == 210
    assert refused(site, dialog, capfd, f"driver install: from {FOLDER} on the server ubuntu-drivers offers no driver: {HINT}; {NOTHING}")


def test_a_driver_named_that_the_folder_does_not_offer_is_210_with_what_it_does_offer(site, answers, dialog, capfd):
    answers.call(1, read_answer(offered=tuple(OFFERED[:2]), **FRESH))
    assert driver(site, "nvidia-driver-999-server-open") == 210
    assert refused(site, dialog, capfd, f"driver install: from {FOLDER} on the server ubuntu-drivers offers nvidia-driver-595-server-open, "
                                        f"nvidia-driver-620-server-open, not nvidia-driver-999-server-open: {HINT}; {NOTHING}")


@pytest.mark.parametrize("wanted, offered, words", [
    ("nvidia-driver-595-server", tuple(OFFERED), "nvidia-driver-595-server is not an open driver: the card needs the open kernel module"),
    (None, tuple(OFFERED[2:3]), "no -server-open driver is offered: name one with --driver")])
def test_a_choice_refused_for_another_reason_is_210_in_todays_words(site, answers, dialog, capfd, wanted, offered, words):
    answers.call(1, read_answer(offered=offered, **FRESH))
    assert driver(site, wanted) == 210
    assert refused(site, dialog, capfd, words)
    assert site.ssh_calls()[0][-1] == command(FOLDER)


@pytest.mark.parametrize("first, code", [(read_answer(hold=HOLD_ON, **FRESH), 209), (read_answer(card=("4242",), **FRESH), 212),
                                         (read_answer(tool=False, offered=(), **FRESH), 211)])
def test_the_hold_the_card_and_a_missing_ubuntu_drivers_refuse_before_the_folder_is_looked_at(site, answers, dialog, capfd, first, code):
    answers.call(1, first)
    assert driver(site) == code
    assert [call[-1] for call in site.ssh_calls()] == [command(FOLDER)] and dialog.calls() == []


def test_a_driver_installed_already_takes_nothing_from_the_folder(site, answers, dialog, capfd):
    answers.call(1, read_answer())
    assert driver(site) == 0
    assert refused(site, dialog, capfd, out=said("driver install: nvidia-driver-595-server-open is installed already: nothing was installed"))
    assert site.ssh_calls()[0][-1] == command(FOLDER)


# Refused after the look: nothing is installed, nothing is changed, and the OK is not asked.

def test_a_folder_that_is_not_as_listed_is_refused_with_the_checks_own_words(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(2, "@@check@@ 188\n", err=("server-setup: packages: nvidia-utils-620-server_620.70.06_amd64.deb is not the file listed: its "
                                           "SHA-256 is different\n"
                                           "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n"))
    assert driver(site) == NOT_LISTED
    assert refused(site, dialog, capfd,
                   "driver install: packages: nvidia-utils-620-server_620.70.06_amd64.deb is not the file listed: its SHA-256 is different",
                   "driver install: packages: NOT as listed: 1 problem: nothing from this folder is to be installed",
                   f"driver install: {FOLDER} on the server is not as listed: {NOTHING}", calls=2)


@pytest.mark.parametrize("dry_run", [False, True])
def test_a_package_of_the_driver_that_is_not_in_the_folder_is_named(site, answers, dialog, capfd, dry_run):
    answers.call(1, read_answer(**FRESH))
    answers.call(2, looked(NAMES[0], absent=NAMES[1:], would=0))
    assert driver(site, dry_run=dry_run) == NOT_THERE
    assert refused(site, dialog, capfd, f"driver install: not in {FOLDER} on the server, or something it needs is not: {NAMES[1]}, {NAMES[2]}: "
                                        f"{NOTHING}; make the folder again with it (server-setup packages fetch)", calls=2)


def test_a_look_that_fails_on_the_server_is_a_folder_that_cannot_be_checked(site, answers, dialog, capfd):
    as_user(site, "ana")
    answers.call(1, read_answer(**FRESH))
    answers.call(2, "", err="sudo: a password is required\n", code=1)
    assert driver(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"driver install: the read failed (exit 1): sudo: a password is required: the look at {FOLDER}; "
                                        f"{NOTHING}", calls=2)


def test_a_server_that_stops_answering_at_the_look_is_203(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(2, "", err="ssh: connect to host 203.0.113.7 port 22: Connection refused\n", code=255)
    assert driver(site) == 203
    assert len(site.ssh_calls()) == 2 and dialog.calls() == []


# After the look: the OK, and an install that fails.

def test_not_approved_is_213_after_the_look_and_installs_nothing(site, answers, dialog, capfd):
    fresh(answers)
    dialog.answer("", "execution error: User cancelled. (-128)\n", 1)
    assert driver(site) == 213
    assert capfd.readouterr() == (said(f"driver install: {FOLDER} on the server: {AS_LISTED}"),
                                  "server-setup: gex: not approved: the dialog was cancelled; nothing was installed\n")
    assert len(site.ssh_calls()) == 2


def test_an_install_from_the_folder_that_fails_is_214_with_its_last_words(site, answers, dialog, capfd):
    fresh(answers)
    answers.call(3, err="E: Unable to locate package nvidia-driver-lrm-620-server-open\n", code=100)
    assert driver(site) == 214
    assert capfd.readouterr().err == ("server-setup: gex: driver install: the install failed on the server (exit 100): E: Unable to locate package "
                                      "nvidia-driver-lrm-620-server-open\n")
    assert len(site.ssh_calls()) == 3


def test_without_the_folder_the_read_and_the_install_are_todays(site, answers, dialog):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, AFTER)
    settings = servers.read_settings(site.settings, "server-setup")
    assert serverdriver.driver(settings, servers.check_server(settings, "gex", "server-setup"), "gex", "install") == 0
    assert [call[-1] for call in site.ssh_calls()] == [serverdriver.READ, "sh -s", serverdriver.READ]
    assert answers.sent(1) == "" and "APT_CONFIG" not in answers.sent(2)


# The read's script and the install's script, run here against the stand-in apt-get and ubuntu-drivers: the shell is not only compared, it is run.

@pytest.fixture
def world(tmp_path, monkeypatch):
    """The stand-ins' world, and a folder (the stand-ins never open it: the scripts only link to it)."""
    world = tmp_path / "world"
    (world / "pool").mkdir(parents=True)
    (world / "pool" / "nvidia-utils-620-server_620.70.06_amd64.deb").write_bytes(b"nvidia-utils-620-server, invented\n")
    (world / "drivers").write_text(f"{OFFERED[1]}\n", encoding="utf-8")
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


def config_seen(world):
    """The file APT_CONFIG named, as a stand-in found it, with the temporary folder's own name taken out."""
    text = (world / "config-seen").read_text(encoding="utf-8")
    one = text.split('"')[1][:-len("/only.list")]
    assert one.startswith("/tmp/server-tools-packages.")
    return text.replace(one, "$one")


def test_the_read_run_here_asks_ubuntu_drivers_with_the_folder_as_apts_only_source(world):
    folder, world = world
    done = run_here(importlib.import_module("servertools.serverdriver").read_script(), folder)
    assert f"@@tool@@ yes\n{OFFERED[1]}\n@@running@@ \n@@installed@@\n@@card@@\n" in done.stdout and "@@index@@" not in done.stdout
    assert config_seen(world) == "".join(f"{line}\n" for line in CONFIG[1:-1])
    source = (world / "sources-seen").read_text(encoding="utf-8")
    assert source.startswith("deb [trusted=yes] file:/tmp/server-tools-packages.") and source.endswith("/from ./\n")
    assert (world / "configured").read_text(encoding="utf-8") == "apt-get\nubuntu-drivers\n"      # these two were given the file, and nothing else was
    calls = (world / "calls").read_text(encoding="utf-8")
    assert "ubuntu-drivers\n  list\n  --gpgpu\n" in calls and str(folder) not in calls


def test_the_read_run_here_says_when_apt_cannot_read_the_folders_index_and_reads_on(world):
    folder, world = world
    (world / "update.code").write_text("100", encoding="utf-8")
    (world / "update.err").write_text("E: Failed to fetch the index\nE: Some index files failed to download.\n", encoding="utf-8")
    done = run_here(importlib.import_module("servertools.serverdriver").read_script(), folder)
    assert done.stdout.startswith("@@index@@ E: Some index files failed to download.\n") and "@@tool@@ yes\n" in done.stdout


def test_the_install_run_here_gives_every_program_it_starts_the_folder_as_apts_only_source(world):
    folder, world = world
    script = importlib.import_module("servertools.serverdriver").install_script("620-server-open", "nvidia-utils-620-server", True)
    done = run_here(script, folder)
    assert (done.returncode, done.stderr) == (0, "")
    assert (world / "configured").read_text(encoding="utf-8") == "apt-get\nubuntu-drivers\napt-get\n"
    assert config_seen(world) == "".join(f"{line}\n" for line in CONFIG[1:-1])
    calls = (world / "calls").read_text(encoding="utf-8")
    assert calls == ("apt-get\n  -q\n  -o\n  APT::Update::Error-Mode=any\n  update\nubuntu-drivers\n  install\n  --gpgpu\n  nvidia:620-server-open\n"
                     "apt-get\n  install\n  -y\n  nvidia-utils-620-server\n")


@pytest.mark.parametrize("step, code, then", [("update", 100, "apt-get\n"), ("ubuntu-drivers", 1, "apt-get\nubuntu-drivers\n")])
def test_the_install_run_here_stops_at_the_step_that_fails_with_its_exit_code(world, step, code, then):
    folder, world = world
    (world / f"{step}.code").write_text(str(code), encoding="utf-8")
    (world / f"{step}.err").write_text("E: it failed\n", encoding="utf-8")
    script = importlib.import_module("servertools.serverdriver").install_script("620-server-open", "nvidia-utils-620-server", True)
    done = run_here(script, folder)
    assert (done.returncode, done.stderr) == (code, "E: it failed\n")
    assert (world / "configured").read_text(encoding="utf-8") == then


# The command line.

@pytest.fixture
def handed(site, monkeypatch):
    found = []
    monkeypatch.setattr(serverdriver, "driver", lambda *args: found.append(args[2:]) or 0)
    return found


def setup(*args):
    return serversetup.main(list(args), now=lambda: 1_800_000_000.0)


def test_driver_install_hands_the_folder_over(handed):
    assert setup("driver", "install", "--packages", FOLDER, "--driver", "nvidia-driver-620-open", "--dry-run") == 0
    assert handed == [("gex", "install", "nvidia-driver-620-open", True, FOLDER)]


def test_driver_install_without_the_flag_hands_no_folder(handed):
    assert setup("driver", "install") == 0
    assert handed == [("gex", "install", None, False, None)]


def test_the_folder_is_for_driver_install_only(handed, capfd):
    assert setup("driver", "list", "--packages", FOLDER) == 2
    assert handed == []
    assert capfd.readouterr().err == "server-setup: --packages is for driver install\n"


@pytest.mark.parametrize("folder", ["packages", "./packages", "~/packages", ""])
def test_a_folder_that_is_not_a_whole_path_on_the_server_is_refused(handed, capfd, folder):
    assert setup("driver", "install", "--packages", folder) == 2
    assert handed == []
    assert capfd.readouterr().err == "server-setup: --packages FOLDER is the folder's path on the server: it begins with /\n"


def test_a_shortened_flag_is_refused(handed):
    assert setup("driver", "install", "--pack", FOLDER) == 2
    assert handed == []


def test_the_help_names_the_flag(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert ("server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]\n"
            "server-setup [--settings FILE] [--server NAME] driver install --packages FOLDER [--driver NAME] [--dry-run]\n") in out


# A read that the server ends early (gardener's M4 of its reading of da5126d, 26 December 2026): as root the script stops at a folder that another account could change, and "ubuntu-drivers is not on the server" was said

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_the_read_itself_refuses_is_said_in_its_own_words(site, answers, dialog, capfd):
    answers.call(1, "", err=f"{FOLDER} can be changed by another account than root\n", code=4)
    assert driver(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"driver install: {FOLDER} can be changed by another account than root: {NOTHING}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("folder", [FOLDER, None])
def test_a_read_that_fails_is_not_taken_for_a_server_without_ubuntu_drivers(site, answers, dialog, capfd, folder):
    answers.call(1, "", err="mktemp: failed to create directory via template\n", code=1)
    assert driver(site, folder=folder) == 210
    assert refused(site, dialog, capfd, "driver: the read failed on the server (exit 1): mktemp: failed to create directory via template: so it is not known which drivers are offered; nothing was changed")
