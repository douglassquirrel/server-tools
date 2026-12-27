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
    FILE,
    HELD,
    HOLD_OFF_SCRIPT,
    SIM,
    hold_part,
)
from test_server_update import read_answer as answer_over_ssh

from servertools import (
    serverbox,
    serverhold,
    servernetworkoff,
    serverplace,
    serversetup,
    serverupdate,
    typed,
)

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
ACCEPT = typed.line("server-setup", "accept", "--here")
LONG = "update: this can take half an hour or more; a line every 5 minutes says that it still runs. A stop (Ctrl-C, a closed window) is heard once it has ended and the hold is back"
ON, OFF = (typed.line("server-setup", "read-only", word, "--here") for word in ("on", "off"))
DONE = ("update: done: upgraded, and the hold is on; nothing was restarted: restart this machine now, then "
        f"{ACCEPT} (and {ON}, if it was on before)")
ORDER = (f"update: the order on a machine whose system disk is read-only: close the private drives; {OFF} and restart; "
         f"this update; restart; {ACCEPT}; {ON}")


ARCHIVE = "Ubuntu:26.04/resolute-updates [amd64]"
MODULES = "linux-modules-nvidia-595-server-open-7.0.0-1024-aws"
NEEDS = f"{MODULES} linux-image-7.0.0-1024-aws | linux-image-unsigned-7.0.0-1024-aws, nvidia-kernel-common-595-server (>= 595.112.07)"
WOULD = "update: after the upgrade the kernel booted next would be 7.0.0-1024-aws, with the NVIDIA module 595.112.07, as the driver"
LEFT = 184
# The read's part on the machine as the upgrade would leave it: dpkg's record copied with the hold taken out, the full upgrade simulated against
# the copy from the folder alone, and what each modules package it would install needs, asked of the folder.
AFTER_LINES = [
    'eval "$(apt-config shell record Dir::State::status/f 2>/dev/null)"',
    ("if sed 's/^Status: hold ok installed$/Status: install ok installed/' \"${record:-/var/lib/dpkg/status}\" > \"$one/record\" 2>/dev/null "
     '&& apt-get $from -s -q -o Dir::State::status="$one/record" dist-upgrade > "$one/after" 2>/dev/null; then'),
    "  echo @@after@@; grep -E '^(Inst|Remv) ' \"$one/after\"",
    ("  echo @@aftermodules@@; sed -n 's/^Inst \\(linux-modules-nvidia-[^ ]*\\) .*(\\([^ ]*\\) .*/\\1 \\2/p' \"$one/after\" "
     "| while read -r name version; do"),
    "    echo \"$name $(apt-cache $from show \"$name=$version\" 2>/dev/null | sed -n 's/^Depends: //p' | head -1)\"",
    "  done",
    "  echo @@afterend@@",
    "fi",
]


def after_part(changes, needs=(NEEDS,)):
    return "@@after@@\n" + "".join(f"{c}\n" for c in changes) + "@@aftermodules@@\n" + "".join(f"{n}\n" for n in needs) + "@@afterend@@\n"


AFTER = after_part([*SIM, f"Inst {MODULES} (7.0.0-1024.25 {ARCHIVE})", f"Inst linux-image-aws [7.0.0-1021.21] (7.0.0-1024.25 {ARCHIVE})"])


def read_answer(after=AFTER, **parts):
    """The machine's answer to the read: what the upgrade would leave, then the answer `update` over ssh reads."""
    return after + answer_over_ssh(**parts)


BEFORE = read_answer()


def read_script():
    """Today's read, begun by the folder made apt's only source: the simulated upgrade and each held package's candidate come from it alone.
    Before it, what the upgrade would leave with the hold let go."""
    simulated, candidate = "apt-get -s -q dist-upgrade", "apt-cache policy"
    assert serverupdate.READ.count(simulated) == 1 and serverupdate.READ.count(candidate) == 1
    read = serverupdate.READ.replace(simulated, "apt-get $from -s -q dist-upgrade").replace(candidate, "apt-cache $from policy")
    lines = ["packages=$1", *SOURCE, f'if ! {UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi',
             *AFTER_LINES, read]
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

def test_it_reads_looks_asks_upgrades_from_the_folder_matches_the_module_and_puts_the_hold_back(here, capfd):
    whole(here)
    assert update() == 0
    assert capfd.readouterr() == (said(
        f"update: {FOLDER} on the server: {AS_LISTED}", WOULD,
        LONG, f"update: upgraded {ALONE}",
        "update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 595.112.07, as the driver",
        "hold complete (3 of 3 held, and our file)", DONE), "")
    assert [call[:2] for call in here.sh_calls()] == [["-s", "--"]] * 6 and here.sudo_calls() == []
    assert words_of(here) == [[FOLDER], [FOLDER], [FOLDER], [], [], []]
    sent = [here.answers.sent(number) for number in range(1, 7)]
    assert sent == [read_script(), look_script(), upgrade_script(), serverupdate.READ + "\n", HOLD_ON_SCRIPT, serverhold.READ + "\n"]
    assert here.keyboard.asked == [QUESTION]


def test_the_folders_path_is_in_no_script_only_an_argument_and_no_ssh_is_called(here, site):
    whole(here)
    assert update() == 0
    for number in range(1, 7):
        assert "t7" not in here.answers.sent(number) and "$HOME" not in here.answers.sent(number)
    assert site.ssh_calls() == []


@pytest.mark.parametrize("which", [1, 3])
def test_the_scripts_are_right_for_sh(here, which):
    whole(here)
    assert update() == 0
    checked = subprocess.run(["/bin/sh", "-n"], input=here.answers.sent(which), capture_output=True, text=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, "")


def test_with_no_hold_on_the_upgrade_lets_nothing_go(here):
    whole(here, before=read_answer(held=(), file=None))
    assert update() == 0
    assert here.answers.sent(3) == upgrade_script(hold_off=None)


def test_with_no_nvidia_driver_there_is_no_module_to_match(here, capfd):
    whole(here, after=read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, next_module="", driver_version=""))
    assert update() == 0
    assert said("update: no NVIDIA driver installed: no module to match") in capfd.readouterr().out


def test_dry_run_reads_and_looks_says_what_would_change_and_asks_nothing(here, capfd):
    here.answers.call(1, read_answer(heldnew=("nvidia-utils-595-server 595.112.07-0ubuntu1 595.114.02-0ubuntu1", "linux-aws 7.0.0-1021.21 (none)")))
    here.answers.call(2, LOOKED)
    assert update("--dry-run") == 0
    assert capfd.readouterr() == (said(
        f"update: {FOLDER} on the server: {AS_LISTED}", WOULD,
        f"update: would change 4 packages (1 new, 2 upgraded, 1 removed), {ALONE}",
        "update: held, newer offered: nvidia-utils-595-server 595.112.07-0ubuntu1 -> 595.114.02-0ubuntu1",
        "update: then the hold put back; nothing restarts the machine: restart it yourself afterwards (running kernel 7.0.0-1018-aws now)",
        "--dry-run: nothing was changed"), "")
    assert words_of(here) == [[FOLDER], [FOLDER]] and here.keyboard.asked == []


def test_the_question_counts_the_held_packages_that_would_change_too(here):
    whole(here, before=read_answer(heldnew=("nvidia-utils-595-server 595.112.07-0ubuntu1 595.114.02-0ubuntu1",)))
    assert update() == 0
    assert here.keyboard.asked == [QUESTION.replace("4 packages change", "5 packages change")]


# Refused before anything is changed.

def refused(here, capfd, *lines, calls=1, out=""):
    assert capfd.readouterr() == (out, "".join(f"server-setup: here: {line}\n" for line in lines))
    assert len(here.sh_calls()) == calls and here.keyboard.asked == []
    return True


def test_it_needs_root(here, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert update() == REFUSED
    assert refused(here, capfd, "update: it needs root: run it with sudo in front; nothing was changed", calls=0)


def test_a_read_that_fails_is_refused_with_its_last_words(here, capfd):
    here.answers.call(1, "", err="mktemp: failed to create directory via template\n", code=1)
    assert update() == REFUSED
    assert refused(here, capfd, "update: the read failed (exit 1): mktemp: failed to create directory via template; nothing was changed")


def test_under_the_read_only_layer_it_is_refused_with_the_order_to_follow(here, capfd):
    here.answers.call(1, "@@layer@@ overlay\n" + BEFORE)
    assert update() == 244
    assert refused(here, capfd, f"update: {serverplace.layered('here')}", ORDER)


def test_an_index_apt_cannot_read_is_refused_with_apts_last_words(here, capfd):
    here.answers.call(1, "@@index@@ E: Some index files failed to download.\n" + read_answer(sim=()))
    assert update() == NOT_LISTED
    assert refused(here, capfd, f"update: apt cannot read the index of {FOLDER} on the server (E: Some index files failed to download.): {NOTHING}")


def test_while_the_card_is_in_use_nothing_is_changed(here, capfd):
    here.answers.call(1, read_answer(card=("4242", "4343")))
    assert update() == 212
    assert refused(here, capfd, "the card is in use (2 processes): nothing was changed")


def test_with_nothing_in_the_folder_to_change_it_says_so_and_looks_no_further(here, capfd):
    here.answers.call(1, read_answer(sim=(), kernel_now="7.0.0-1021-aws"))
    assert update() == 0
    assert refused(here, capfd, out=said("update: nothing to update, and the server runs its newest kernel: nothing was changed"))


def test_a_folder_that_is_not_as_listed_is_refused_before_the_word_is_asked(here, capfd):
    here.answers.call(1, BEFORE)
    here.answers.call(2, "@@check@@ 188\n", err=("server-setup: packages: libc6_2.43-3_amd64.deb is not the file listed: its SHA-256 is different\n"
                                                "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n"))
    assert update() == NOT_LISTED
    assert refused(here, capfd, "update: packages: libc6_2.43-3_amd64.deb is not the file listed: its SHA-256 is different",
                   "update: packages: NOT as listed: 1 problem: nothing from this folder is to be installed",
                   f"update: {FOLDER} on the server is not as listed: {NOTHING}", calls=2)


@pytest.mark.parametrize("typed", [["no"], ["Update now"], []])
def test_anything_but_the_word_is_213_and_changes_nothing(here, capfd, typed):
    whole(here)
    here.keyboard.typed = typed
    assert update() == 213
    assert capfd.readouterr() == (said(f"update: {FOLDER} on the server: {AS_LISTED}", WOULD),
                                  "server-setup: here: update: not confirmed: nothing was changed\n")
    assert len(here.sh_calls()) == 2 and here.keyboard.asked == [QUESTION]


# After the word: what can go wrong, and the hold put back each time.

def test_an_upgrade_that_fails_is_215_and_the_hold_is_put_back(here, capfd):
    here.answers.call(1, BEFORE)
    here.answers.call(2, LOOKED)
    here.answers.call(3, err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    here.answers.call(4, hold_part("7.0.0-1021-aws", held=(), file=None))
    here.answers.call(5)
    here.answers.call(6, hold_part("7.0.0-1021-aws"))
    assert update() == 215
    out, err = capfd.readouterr()
    assert out == said(f"update: {FOLDER} on the server: {AS_LISTED}", WOULD, LONG, "hold complete (3 of 3 held, and our file)")
    assert err == ("server-setup: here: update: the upgrade failed (exit 100): E: Sub-process /usr/bin/dpkg returned an error code (1); the hold "
                   "was put back. Do not restart this machine: run this update again\n")
    assert [here.answers.sent(number) for number in (4, 5, 6)] == [serverhold.READ + "\n", HOLD_ON_SCRIPT, serverhold.READ + "\n"]


def test_a_next_kernel_whose_module_is_not_the_drivers_is_216_and_the_hold_is_put_back(here, capfd):
    whole(here, after=read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, next_module="595.110.01"))
    assert update() == 216
    out, err = capfd.readouterr()
    assert out.endswith(said(f"update: upgraded {ALONE}", "hold complete (3 of 3 held, and our file)"))
    assert err == ("server-setup: here: update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 595.110.01, not 595.112.07 as the "
                   "driver: do not restart this machine; the hold was put back\n")


def test_a_hold_that_is_not_complete_afterwards_is_207(here, capfd):
    whole(here, held=hold_part("7.0.0-1024-aws", held=("linux-aws",)))
    assert update() == 207
    out, err = capfd.readouterr()
    assert "hold not complete (1 of 3 held" in out and DONE not in out
    assert err == "server-setup: here: update: upgraded, but the hold is not complete, as said above: run this update again\n"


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
    """Each call of apt-get in the stand-ins' record: its name, then its arguments."""
    calls = []
    for line in (world / "calls").read_text(encoding="utf-8").splitlines():
        if line.startswith("  "):
            calls[-1].append(line[2:])
        else:
            calls.append([line])
    return [call for call in calls if call[0] == "apt-get"]


def test_the_read_run_here_simulates_the_upgrade_from_the_folder_alone(dpkg_record):
    folder, world = dpkg_record
    done = run_here(__import__("servertools.serverupdatehere", fromlist=["x"]).read_script(), folder)
    assert "@@sim@@\nInst libc6 [2.43-2] (2.43-3 stand-in [amd64])\n@@heldnew@@\n" in done.stdout and "@@index@@" not in done.stdout
    source = (world / "sources-seen").read_text(encoding="utf-8")
    assert source.startswith("deb [trusted=yes] file:/tmp/server-tools-packages.") and source.endswith("/from ./\n")
    index, free, simulated = apt_calls(world)[:3]
    assert index[-1] == "update" and simulated[-3:] == ["-s", "-q", "dist-upgrade"]
    assert free[-5:-2] == ["-s", "-q", "-o"] and free[-1] == "dist-upgrade"
    assert free[-2].startswith("Dir::State::status=/tmp/server-tools-packages.") and free[-2].endswith("/record")
    for call in (index, free, simulated):
        assert any(word.startswith("Dir::Etc::sourcelist=/tmp/server-tools-packages.") for word in call) and "Dir::Etc::sourceparts=-" in call
    assert str(folder) not in (world / "calls").read_text(encoding="utf-8")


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


# What the upgrade would leave, worked out before anything is changed (qiang's Request 30; Settled 226).

HEADLESS = "nvidia-headless-no-dkms-595-server-open"
NOT_CHANGED = "the card would not work after a restart; nothing was changed"
AGAIN = (f"update: either {FOLDER} on the server holds no NVIDIA modules of that driver for that kernel, or apt would bring the new kernel and "
         "keep the driver's packages back: this update cannot be made from this folder as it is")


def left(here, capfd, answer, *lines, more=()):
    """The update refused for what it would leave: after the read and the look, with nothing asked and nothing changed."""
    here.answers.call(1, answer)
    here.answers.call(2, LOOKED)
    assert update(*more) == LEFT
    assert capfd.readouterr() == (said(f"update: {FOLDER} on the server: {AS_LISTED}"), said(*lines))
    assert len(here.sh_calls()) == 2 and here.keyboard.asked == []
    return True


@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_a_new_kernel_with_no_modules_for_it_in_the_folder_is_refused_before_the_word_is_asked(here, capfd, more):
    assert left(here, capfd, read_answer(after=after_part(SIM, needs=())),
                f"update: after the upgrade the kernel booted next would be 7.0.0-1024-aws, with no NVIDIA module, not 595.112.07 as the driver "
                f"would be: {NOT_CHANGED}", AGAIN, more=more)


def test_a_new_kernel_whose_modules_are_of_another_driver_is_refused(here, capfd):
    needs = (f"{MODULES} linux-image-7.0.0-1024-aws, nvidia-kernel-common-595-server (>= 595.130.02)",)
    assert left(here, capfd, read_answer(after=after_part([*SIM, f"Inst {MODULES} (7.0.0-1024.25 {ARCHIVE})"], needs=needs)),
                "update: after the upgrade the kernel booted next would be 7.0.0-1024-aws, with the NVIDIA module 595.130.02, not 595.112.07 as "
                f"the driver would be: {NOT_CHANGED}", AGAIN)


def test_a_newer_driver_with_no_modules_of_it_for_the_kernel_that_stays_is_refused(here, capfd):
    changes = [f"Inst {HEADLESS} [595.112.07-0ubuntu1] (595.130.02-0ubuntu1 {ARCHIVE})"]
    assert left(here, capfd, read_answer(after=after_part(changes, needs=())),
                "update: after the upgrade the kernel booted next would be 7.0.0-1021-aws, with the NVIDIA module 595.112.07, not 595.130.02 as "
                f"the driver would be: {NOT_CHANGED}", AGAIN)


def test_an_upgrade_that_would_remove_the_driver_is_refused(here, capfd):
    assert left(here, capfd, read_answer(after=after_part([f"Remv {HEADLESS} [595.112.07-0ubuntu1]"], needs=())),
                f"update: the upgrade would remove the NVIDIA driver ({HEADLESS}) and put none in its place: nothing was changed")


def test_a_read_without_the_part_on_what_the_upgrade_would_leave_is_refused(here, capfd):
    assert left(here, capfd, read_answer(after=""),
                "update: what the upgrade would leave could not be worked out (the upgrade could not be simulated with the hold let go): "
                "nothing was changed")


def test_modules_that_do_not_say_which_driver_they_are_of_are_refused(here, capfd):
    assert left(here, capfd, read_answer(after=after_part([*SIM, f"Inst {MODULES} (7.0.0-1024.25 {ARCHIVE})"], needs=(f"{MODULES} ",))),
                "update: what the upgrade would leave could not be worked out (the NVIDIA modules package for 7.0.0-1024-aws does not say "
                "which driver it is of): nothing was changed")


def test_when_neither_the_kernel_nor_the_driver_changes_it_says_so_and_goes_on(here, capfd):
    here.answers.call(1, read_answer(after=after_part([f"Inst libc6 [2.43-2] (2.43-3 {ARCHIVE})"], needs=())))
    here.answers.call(2, LOOKED)
    assert update("--dry-run") == 0
    assert said("update: after the upgrade the kernel booted next would be 7.0.0-1021-aws, with the NVIDIA module 595.112.07, as the "
                "driver") in capfd.readouterr().out


def test_with_no_nvidia_driver_nothing_is_worked_out_and_nothing_said_of_it(here, capfd):
    answer = read_answer(after=after_part(SIM, needs=()), next_module="", driver_version="")
    whole(here, before=answer, after=read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, next_module="", driver_version=""))
    assert update() == 0
    assert "after the upgrade" not in capfd.readouterr().out


@pytest.fixture
def dpkg_record(world):
    """dpkg's record in the stand-ins' world, one package held; the upgrade the stand-in simulates against a copy of it; what a modules package
    says of itself."""
    folder, world = world
    (world / "record").write_text("Package: linux-image-aws\nStatus: hold ok installed\nVersion: 7.0.0-1021.21\n\n"
                                  "Package: libc6\nStatus: install ok installed\nVersion: 2.43-2\n", encoding="utf-8")
    (world / "upgrades-free").write_text(f"Inst linux-image-aws [7.0.0-1021.21] (7.0.0-1024.25 stand-in [amd64])\n"
                                         f"Inst {MODULES} (7.0.0-1024.25 stand-in [amd64])\nConf {MODULES} (7.0.0-1024.25 stand-in [amd64])\n",
                                         encoding="utf-8")
    (world / "show").mkdir()
    (world / "show" / f"{MODULES}=7.0.0-1024.25").write_text(f"Package: {MODULES}\nDepends: {NEEDS.split(' ', 1)[1]}\n", encoding="utf-8")
    return folder, world


def test_the_read_run_here_simulates_the_upgrade_with_the_hold_let_go_against_a_copy_of_dpkgs_record(dpkg_record):
    folder, world = dpkg_record
    before = (world / "record").read_text(encoding="utf-8")
    done = run_here(__import__("servertools.serverupdatehere", fromlist=["x"]).read_script(), folder)
    assert done.stdout.startswith(
        f"@@after@@\nInst linux-image-aws [7.0.0-1021.21] (7.0.0-1024.25 stand-in [amd64])\nInst {MODULES} (7.0.0-1024.25 stand-in [amd64])\n"
        f"@@aftermodules@@\n{NEEDS}\n@@afterend@@\n@@boot@@ ")
    assert (world / "record-seen").read_text(encoding="utf-8") == before.replace("hold ok installed", "install ok installed")
    assert (world / "record").read_text(encoding="utf-8") == before                      # dpkg's own record is as it was
    shown = [line for line in (world / "calls").read_text(encoding="utf-8").split("\n") if line.startswith("  ")]
    assert f"  {MODULES}=7.0.0-1024.25" in shown and str(folder) not in (world / "calls").read_text(encoding="utf-8")


def test_the_read_run_here_says_nothing_of_it_when_dpkgs_record_cannot_be_copied(world):
    folder, world = world
    done = run_here(__import__("servertools.serverupdatehere", fromlist=["x"]).read_script(), folder)
    assert "@@after" not in done.stdout and done.stdout.startswith("@@boot@@ ")
    assert [call[-1] for call in apt_calls(world)][:2] == ["update", "dist-upgrade"]     # the index, then today's simulation alone


def test_the_help_names_the_new_exit_code(capfd):
    assert serversetup.main(["--help"], now=lambda: 1_800_000_000.0) == 0
    assert ("  184  update --here: refused before anything was changed: the upgrade would leave the kernel booted next without the driver's "
            "NVIDIA module\n") in capfd.readouterr().out


# The command line.

@pytest.fixture
def handed(here, monkeypatch):
    found = []
    module = __import__("servertools.serverupdatehere", fromlist=["x"])
    monkeypatch.setattr(module, "update_here", lambda *args: found.append(args) or 0)
    return found


def setup(*args):
    return serversetup.main(list(args), now=lambda: 1_800_000_000.0)


def test_update_here_hands_the_folder_over_and_reads_no_settings_file(handed):
    assert setup("update", "--here", "--packages", FOLDER, "--dry-run") == 0
    assert handed == [(FOLDER, True)]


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


def test_the_help_names_the_form_and_its_exit_code(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert ("server-setup [--settings FILE] [--server NAME] update [--dry-run]\n"
            "server-setup update --here --packages FOLDER [--dry-run]\n") in out
    assert "  185  update --here: refused before anything was changed (it needs root, or the read failed)\n" in out


def test_a_folder_that_the_read_itself_refuses_has_the_code_of_such_a_folder(here, capfd):
    here.answers.call(1, "", err="/mnt/t7/debs can be changed by another account than root\n", code=4)
    assert update() == NOT_LISTED
    assert refused(here, capfd, f"update: /mnt/t7/debs can be changed by another account than root: {NOTHING}")


# The drive may be gone once apt has read all it needs (gardener's reading of 7be9521, D M2): nothing after the upgrade asks for the folder.

NOT_KNOWN = ("update: the upgrade was made, but this machine could not be read again ({}): whether the kernel booted next has the driver's module is "
             "not known: do not restart this machine; the hold {}")


def test_a_machine_that_cannot_be_read_again_gets_its_hold_back_and_is_not_to_be_restarted(here, capfd):
    whole(here)
    here.answers.call(4, "", err="sh: 1: apt-get: Input/output error\n", code=2)
    here.answers.call(5, hold_part("7.0.0-1024-aws", held=(), file=None))
    here.answers.call(6)
    here.answers.call(7, HELD_AGAIN)
    assert update() == 207
    out, err = capfd.readouterr()
    assert err == f"server-setup: here: {NOT_KNOWN.format('exit 2', 'was put back; then run this update again')}\n"
    assert out.endswith(said("hold complete (3 of 3 held, and our file)"))
    assert [here.answers.sent(number) for number in (5, 6, 7)] == [serverhold.READ + "\n", HOLD_ON_SCRIPT, serverhold.READ + "\n"]


def test_one_that_cannot_be_read_at_all_is_told_that_its_hold_is_off(here, capfd):
    whole(here)
    here.answers.call(4, "", code=2)
    here.answers.call(5, "", code=2)
    assert update() == 207
    assert capfd.readouterr().err == f"server-setup: here: {NOT_KNOWN.format('exit 2', 'is NOT complete: run this update again')}\n"
    assert len(here.sh_calls()) == 5


def nothing_new(**parts):
    return read_answer(**dict({"sim": (), "kernel_now": "7.0.0-1021-aws"}, **parts))


def test_with_nothing_to_update_a_hold_that_is_off_is_put_back(here, capfd):
    """So "run this update again" is right where only packages other than the kernel had changed."""
    here.answers.call(1, nothing_new(held=("linux-aws",), file=None))
    here.answers.call(2)
    here.answers.call(3, hold_part("7.0.0-1021-aws"))
    assert update() == 0
    assert capfd.readouterr() == (said("update: nothing to update, and the server runs its newest kernel; the hold was not complete, and is put back",
                                       "hold complete (3 of 3 held, and our file)"), "")
    assert here.answers.sent(2) == serverhold.change_script("on", HELD[1:], FILE.splitlines(), serverhold.HOLD_FILE)
    assert here.keyboard.asked == []


def test_with_nothing_to_update_a_hold_that_cannot_be_put_back_is_207(here, capfd):
    here.answers.call(1, nothing_new(held=(), file=None))
    here.answers.call(2, "", err="cannot write\n", code=1)
    here.answers.call(3, hold_part("7.0.0-1021-aws", held=(), file=None))
    assert update() == 207
    assert capfd.readouterr().err == "server-setup: here: update: the hold is not complete, as said above: run this update again\n"


def test_a_dry_run_with_nothing_to_update_says_that_the_hold_is_off_and_leaves_it(here, capfd):
    here.answers.call(1, nothing_new(held=(), file=None))
    assert update("--dry-run") == 0
    assert capfd.readouterr() == (said("update: nothing to update, and the server runs its newest kernel; the hold is not complete, and would be put back",
                                       "--dry-run: nothing was changed"), "")
    assert len(here.sh_calls()) == 1


@pytest.mark.parametrize("more", [(), ("--dry-run",)])
@pytest.mark.parametrize("module, named", [("595.110.01", "595.110.01"), ("", "none")])
def test_with_nothing_to_update_a_module_that_is_not_the_drivers_is_216(here, capfd, module, named, more):
    """The update before it could not look: this one is the person's only way to hear it."""
    here.answers.call(1, nothing_new(next_module=module))
    assert update(*more) == 216
    assert capfd.readouterr() == ("", (f"server-setup: here: update: nothing to update, but the kernel booted next, 7.0.0-1021-aws, has the NVIDIA module "
                                      f"{named}, not 595.112.07 as the driver: do not restart this machine; the hold is on\n"))
    assert len(here.sh_calls()) == 1
