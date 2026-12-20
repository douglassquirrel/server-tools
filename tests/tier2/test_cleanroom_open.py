"""Tier 2: cleanroom open, part 2 (question 88; PLAN.md, Settled 183): a private drive opened, with the logs and the folders that programs write in on it, and /data/work read-only; and, when a
step fails, all put back and the drive locked. Stand-ins for cryptsetup, mount, umount and systemctl (tests/stubs/cleanroom); nothing is mounted, so what is on the drive lies at its place."""
import io
import os
import sys

import pytest
from test_cleanroom_checks import AUDIT, box, cleanroom, everything  # noqa: F401

PAGE = "server-boot-in-house-tools.page.service"
PLACE = "/mnt/client/c07"
HELD = f"{PLACE}/cleanroom"
DROP_IN = f"etc/systemd/system/{PAGE}.d/90-cleanroom.conf"
JOURNAL = "etc/systemd/journald.conf.d/zz-cleanroom.conf"
TAKES = "/data/work/film-director-tools/takes"
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
OPENING = ["cryptsetup open /dev/sda c07", f"mount -o ro,nosuid,nodev /dev/mapper/c07 {PLACE}", f"mount -o remount,rw {PLACE}", f"systemctl stop {PAGE}", "systemctl restart auditd", "systemctl restart systemd-journald",
           "mount -o remount,ro /data/work", f"mount --bind {HELD}/work/card-queue /data/work/card-queue", f"mount --bind {HELD}/work/film-director-tools/takes {TAKES}",
           "systemctl daemon-reload", f"systemctl start {PAGE}"]


class Terminal:
    def isatty(self):
        return True


@pytest.fixture
def ready(box, monkeypatch, capfd):  # noqa: F811
    """A machine that is ready, with one program of server-boot running, at its own keyboard."""
    monkeypatch.setattr("servertools.cleanroom.at_a_terminal", lambda: True, raising=False)
    monkeypatch.setattr(sys, "stdin", Terminal())
    box.write(f"etc/systemd/system/{PAGE}", "[Service]\nStandardOutput=append:/data/work/in-house-tools/boot/page.log\n")
    with open(box.folder / "active", "a", encoding="utf-8") as active:
        active.write(f"{PAGE}\n")
    capfd.readouterr()
    return box


def calls(box):  # noqa: F811
    """What was run, but for questions."""
    path = box.folder / "calls"
    return [line for line in path.read_text(encoding="utf-8").splitlines() if " is-active " not in line] if path.exists() else []


def active(box):  # noqa: F811
    return sorted((box.folder / "active").read_text(encoding="utf-8").split())


def opened(capfd, code="c07", left=0):
    """Open it; what was said after the checks."""
    assert cleanroom("open", code) == left
    heard = capfd.readouterr()
    lines = [line[len("cleanroom: "):] for line in heard.out.splitlines()]
    return lines[10:], heard.err


# Opened

@WAITING
def test_the_steps_in_their_order(ready, capfd):
    lines, err = opened(capfd)
    assert err == "" and calls(ready) == OPENING
    assert lines == ["type the drive's passphrase: nothing is shown as you type", f"unlocked, and mounted at {PLACE}", "the first time that this drive is opened here: its folder cleanroom was made",
                     "stopped for now: in-house-tools/page", "the command log is on the drive now, and the journal in memory", "/data/work is read-only until the next start",
                     f"on the drive, in their place: /data/work/card-queue, {TAKES}", "started again, with its output on the drive: in-house-tools/page",
                     f"c07 is open at {PLACE}. When you are done: sudo ./cleanroom close"]


def test_the_command_log_goes_to_the_drive_and_keeps_its_other_settings(ready, capfd):
    opened(capfd)
    assert ready.read("etc/audit/auditd.conf") == AUDIT.replace("/data/work/log/audit", f"{HELD}/log/audit")
    assert (ready.root / HELD.lstrip("/") / "log/audit").stat().st_mode & 0o777 == 0o750
    assert ready.read(JOURNAL).endswith("[Journal]\nStorage=volatile\n")


def test_a_log_setting_that_is_missing_is_added(ready, capfd):
    ready.write("etc/audit/auditd.conf", "log_group = adm")
    opened(capfd)
    assert ready.read("etc/audit/auditd.conf") == f"log_group = adm\nlog_file = {HELD}/log/audit/audit.log\n"


def test_the_folders_on_the_drive_are_as_those_they_stand_for(ready, capfd):
    (ready.root / TAKES.lstrip("/")).chmod(0o770)
    opened(capfd)
    assert (ready.root / HELD.lstrip("/") / "work/film-director-tools/takes").stat().st_mode & 0o777 == 0o770
    assert ready.read(f"{HELD.lstrip('/')}/work/card-queue/card.conf") == "OWNER=ana\n"
    assert "state.json" not in os.listdir(ready.root / HELD.lstrip("/") / "work/card-queue")


def test_what_a_program_says_goes_to_the_drive(ready, capfd):
    opened(capfd)
    assert ready.read(DROP_IN).endswith(f"[Service]\nStandardOutput=append:{HELD}/boot/in-house-tools.page.log\n")
    assert (ready.root / HELD.lstrip("/") / "boot").is_dir() and active(ready) == sorted(["auditd", "systemd-journald", PAGE])


def test_the_marks_say_which_drive_is_open(ready, capfd):
    opened(capfd)
    assert (ready.read("run/miao/client"), ready.read("run/miao/opened")) == ("c07\n", "c07\n")
    assert cleanroom("status") == 0
    assert capfd.readouterr().out == f"cleanroom: c07 is open at {PLACE}\n"


@WAITING
def test_ones_own_drive_has_its_own_place_and_is_no_clients(ready, capfd):
    ready.drives({"path": "/dev/sda", "fstype": "crypto_LUKS", "label": "i01", "model": None, "serial": None})
    lines, _ = opened(capfd, "i01")
    assert lines[-1] == "i01 is open at /mnt/identity. When you are done: sudo ./cleanroom close"
    assert "mount -o ro,nosuid,nodev /dev/mapper/i01 /mnt/identity" in calls(ready)
    assert not (ready.root / "run/miao/client").exists() and ready.read("run/miao/opened") == "i01\n"


def test_the_second_time_the_drive_keeps_what_it_has(ready, capfd):
    held = HELD.lstrip("/")
    ready.write(f"{held}/code", "c07\n")
    ready.write(f"{held}/log/audit/audit.log", "the session before\n")
    ready.write(f"{held}/work/card-queue/state.json", "{}")
    ready.write(f"{held}/work/card-queue/card.conf", "OWNER=old\n")
    lines, _ = opened(capfd)
    assert not any("first time" in line for line in lines)
    assert (ready.read(f"{held}/log/audit/audit.log"), ready.read(f"{held}/work/card-queue/state.json")) == ("the session before\n", "{}")
    assert ready.read(f"{held}/work/card-queue/card.conf") == "OWNER=ana\n"       # the machine's settings, not the old ones


def test_the_cards_services_are_stopped_first(ready, capfd):
    services = ready.root / "data/work/services"
    services.mkdir()
    ready.write("data/work/services/talk.conf", f"START=true\nSTOP=touch {ready.folder / 'stopped'}\nHEALTH=test ! -e {ready.folder / 'stopped'}\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    ready.write("data/work/services/rest.conf", f"START=true\nSTOP=touch {ready.folder / 'wrong'}\nHEALTH=false\nMAINTAINER=us\n")
    (services / "rest.conf").chmod(0o600)
    ready.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")
    lines, _ = opened(capfd)
    assert "stopped for now: in-house-tools/page, the card's service talk" in lines
    assert (ready.folder / "stopped").exists() and not (ready.folder / "wrong").exists()


@WAITING
def test_without_a_card_or_programs_there_is_less_to_do(ready, capfd):
    (ready.root / f"etc/systemd/system/{PAGE}").unlink()
    ready.write("etc/cleanroom.conf", "")
    lines, _ = opened(capfd)
    assert calls(ready) == [*OPENING[:3], *OPENING[4:7]]
    assert not any("stopped" in line or "started" in line or "in their place" in line for line in lines)


def test_a_program_that_does_not_start_again_is_said_and_the_drive_stays_open(ready, capfd):
    (ready.folder / "fails").write_text(f"systemctl start {PAGE}\n", encoding="utf-8")
    lines, err = opened(capfd, left=1)
    assert err == "cleanroom: in-house-tools/page did not start again: systemctl: for the test\n"
    assert lines[-1].startswith(f"c07 is open at {PLACE}.") and ready.read("run/miao/client") == "c07\n"


# Not opened

def not_opened(box, capfd, why, left=3, end="; c07 is locked, and all is as it was", heard=""):  # noqa: F811
    before = {path: held for path, held in everything(box).items() if "/mnt/" not in path}
    running = active(box)
    _, err = opened(capfd, left=left)
    assert err == f"{heard}cleanroom: {why}{end}\n"
    assert {path: held for path, held in everything(box).items() if "/mnt/" not in path} == before
    assert active(box) == running and not list(box.root.glob("dev/mapper/*"))


def test_a_wrong_passphrase_changes_nothing(ready, capfd):
    (ready.folder / "fails").write_text("cryptsetup open\n", encoding="utf-8")
    not_opened(ready, capfd, "c07 was not unlocked", end="; nothing was changed", heard="cryptsetup: for the test\n")
    assert calls(ready) == OPENING[:1]


def test_a_look_that_is_not_passed_opens_nothing(ready, capfd):
    ready.write("run/miao/opened", "c08\n")
    assert cleanroom("open", "c07") == 3
    assert "NOT OK: private drives since the start" in capfd.readouterr().out and calls(ready) == []


def test_a_passphrase_is_never_asked_for_away_from_a_terminal(ready, capfd, monkeypatch):
    """echo WORDS | cleanroom would put them in the command log; and with cleanroom | tail, sudo runs it in the background, where cryptsetup cannot keep what is typed off the screen (seen on
    the throwaway machine, 20 December 2026)."""
    monkeypatch.setattr("servertools.cleanroom.at_a_terminal", lambda: False, raising=False)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr() == ("", "cleanroom: the passphrase must be typed at a terminal, with nothing piped into cleanroom or out of it, or it could be seen; nothing was changed\n")
    assert calls(ready) == []
    assert cleanroom("open", "c07", "--dry-run") == 0


@pytest.mark.parametrize("piped", ["stdin", "stdout", "stderr", None])
def test_a_terminal_is_one_at_all_three(monkeypatch, piped):
    from servertools import cleanroom as command
    for name in ("stdin", "stdout", "stderr"):
        monkeypatch.setattr(sys, name, io.StringIO() if name == piped else Terminal())
    found = command.at_a_terminal()
    monkeypatch.undo()
    assert found == (piped is None)


@WAITING
def test_a_drive_that_says_it_is_another_is_locked_again(ready, capfd):
    ready.write(f"{HELD.lstrip('/')}/code", "c08\n")
    not_opened(ready, capfd, "this drive says that it is c08, not c07")
    assert calls(ready) == [*OPENING[:3], f"umount {PLACE}", "cryptsetup close c07"]


@pytest.mark.parametrize("call", [pytest.param(call, marks=WAITING) if call in OPENING[1:3] else call for call in OPENING[1:9]])
def test_when_a_step_fails_all_is_put_back(ready, capfd, call):
    (ready.folder / "fails-once").write_text(call, encoding="utf-8")
    not_opened(ready, capfd, f"{call.split()[0]}: for the test")
    assert calls(ready)[-1] == "cryptsetup close c07"


@WAITING
def test_the_way_back_is_the_way_there_backwards(ready, capfd):
    (ready.folder / "fails-once").write_text(OPENING[8], encoding="utf-8")
    not_opened(ready, capfd, "mount: for the test")
    assert calls(ready)[9:] == ["umount /data/work/card-queue", "mount -o remount,rw /data/work", "systemctl restart systemd-journald", "systemctl restart auditd", f"systemctl start {PAGE}",
                                f"umount {PLACE}", "cryptsetup close c07"]


def test_a_program_that_does_not_let_go_of_the_work_disk_is_named(ready, capfd):
    ready.program(602, "python3", "/data/work/in-house-tools/boot/page.log", "0102001", f"system.slice/{PAGE}")
    not_opened(ready, capfd, "still writing on /data/work: python3 (602): /data/work/in-house-tools/boot/page.log")


def test_what_cannot_be_put_back_is_said_and_asks_for_a_restart(ready, capfd):
    (ready.folder / "fails").write_text("systemctl restart auditd\n", encoding="utf-8")
    _, err = opened(capfd, left=4)
    assert err == ("cleanroom: systemctl: for the test; and not all could be put back (systemctl: for the test): restart the machine before anything else\n")
    assert calls(ready)[-1] == "cryptsetup close c07"


def test_a_drive_that_cannot_be_locked_again_is_said(ready, capfd):
    (ready.folder / "fails").write_text(f"systemctl restart systemd-journald\numount {PLACE}\n", encoding="utf-8")
    _, err = opened(capfd, left=4)
    assert f"umount: for the test" in err and "restart the machine before anything else" in err  # noqa: F541


def test_stopped_by_hand_half_way_all_is_put_back(ready, capfd, monkeypatch):
    from servertools import cleanroomsteps

    def stop(*_args):
        raise KeyboardInterrupt
    monkeypatch.setattr(cleanroomsteps, "log_to", stop)
    not_opened(ready, capfd, "stopped by hand")


def test_the_cards_services_stay_stopped_and_it_says_so(ready, capfd):
    services = ready.root / "data/work/services"
    services.mkdir()
    ready.write("data/work/services/talk.conf", "START=true\nSTOP=true\nHEALTH=true\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    ready.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")
    (ready.folder / "fails-once").write_text("mount -o remount,ro", encoding="utf-8")
    _, err = opened(capfd, left=3)
    assert err == "cleanroom: mount: for the test; c07 is locked, and all is as it was, but for the card's service talk, which is stopped\n"


def test_killed_half_way_the_drive_still_counts_as_opened(ready, capfd, monkeypatch):
    """A terminal window that is closed kills cleanroom: another drive must still wait for a restart."""
    from servertools import cleanroomsteps

    def killed(*_args):
        raise SystemExit
    monkeypatch.setattr(cleanroomsteps, "log_to", killed)
    with pytest.raises(SystemExit):
        cleanroom("open", "c07")
    assert ready.read("run/miao/opened") == "c07\n"
    capfd.readouterr()
    assert cleanroom("status") == 3
    assert "its opening was not finished" in capfd.readouterr().err


# A backup drive is not opened (PLAN.md, question 117; qiang's Request 21: Squirrel, "be sure it knows ... not opening a backup")



def a_drive_with(box, code, mark):  # noqa: F811
    """A drive with this label, and this mark in its top folder (it lies at its place: nothing is mounted)."""
    box.drives({"path": "/dev/sda", "fstype": "crypto_LUKS", "label": code, "model": None, "serial": None})
    place = "mnt/identity" if code.startswith("i") else f"mnt/client/{code}"
    if mark is not None:
        box.write(f"{place}/.cleanroom-pair", mark)
    return place


def refused_backup(box, capfd, code, words):  # noqa: F811
    """The opening is refused after the passphrase: the drive is locked again, nothing was started, and nothing was written on it."""
    before = everything(box)
    capfd.readouterr()
    assert cleanroom("open", code) == 3
    assert capfd.readouterr().err == f"cleanroom: {words}; {code} is locked, and all is as it was\n"
    place = "/mnt/identity" if code.startswith("i") else f"/mnt/client/{code}"
    assert calls(box) == [f"cryptsetup open /dev/sda {code}", f"mount -o ro,nosuid,nodev /dev/mapper/{code} {place}", f"umount {place}", f"cryptsetup close {code}"]
    assert everything(box) == before
    assert not (box.root / "run/miao/opened").exists() and not (box.root / place.lstrip("/") / "cleanroom").exists()
    assert "remount,rw" not in " ".join(calls(box))      # it was only read: the drive is as it was, byte for byte


@WAITING
def test_a_backup_drive_is_refused_and_the_main_drive_named(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    refused_backup(ready, capfd, "c08", "c08 is the backup of c07: open c07, the main drive, instead (if the main drive is lost or broken: cleanroom open c08 --the-main-drive-is-lost)")
    assert ready.read("mnt/client/c08/.cleanroom-pair") == "MAIN=c07 BACKUP=c08\n"


@WAITING
def test_the_backup_of_ones_own_drive_is_refused_in_the_same_way(ready, capfd):
    a_drive_with(ready, "i02", "MAIN=i01 BACKUP=i02\n")
    refused_backup(ready, capfd, "i02", "i02 is the backup of i01: open i01, the main drive, instead (if the main drive is lost or broken: cleanroom open i02 --the-main-drive-is-lost)")


@WAITING
def test_a_mark_that_cannot_be_read_is_refused_too(ready, capfd):
    a_drive_with(ready, "c08", "garbage\n")
    refused_backup(ready, capfd, "c08", "c08 carries a mark that cannot be read (the mark 'garbage' is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08): "
                   "a drive that may be a backup is not opened; ask whoever made it")


@WAITING
def test_a_mark_of_another_pair_is_refused_too(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c10\n")
    refused_backup(ready, capfd, "c08", "c08 carries the backup mark of another pair, c07 and c10: it is not opened; ask whoever made it")


def test_when_the_main_drive_is_lost_the_backup_can_be_opened_and_becomes_the_main_drive(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    capfd.readouterr()
    assert cleanroom("open", "c08", "--the-main-drive-is-lost") == 0
    said = capfd.readouterr().out
    assert "cleanroom: c08 was the backup of c07 and is the main drive now: it needs a backup of its own (cleanroom backup c08 NEWCODE --adopt)\n" in said
    assert not (ready.root / "mnt/client/c08/.cleanroom-pair").exists()
    assert ready.read("mnt/client/c08/cleanroom/was-a-backup") == "MAIN=c07 BACKUP=c08\n"


def test_the_option_for_a_lost_main_drive_changes_nothing_for_a_drive_that_is_no_backup(ready, capfd):
    a_drive_with(ready, "c07", None)
    capfd.readouterr()
    assert cleanroom("open", "c07", "--the-main-drive-is-lost") == 0
    assert "backup" not in capfd.readouterr().out
    assert not (ready.root / "mnt/client/c07/cleanroom/was-a-backup").exists()
