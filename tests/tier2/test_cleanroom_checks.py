"""Tier 2: cleanroom, part 1 (question 88; PLAN.md, Settled 183): what must be so before a private drive is opened, looked at by open --dry-run, and status. Nothing here opens a drive.
The machine is the invented one of the read-only tests, set up as a machine with private drives is: no-traces and read-only on, the network closed, /data/work a disk of its own. Stand-ins
for lsblk (tests/stubs/cleanroom), ip (tests/stubs/network) and GRUB's programs (tests/stubs/readonly)."""
import json
import os
import shutil

import pytest
from conftest import STUBS
from test_server_read_only import LAYER, REAL, Machine

from servertools import serverreadonly, serversetup, typed

IN_MEMORY = "tmpfs /tmp tmpfs rw,nosuid,nodev 0 0\ntmpfs /var/tmp tmpfs rw,nosuid,nodev 0 0\n"
RADIOS_OFF = "".join(f"install {name} /bin/false\n" for name in ("bluetooth", "btusb", "cfg80211"))
DRIVE = {"path": "/dev/sda", "fstype": "crypto_LUKS", "label": "c07", "model": "PSSD T7", "serial": "S5TXNS0T111111A"}
BOX = {"path": "/dev/nvme1n1p1", "fstype": "ext4", "label": "work", "model": None, "serial": None}
OTHER_DISKS = "to note: other disks that can be written: /boot, /boot/efi, /data/my films: what a program writes there in the session stays on this machine, and the leak check at the close names it"
WELL = ["ok: the system disk: read-only, under a layer in memory (expected read-only, under a layer in memory)",
        "ok: what is in memory: kept off the disks (expected kept off the disks)",
        "ok: the network: closed (expected closed)",
        "ok: the command log: kept (expected kept)",
        "ok: /data/work: a disk of its own (expected a disk of its own)",
        OTHER_DISKS,
        "ok: private drives since the start: none (expected none but c07)",
        "ok: the drive c07: encrypted, PSSD T7, S5TXNS0T111111A (expected one, encrypted)",
        "ok: the card's jobs: none (expected none)",
        "ok: programs writing on /data/work: none (expected none)"]
NO_PAGE = "to note: pages that must not run: no PAGE line of /etc/cleanroom.conf names one, so none was looked for"
ROOTS = "ok: the machine's own folders: root's alone (expected root's alone)"
AUDIT = "log_file = /data/work/log/audit/audit.log\nlog_group = adm\nmax_log_file = 200\n"
UNCHANGED = "--dry-run: nothing was changed"


class Box(Machine):
    def drives(self, *found):
        (self.folder / "lsblk.json").write_text(json.dumps({"blockdevices": [{"type": "disk", "pkname": None, **row} for row in (BOX, *found)]}), encoding="utf-8")

    def program(self, number, name, path, flags="0100001", group="user.slice"):
        """A program that has a file open."""
        here = self.root / "proc" / str(number)
        (here / "fd").mkdir(parents=True)
        os.symlink(path, here / "fd/3")
        self.write(f"proc/{number}/fdinfo/3", f"pos:\t0\nflags:\t{flags}\n")
        self.write(f"proc/{number}/comm", f"{name}\n")
        self.write(f"proc/{number}/stat", f"{number} ({name}) S 1 {number} {number} 0 -1 4194560 1\n")
        self.write(f"proc/{number}/cgroup", f"0::/{group}\n")


@pytest.fixture
def box(tmp_path, monkeypatch):
    from servertools import cleanroom
    found = Box(tmp_path, monkeypatch)
    monkeypatch.setattr("os.setxattr", lambda path, name, value: None, raising=False)     # Linux only, and for root: tests that look at it set their own
    for name in ("CLEANROOM_TEST_DIR", "NETWORK_TEST_DIR"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("PATH", ":".join(str(STUBS / name) for name in ("cleanroom", "readonly", "network")) + ":/usr/bin:/bin")
    monkeypatch.setattr(serverreadonly, "ROOT", found.root)
    monkeypatch.setattr(cleanroom, "ROOT", found.root, raising=False)
    for name in ("ip.addr", "ip.route", "ip.route6"):
        (tmp_path / name).write_text("", encoding="utf-8")
    found.write("sys/class/net/eth0/flags", "0x1002\n")
    found.write("etc/modprobe.d/server-tools-no-radio.conf", RADIOS_OFF)
    found.write("etc/bash.bashrc", "shopt -s checkwinsize\n")
    found.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n")
    found.write("proc/sys/kernel/core_pattern", "|/bin/false\n")
    found.write("proc/sys/vm/drop_caches", "0\n")
    found.write("etc/cleanroom.conf", "# what cleanroom puts in place\nCARD=/data/work/card-queue\nFOLDER=/data/work/film-director-tools/takes\n")
    found.write("data/work/card-queue/card.conf", "OWNER=ana\n")
    (found.root / "data/work/film-director-tools/takes").mkdir(parents=True)
    assert serversetup.main(["no-traces", "on", "--here"]) == 0
    assert serversetup.main(["read-only", "on", "--here", "--network-open"]) == 0
    shutil.copytree(found.root / "etc", found.root / REAL / "etc", symlinks=True)
    found.mounts(LAYER + IN_MEMORY)
    found.drives(DRIVE)
    found.write("etc/audit/auditd.conf", AUDIT)
    (tmp_path / "active").write_text("auditd\nsystemd-journald\n", encoding="utf-8")
    (tmp_path / "calls").unlink()
    yield found
    for folder in found.root.rglob("grub.d"):
        folder.chmod(0o755)


def cleanroom(*args):
    from servertools import cleanroom as command
    return command.main(list(args))


def everything(box):
    """Every file of the machine, but for the lock of cleanroom, which is in memory and says nothing."""
    return {str(path): os.readlink(path) if path.is_symlink() else path.read_bytes() for path in sorted(box.root.rglob("*")) if (path.is_symlink() or path.is_file()) and path != box.root / "run/miao/lock"}


def look(capfd, *args, code="c07"):
    """What open --dry-run says, and its exit code."""
    capfd.readouterr()
    left = cleanroom("open", code, "--dry-run", *args)
    heard = capfd.readouterr()
    assert heard.err == ""
    assert all(line.startswith("cleanroom: ") for line in heard.out.splitlines())
    return left, [line[len("cleanroom: "):] for line in heard.out.splitlines()]


def refused_for(capfd, line, *args, code="c07"):
    """The look is refused for this one line alone."""
    left, lines = look(capfd, *args, code=code)
    assert (left, [said for said in lines if said.startswith("NOT OK")]) == (3, [f"NOT OK: {line}"])
    assert lines[-2].startswith(f"open {code} NOT passed: 1 not ok, ") and lines[-1] == UNCHANGED


def refused(capfd, words, *args):
    """Refused before anything is looked at."""
    capfd.readouterr()
    assert cleanroom(*args) == 3
    assert capfd.readouterr() == ("", f"cleanroom: {words}; nothing was changed\n")


# A machine that is ready

def test_a_ready_machine_passes_and_nothing_is_changed(box, capfd):
    before = everything(box)
    assert look(capfd) == (0, [*WELL, NO_PAGE, ROOTS, "open c07 passed: 10 ok, 2 to note", UNCHANGED])
    assert everything(box) == before


def test_a_made_up_drive_for_oneself_is_looked_at_in_the_same_way(box, capfd):
    box.drives({**DRIVE, "label": "i01"})
    left, lines = look(capfd, code="i01")
    assert left == 0 and "ok: the drive i01: encrypted, PSSD T7, S5TXNS0T111111A (expected one, encrypted)" in lines


# The machine

def test_a_writable_system_disk_is_refused(box, capfd):
    box.mounts("/dev/vda1 / ext4 rw,relatime 0 0\n" + IN_MEMORY)
    left, lines = look(capfd)
    assert left == 3
    assert "NOT OK: the system disk: writable (expected read-only, under a layer in memory)" in lines


@pytest.mark.parametrize("path, text, found", [("proc/swaps", "Filename\tType\n/swap.img file 1 0 -2\n", "swap: /swap.img"),
                                               ("proc/sys/kernel/core_pattern", "|/usr/share/apport/apport\n", "core dumps: go to |/usr/share/apport/apport")])
def test_memory_that_could_reach_a_disk_is_refused_and_says_how(box, capfd, path, text, found):
    box.write(path, text)
    refused_for(capfd, f"what is in memory: {found} (expected kept off the disks)")


def test_an_open_network_is_refused_and_says_what_is_open(box, capfd):
    box.write("sys/class/net/eth0/flags", "0x1003\n")
    (box.folder / "ip.addr").write_text("2: eth0    inet 192.168.1.5/24 scope global eth0\n", encoding="utf-8")
    refused_for(capfd, "the network: the link eth0: up, 192.168.1.5/24 (expected closed)")


def test_an_open_network_is_noted_where_it_is_told(box, capfd):
    box.write("sys/class/net/eth0/flags", "0x1003\n")
    left, lines = look(capfd, "--network-open")
    assert left == 0
    assert "to note: the network: open, as told: the link eth0: up, no address" in lines          # a server-run that began before is seen by where it stands


def test_a_network_that_cannot_be_read_is_not_taken_for_closed(box, capfd):
    (box.folder / "ip.code").write_text("1", encoding="utf-8")
    refused_for(capfd, "the network: cannot be read (expected closed)")


def test_a_work_folder_that_is_no_disk_is_refused(box, capfd):
    box.write("proc/mounts", box.read("proc/mounts").replace("/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n", ""))
    refused_for(capfd, "/data/work: a folder of the system disk (expected a disk of its own)")


def test_a_machine_that_keeps_no_command_log_is_refused(box, capfd):
    (box.folder / "active").write_text("systemd-journald\n", encoding="utf-8")
    refused_for(capfd, "the command log: auditd does not run: sudo systemctl restart auditd starts it, and systemctl status auditd says why it ended; where it was never set up, that is done from the Mac before the network is closed, by server-setup's log on (expected kept)")


NO_RULE = ("auditd runs, but our rule (key server-tools-exec) is not loaded, so no program is written down: sudo augenrules --load loads it, and systemctl status audit-rules says why it was not; "
           "where it was never set up, that is done from the Mac before the network is closed, by server-setup's log on")


@pytest.mark.parametrize("held", ["No rules\n", "-w /etc/passwd -p wa -k passwords\n"])
def test_nor_is_it_kept_where_auditd_runs_without_our_rule(box, capfd, held):
    """The rules are loaded by a unit of their own, audit-rules.service, which may fail by itself: auditd then runs and writes no program down (Request 117, point 3)."""
    (box.folder / "auditctl").write_text(held, encoding="utf-8")
    refused_for(capfd, f"the command log: {NO_RULE} (expected kept)")


def test_nor_where_nobody_can_say_whether_it_is_loaded(box, capfd):
    (box.folder / "auditctl.code").write_text("4\nYou must be root to run this program.\n", encoding="utf-8")
    refused_for(capfd, "the command log: auditd runs, but whether our rule is loaded cannot be told (auditctl -l ended with exit 4: You must be root to run this program.) (expected kept)")


@pytest.mark.parametrize("inner", ["/data/work/card-queue", "/data/work/card-queue/output"])
def test_a_folder_inside_another_in_the_settings_is_refused(box, capfd, inner):
    (box.root / inner.lstrip("/")).mkdir(exist_ok=True)
    box.write("etc/cleanroom.conf", f"CARD=/data/work/card-queue\nFOLDER={inner}\n")
    refused(capfd, f"/etc/cleanroom.conf: line 2: FOLDER: {inner} is in /data/work/card-queue, which is named already", "open", "c07", "--dry-run")


def test_a_card_folder_deeper_than_directly_in_the_work_folder_is_refused(box, capfd):
    """In the drive's layer the folders on the way to it are made root's: the account could write nothing beside its queue in a session."""
    (box.root / "data/work/film/queue").mkdir(parents=True)
    box.write("etc/cleanroom.conf", "EMPTY=/data/work/film/private\nCARD=/data/work/film/queue\n")
    refused(capfd, "/etc/cleanroom.conf: line 2: CARD: /data/work/film/queue is not directly in /data/work: in a session /data/work/film would be root's, "
                   "and nobody else could write in it: give card a folder such as /data/work/card-queue", "open", "c07", "--dry-run")


# The drives

def test_a_drive_that_is_not_in_is_refused(box, capfd):
    box.drives()
    refused_for(capfd, "the drive c07: not there: is it plugged in? (expected one, encrypted)")


def test_two_drives_with_one_code_are_refused(box, capfd):
    box.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "serial": "S5TXNS0T222222B"})
    refused_for(capfd, "the drive c07: 2 drives have this code: S5TXNS0T111111A, S5TXNS0T222222B: unplug one (expected one, encrypted)")


def test_a_drive_that_is_not_encrypted_is_refused(box, capfd):
    box.drives({**DRIVE, "fstype": "ext4"})
    refused_for(capfd, "the drive c07: NOT encrypted (ext4), PSSD T7, S5TXNS0T111111A (expected one, encrypted)")


def test_another_drive_since_the_start_is_refused_until_a_restart(box, capfd):
    box.write("run/miao/opened", "c08\n")
    refused_for(capfd, "private drives since the start: c08: restart the machine first (expected none but c07)")


def test_the_same_drive_may_be_opened_again(box, capfd):
    box.write("run/miao/opened", "c07\n")
    left, lines = look(capfd)
    assert left == 0 and "ok: private drives since the start: c07, closed again (expected none but c07)" in lines


@pytest.mark.parametrize("code, place", [("c08", "/mnt/client/c08"), ("i01", "/mnt/identity"), ("c07", "/mnt/client/c07")])
def test_a_drive_that_is_open_now_is_refused(box, capfd, code, place):
    box.write("proc/mounts", box.read("proc/mounts") + f"/dev/mapper/{code} {place} ext4 rw,nosuid,nodev 0 0\n")
    refused(capfd, f"{code} is open at {place}: close it first: {typed.line('cleanroom', 'close')}", "open", "c07", "--dry-run")


# The programs

def job(number, state, pid=None):
    """A job as card keeps it; of this test's own process, which lives, unless told."""
    return {"id": number, "who": "film", "command": ["true"], "state": state, "pid": pid or os.getpid(), "added": 1, "started": 2 if state == "running" else None, "limit": 3600,
            "name": None, "expect": None, "uses": [], "keeps": []}


@pytest.mark.parametrize("jobs, words", [([job(7, "running"), job(8, "waiting")], "2 run or wait"), ([job(8, "waiting")], "1 runs or waits")])
def test_a_job_of_the_card_is_refused_whether_it_runs_or_waits(box, capfd, jobs, words):
    box.write("data/work/card-queue/state.json", json.dumps({"next": 9, "jobs": jobs, "reservation": None, "ended": []}))
    refused_for(capfd, f"the card's jobs: {words}: {typed.card('/data/work/card-queue', 'status')} says which (expected none)")


def test_a_job_that_a_power_cut_ended_is_no_hindrance(box, capfd):
    box.write("data/work/card-queue/state.json", json.dumps({"next": 9, "jobs": [job(7, "running", pid=2**30)], "reservation": None, "ended": []}))
    assert look(capfd)[0] == 0


def test_a_queue_that_cannot_be_read_is_not_taken_for_empty(box, capfd):
    box.write("data/work/card-queue/state.json", "{")
    refused_for(capfd, "the card's jobs: /data/work/card-queue/state.json cannot be read: move it aside, and card will start a fresh one (the queue and its record are lost) (expected none)")


def test_a_program_that_writes_on_the_work_disk_is_named(box, capfd):
    box.program(812, "python3", "/data/work/film-director-tools/takes/one.mp4")
    refused_for(capfd, "programs writing on /data/work: python3 (812): /data/work/film-director-tools/takes/one.mp4 (expected none)")


def test_what_cleanroom_moves_or_stops_itself_is_no_hindrance(box, capfd):
    """The command log and the journal are moved, and the programs of server-boot stopped, before the disk is made read-only."""
    box.program(600, "auditd", "/data/work/log/audit/audit.log", group="system.slice/auditd.service")
    box.program(601, "systemd-journal", "/data/work/log/journal/ab/system.journal", "0100002", "system.slice/systemd-journald.service")
    box.program(602, "python3", "/data/work/in-house-tools/boot/page.log", "0102001", "system.slice/server-boot-in-house-tools.page.service")
    assert look(capfd)[0] == 0


def test_a_program_that_only_calls_itself_auditd_is_named(box, capfd):
    box.program(813, "auditd", "/data/work/x")
    refused_for(capfd, "programs writing on /data/work: auditd (813): /data/work/x (expected none)")


def test_reading_there_and_writing_elsewhere_are_no_hindrance(box, capfd):
    box.program(814, "less", "/data/work/a", "0100000")
    box.program(815, "vim", "/data/workshop/b")
    assert look(capfd)[0] == 0


# The settings

def test_without_settings_it_is_refused(box, capfd):
    (box.root / "etc/cleanroom.conf").unlink()
    refused(capfd, "there is no /etc/cleanroom.conf: it names the card's folder (CARD=/data/work/card-queue, say)", "open", "c07", "--dry-run")


@pytest.mark.parametrize("line, why", [("COLOUR=red", "line 1: 'COLOUR' is no setting: the settings are CARD, EMPTY, FOLDER and PAGE"),
                                       ("FOLDER", "line 1: not KEY=value: 'FOLDER'"),
                                       ("FOLDER=/home/ana", "line 1: FOLDER: /home/ana is not a folder under /data/work"),
                                       ("FOLDER=/data/work/../../etc", "line 1: FOLDER: /data/work/../../etc is not a folder under /data/work"),
                                       ("FOLDER=/data/work", "line 1: FOLDER: /data/work is not a folder under /data/work"),
                                       ("FOLDER=/data/work/gone", "line 1: FOLDER: there is no folder /data/work/gone")])
def test_a_wrong_line_in_the_settings_is_named(box, capfd, line, why):
    box.write("etc/cleanroom.conf", line + "\n")
    refused(capfd, f"/etc/cleanroom.conf: {why}", "open", "c07", "--dry-run")


# Status

def status(capfd):
    capfd.readouterr()
    return cleanroom("status"), capfd.readouterr()


def test_status_with_no_drive_open(box, capfd):
    assert status(capfd) == (0, ("cleanroom: no private drive is open, and none has been since the start\n", ""))


def test_status_after_a_drive_was_closed(box, capfd):
    box.write("run/miao/opened", "c07\n")
    assert status(capfd) == (0, ("cleanroom: no private drive is open; c07 was, since the start: restart the machine before another is opened\n", ""))


def test_status_with_a_drive_open(box, capfd):
    box.write("run/miao/opened", "c07\n")
    box.write("run/miao/open", "c07\n")
    box.write("dev/mapper/c07", "/dev/sda\n")
    box.write("proc/mounts", box.read("proc/mounts").replace("/data/work ext4 rw", "/data/work ext4 ro") + "/dev/mapper/c07 /mnt/client/c07 ext4 rw,nosuid,nodev 0 0\n"
              "overlay /data/work overlay rw,lowerdir=/run/cleanroom-lower,upperdir=/mnt/client/c07/cleanroom/work-upper,workdir=/mnt/client/c07/cleanroom/work-wd,metacopy=on 0 0\n")
    assert status(capfd) == (0, ("cleanroom: c07 is open at /mnt/client/c07\n", ""))


def test_status_with_a_drive_that_was_opened_only_half_way(box, capfd):
    """cleanroom was killed before /data/work was made read-only: the log and the programs may still be on the machine's own disk."""
    box.write("dev/mapper/c07", "/dev/sda\n")
    box.write("proc/mounts", box.read("proc/mounts") + "/dev/mapper/c07 /mnt/client/c07 ext4 rw,nosuid,nodev 0 0\n")
    assert status(capfd) == (3, ("", f"cleanroom: c07 is at /mnt/client/c07, but its opening was not finished, and /data/work can still be written: do no private work; run {typed.line('cleanroom', 'close')}, and restart\n"))


# Refusals and flags

@pytest.mark.parametrize("args", [("open", "c07", "--dry-run"), ("status",)])
def test_it_needs_root(box, capfd, monkeypatch, args):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    refused(capfd, "it needs root: run it with sudo in front", *args)


@pytest.mark.parametrize("code", ["C07", "c7", "c0007", "07c", "c07/..", "ana", ""])
def test_a_code_that_is_none_is_refused(box, capfd, code):
    assert cleanroom("open", code, "--dry-run") == 2
    assert "a code is a letter and two or three digits, such as c07" in capfd.readouterr().err


@pytest.mark.parametrize("args", [(), ("open",), ("open", "c07", "--dry"), ("open", "c07", "--network"), ("open", "c07", "c08"), ("status", "c07"), ("look",)])
def test_wrong_arguments_are_refused(box, capfd, args):
    assert cleanroom(*args) == 2
    assert "usage: cleanroom" in capfd.readouterr().err


def test_help_says_the_verbs_and_the_exit_codes(box, capfd):
    assert cleanroom("--help") == 0
    out = capfd.readouterr().out
    assert all(words in out for words in ("cleanroom open CODE", "cleanroom status", "exit codes:"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_says_what_backup_is_and_how_it_ends(box, capfd):
    assert cleanroom("--help") == 0
    out = capfd.readouterr().out
    assert "usage: cleanroom open CODE | backup MAIN BACKUP | status | close" in out
    assert "backup: look at what it says: the two are not the same after the copy, its record could not be kept, the command log is not whole, or something was written to the machine's own disks" in out
    assert "backup: the copy stopped half way, or something could not be put back or locked: restart the machine" in out


# SERVICES in the card's own card.conf (qiang's Request 24, round 1, finding F2; Squirrel, 21 December 2026: "2 do as you suggest")

SERVICES_WHY = ("give a whole path of a folder outside /data/work/card-queue: in a session the card's own folder is a new one, "
                "so a relative path, or one inside it, points at nothing there")


@pytest.mark.parametrize("value", ["services", "./services", '"services"', "/data/work/card-queue/services"])
def test_a_services_folder_that_a_session_would_not_hold_is_refused(box, capfd, value):
    box.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={value}\n")
    refused(capfd, f"/data/work/card-queue/card.conf: SERVICES={value}: {SERVICES_WHY}", "open", "c07", "--dry-run")


@pytest.mark.parametrize("value", ["/data/work/card-services", '"/data/work/card-services"'])
def test_a_whole_path_outside_the_card_folder_is_no_hindrance(box, capfd, value):
    box.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={value}\n")
    assert look(capfd)[0] == 0


def test_a_card_conf_with_no_services_line_is_no_hindrance(box, capfd):
    assert look(capfd)[0] == 0


# A drive that is unlocked and mounted nowhere, and more than one (gardener's Request 54)

UNLOCKED = "c08 is unlocked, though it is mounted nowhere"


def test_status_names_a_drive_that_is_only_unlocked(box, capfd):
    box.write("dev/mapper/c08", "")
    assert status(capfd) == (3, ("", f"cleanroom: {UNLOCKED}: do not unplug it: run {typed.line('cleanroom', 'close')}\n"))


def test_status_names_every_drive_that_is_open(box, capfd):
    box.drives(DRIVE, {**DRIVE, "path": "/dev/sdb", "label": "c08"})
    box.write("dev/mapper/c07", "/dev/sda\n")
    box.write("dev/mapper/c08", "/dev/sdb\n")
    box.write("proc/mounts", box.read("proc/mounts").replace("/data/work ext4 rw", "/data/work ext4 ro") + "/dev/mapper/c07 /mnt/cleanroom-backup/main ext4 ro 0 0\n/dev/mapper/c08 /mnt/cleanroom-backup/copy ext4 rw 0 0\n")
    code, (out, err) = status(capfd)
    assert code == 3 and out == "" and "c07 is open at /mnt/cleanroom-backup/main; c08 is open at /mnt/cleanroom-backup/copy" in err and f"run {typed.line('cleanroom', 'close')}" in err


@pytest.mark.parametrize("args", [("open", "c07"), ("backup", "c07", "c09")])
def test_open_and_backup_want_it_locked_first(box, capfd, args):
    box.write("dev/mapper/c08", "")
    refused(capfd, f"{UNLOCKED}: close it first: {typed.line('cleanroom', 'close')}", *args, "--dry-run")
