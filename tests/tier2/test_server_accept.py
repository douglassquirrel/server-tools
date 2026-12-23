"""Tier 2: server-setup accept, the acceptance checks of a new machine (qiang's Request 02; Settled 147; PLAN.md "server-setup accept"): run at
the box (--here) or over ssh, the same lines from both, a report, and nothing changed on the machine. The read below was tried on the Lima
machine on 19 December 2026 (kept-scripts/accept-read.sh). The stand-in ssh and sh answer from a folder."""
import os

import pytest
from test_server_accept_read import answer
from test_server_job_here import Here
from test_server_log import NOT_ANSWERING, Answers

from servertools import serverclock, serverexposure, serverlook, serversecureboot, serversetup

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
EXPECT = "PROCESSOR=Example 9000X\nCARD=Example RTX 9\nCARD_POWER=600W\nMEMORY=250G\n"
READ = r"""
T=${1:-}
tool() {
  if command -v "$1" >/dev/null 2>&1; then "$@"; return; fi
  for d in usr/sbin usr/bin; do
    if [ -n "$T" ] && [ -x "$T/$d/$1" ]; then p=$T/$d/$1; shift; LD_LIBRARY_PATH=$(echo "$T"/usr/lib/*-linux-gnu) "$p" "$@"; return; fi
  done
  return 127
}
echo "@@cpu@@ $(LC_ALL=C lscpu | sed -n 's/^Model name: *//p' | head -1)"
echo "@@cores@@ $(LC_ALL=C lscpu -p=CORE,SOCKET | grep -v '^#' | sort -u | wc -l)"
echo "@@threads@@ $(nproc --all)"
. /etc/os-release; echo "@@release@@ $PRETTY_NAME"
echo "@@kernel@@ $(uname -r)"
echo "@@memory@@ $(awk '/^MemTotal:/{print $2}' /proc/meminfo)"
echo @@modules@@
tool dmidecode -t memory 2>/dev/null | sed -n 's/^\t\(Error Correction Type\|Size\|Type\|Type Detail\|Speed\|Configured Memory Speed\): */\1: /p'
echo "@@edac@@ $(ls -d /sys/devices/system/edac/mc/mc* 2>/dev/null | wc -l)"
echo @@card@@
tool nvidia-smi --query-gpu=name,memory.total,driver_version,power.default_limit,ecc.mode.current --format=csv,noheader 2>/dev/null
echo "@@cuda@@ $(tool nvidia-smi 2>/dev/null | sed -n 's/.*CUDA Version: *\([0-9.]*\).*/\1/p' | head -1)"
echo @@pci@@
lspci 2>/dev/null | grep -i nvidia
echo @@disks@@
lsblk -dnb -o NAME,SIZE,TYPE,MODEL 2>/dev/null
for n in $(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2 == "disk" {print $1}'); do
  echo "@@smart@@ $n"
  tool smartctl -j -H -A "/dev/$n" 2>/dev/null || true
done
echo @@errors@@
journalctl -k -b --no-pager -o short-iso 2>/dev/null | grep -E '\[Hardware Error\]|NVRM: Xid|EDAC MC[0-9]+: [0-9]+ [CU]E|I/O error, dev|critical medium error|Memory failure' | head -20
echo @@links@@
ip -br addr 2>/dev/null
echo @@radios@@
for r in /sys/class/rfkill/*; do if [ -e "$r/type" ]; then echo "$(cat "$r/name") $(cat "$r/type") soft=$(cat "$r/soft") hard=$(cat "$r/hard")"; fi; done
echo @@end@@
""".lstrip("\n")
# What a box shows to the network and its clock are read too, before the end marker (Settled 164).
# Secure Boot's state is read last (Settled 227).
READ = READ.replace("echo @@end@@\n", serverexposure.READ + serverclock.READ + serverlook.READ + serversecureboot.READ + "echo @@end@@\n")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    return Here(tmp_path, monkeypatch)


@pytest.fixture
def expect(tmp_path):
    path = tmp_path / "example box.conf"
    path.write_text(EXPECT, encoding="utf-8")
    return path


def accept(*args):
    return serversetup.main(["accept", *[str(arg) for arg in args]], now=lambda: NOW)


def lines(out, place):
    start = f"server-setup: {place}: accept: "
    assert all(line.startswith(start) for line in out.splitlines())
    return [line[len(start):] for line in out.splitlines()]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_at_the_box_it_needs_no_settings_file_and_no_ssh(here, expect, tmp_path, monkeypatch, capfd):
    monkeypatch.chdir(tmp_path)
    here.answers.call(1, answer())
    assert accept("--here", "--expect", expect) == 0
    out, err = capfd.readouterr()
    said = lines(out, "here")
    assert (said[0], said[-1], len(said), err) == (
        "ok: the processor: Example 9000X 24-Cores, 24 cores, 48 threads (expected Example 9000X)", "accept passed: 7 ok, 12 to note", 20, "")
    assert (here.sh_calls(), here.answers.sent(1)) == ([["-s", "--"]], READ)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_over_ssh_the_lines_are_the_same(site, answers, here, expect, capfd):
    here.answers.call(1, answer())
    accept("--here", "--expect", expect)
    at_the_box = lines(capfd.readouterr().out, "here")
    answers.call(1, answer())
    assert accept("--expect", expect) == 0
    assert lines(capfd.readouterr().out, "gex") == at_the_box
    assert (site.ssh_calls()[0][-1], answers.sent(1)) == ("sh -s --", READ)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_read_only_reads():
    from servertools import serveraccept
    assert serveraccept.READ == READ
    for word in ("apt", "install", "mkdir", "rm ", "tee", "modprobe", "systemctl", "mount", "> /", ">>"):
        assert word not in READ.replace("2>/dev/null", "").replace(">/dev/null 2>&1", "")


def test_a_check_not_ok_fails_the_whole(here, expect, capfd):
    here.answers.call(1, answer(card="\nExample RTX 9 Max-Q, 97887 MiB, 595.112.07, 300.00 W, Enabled\n"))
    assert accept("--here", "--expect", expect) == 234
    said = lines(capfd.readouterr().out, "here")
    assert ("NOT OK: the card's power limit: 300 W (expected 600 W)" in said, said[-1]) == (
        True, "accept NOT passed: 1 not ok, 6 ok, 12 to note")


def test_with_no_expected_values_it_says_so(here, capfd):
    here.answers.call(1, answer())
    assert accept("--here") == 0
    assert lines(capfd.readouterr().out, "here")[-2:] == [
        "no --expect FILE: only the disks' health and the kernel's errors were judged", "accept passed: 3 ok, 16 to note"]


def test_the_report_is_written_beside_what_is_said(here, expect, tmp_path, capfd):
    here.answers.call(1, answer())
    assert accept("--here", "--expect", expect, "--out", tmp_path / "stick") == 0
    said = lines(capfd.readouterr().out, "here")
    path = tmp_path / "stick" / "accept-here-2027-01-15T080000Z.txt"
    assert said[-1] == f"the report is in {path}"
    assert path.read_text(encoding="utf-8").splitlines() == ["server-setup accept: here, 2027-01-15T08:00:00Z", *said[:-1]]


def test_a_report_is_written_when_a_check_is_not_ok_too(here, expect, tmp_path, capfd):
    here.answers.call(1, answer(memory="1997472"))
    assert accept("--here", "--expect", expect, "--out", tmp_path) == 234
    assert "NOT OK: the memory: 1.9 GiB (expected at least 250 GiB)" in (tmp_path / "accept-here-2027-01-15T080000Z.txt").read_text(
        encoding="utf-8")


def test_a_report_there_already_is_kept(here, expect, tmp_path, capfd):
    path = tmp_path / "accept-here-2027-01-15T080000Z.txt"
    path.write_text("the first\n", encoding="utf-8")
    here.answers.call(1, answer())
    assert accept("--here", "--expect", expect, "--out", tmp_path) == 235
    assert capfd.readouterr().err == f"server-setup: here: accept: {path} is there already: nothing was written over\n"
    assert path.read_text(encoding="utf-8") == "the first\n"


@pytest.mark.parametrize("text, words", [
    ("COLOUR=red\n", "line 1: unknown key 'COLOUR': it knows PROCESSOR"), (None, "cannot be read: No such file or directory")])
def test_a_wrong_file_of_expected_values_is_refused_before_the_machine_is_asked(here, tmp_path, capfd, text, words):
    path = tmp_path / "wrong.conf"
    if text:
        path.write_text(text, encoding="utf-8")
    assert accept("--here", "--expect", path) == 235
    out, err = capfd.readouterr()
    assert (out, err.startswith(f"server-setup: {path}: {words}" if text else f"server-setup: {path} {words}")) == ("", True)
    assert here.sh_calls() == []


def test_a_read_that_failed(here, capfd):
    here.answers.call(1, "@@cpu@@ Example\n", "lscpu: gone\n", 1)
    assert accept("--here") == 234
    assert capfd.readouterr() == ("", "server-setup: here: accept: the read failed (exit 1): lscpu: gone\n")


def test_a_read_cut_short_is_not_believed(here, capfd):
    here.answers.call(1, answer(end=None))
    assert accept("--here") == 234
    assert capfd.readouterr() == ("", "server-setup: here: accept: the read failed (exit 0): it said nothing\n")


def test_a_server_that_does_not_answer(site, answers, capfd):
    answers.call(1, code=255)
    assert accept() == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


@pytest.mark.parametrize("flags", [("--server", "gex"), ("--settings", "servers.conf")])
def test_here_takes_no_server_and_no_settings(here, capfd, flags):
    assert serversetup.main([*flags, "accept", "--here"]) == 2
    assert capfd.readouterr().err == "server-setup: --here is this machine: it takes no --server and no --settings\n"
    assert here.sh_calls() == []


def test_help_names_accept(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "accept [--here] [--expect FILE] [--out FOLDER]" in out
    assert ("  234  accept" in out, "  235  accept" in out) == (True, True)


def test_the_expected_values_are_not_for_the_burn_in(here, expect, capfd):
    assert accept("--here", "--burn-in", "memory", "--expect", expect) == 2
    assert capfd.readouterr().err == "server-setup: --expect is for accept without --burn-in\n"


@pytest.mark.parametrize("flags", [("--time", "1h"), ("--scratch", "/x"), ("--blank-disk", "/dev/sda"), ("--read-disk", "/dev/sda"),
                                   ("--card-load", "x"), ("--programs", "/x"), ("--dry-run",)])
def test_the_burn_in_s_flags_are_refused_without_it(here, capfd, flags):
    assert accept("--here", *flags) == 2
    assert capfd.readouterr().err == f"server-setup: {flags[0]} is for --burn-in\n"
    assert here.sh_calls() == []


LOOK = ('@@look@@\n@@lookwork@@ /dev/nvme1n1p1\n@@lookfull@@ 41%\n@@lookroot@@ overlay\n@@lookcard@@\n43, 0, 0, 0\n@@lookxid@@ 0\n'
        '@@lookdisk@@ nvme0n1\n{"nvme_smart_health_information_log": {"percentage_used": 12, "temperature": 38}, "temperature": {"current": 38}}\n'
        "@@look_end@@\n")


def test_the_monthly_look_is_said_after_the_rest_and_counted(here, expect, capfd):
    here.answers.call(1, answer().replace("@@end@@\n", LOOK + "@@end@@\n"))
    assert accept("--here", "--expect", expect) == 0
    said = lines(capfd.readouterr().out, "here")
    assert said[-8:-1] == [
        "ok: /data/work a disk of its own: yes: on /dev/nvme1n1p1 (expected yes)",
        "ok: room on /data/work: 41% used (expected under 90% used)",
        "ok: the system disk: read-only: changes go to memory (overlay) (expected read-only)",
        "ok: the card's errors: none: no Xid in the kernel's log, no memory errors (expected none)",
        "ok: the card's temperature at rest: 43 °C (expected under 70 °C)",
        "ok: wear of nvme0n1: 12% used (expected under 80% used)",
        "ok: temperature of nvme0n1: 38 °C (expected under 70 °C)"]
    assert said[-1] == "accept passed: 14 ok, 12 to note"


def test_a_work_disk_that_is_not_one_fails_the_whole_accept(here, expect, capfd):
    here.answers.call(1, answer().replace("@@end@@\n", LOOK.replace("@@lookwork@@ /dev/nvme1n1p1", "@@lookwork@@ ") + "@@end@@\n"))
    assert accept("--here", "--expect", expect) == 234
    said = lines(capfd.readouterr().out, "here")
    assert ("NOT OK: /data/work a disk of its own: no: nothing is mounted there, so what is written is lost at the next restart (expected yes)"
            in said)
    assert said[-1] == "accept NOT passed: 1 not ok, 13 ok, 12 to note"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("said, wanted, line, last, code", [
    ("uefi 1", "on", "ok: Secure Boot: on (expected on)", "accept passed: 8 ok, 12 to note", 0),
    ("uefi 0", "on", "NOT OK: Secure Boot: off (expected on)", "accept NOT passed: 1 not ok, 7 ok, 12 to note", 234),
    ("bios", "on", "NOT OK: Secure Boot: cannot be read: this machine was started by BIOS, not UEFI (expected on)",
     "accept NOT passed: 1 not ok, 7 ok, 12 to note", 234),
    ("bios", None, "to note: Secure Boot: cannot be read: this machine was started by BIOS, not UEFI", "accept passed: 7 ok, 13 to note", 0)])
def test_secure_boots_state_is_said_last_beside_the_one_expected(here, tmp_path, capfd, said, wanted, line, last, code):
    """Qiang's Request 31: ok when it is the state expected, NOT OK when it differs or cannot be read, only noted with nothing expected."""
    path = tmp_path / "example box.conf"
    path.write_text(EXPECT + (f"SECURE_BOOT={wanted}\n" if wanted else ""), encoding="utf-8")
    here.answers.call(1, answer().replace("@@end@@\n", f"@@secureboot@@ {said}\n@@end@@\n"))
    assert accept("--here", "--expect", path) == code
    out, err = capfd.readouterr()
    assert (lines(out, "here")[-2:], err) == ([line, last], "")


def test_an_answer_with_no_secure_boot_line_gives_no_such_line(here, tmp_path, capfd):
    """An older read: nothing is said of Secure Boot, even when a state is expected."""
    path = tmp_path / "example box.conf"
    path.write_text(EXPECT + "SECURE_BOOT=on\n", encoding="utf-8")
    here.answers.call(1, answer())
    assert accept("--here", "--expect", path) == 0
    said = lines(capfd.readouterr().out, "here")
    assert (not any("Secure Boot" in line for line in said), said[-1]) == (True, "accept passed: 7 ok, 12 to note")
