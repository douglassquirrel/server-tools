"""Tier 2: cleanroom open, part 2 (question 88; PLAN.md, Settled 183): a private drive opened, with the logs and the folders that programs write in on it, and /data/work read-only; and, when a
step fails, all put back and the drive locked. Stand-ins for cryptsetup, mount, umount and systemctl (tests/stubs/cleanroom); nothing is mounted, so what is on the drive lies at its place."""
import errno
import io
import json
import os
import sys
from pathlib import Path

import pytest
from test_cleanroom_checks import AUDIT, box, cleanroom, everything  # noqa: F401

from servertools import typed

PAGE = "server-boot-in-house-tools.page.service"
PLACE = "/mnt/client/c07"
HELD = f"{PLACE}/cleanroom"
DROP_IN = f"etc/systemd/system/{PAGE}.d/90-cleanroom.conf"
JOURNAL = "etc/systemd/journald.conf.d/zz-cleanroom.conf"
TAKES = "/data/work/film-director-tools/takes"
LOWER = "/run/cleanroom-lower"          # the machine's own /data/work, bound read-only, under the overlay
OPENING = ["cryptsetup open /dev/sda c07", f"mount -o ro,nosuid,nodev /dev/mapper/c07 {PLACE}", f"mount -o remount,rw {PLACE}", f"systemctl stop {PAGE}", "systemctl restart auditd", "systemctl restart systemd-journald",
           "mount -o remount,ro /data/work", f"mount --bind /data/work {LOWER}", f"mount --make-private {LOWER}", f"mount -o remount,bind,ro {LOWER}",
           f"mount -t overlay overlay -o nosuid,nodev,lowerdir={LOWER},upperdir={HELD}/work-upper,workdir={HELD}/work-wd,metacopy=on /data/work",
           "systemctl daemon-reload", f"systemctl start {PAGE}"]


class Terminal:
    def isatty(self):
        return True


class Space:
    """What statvfs says of the drive: 100 GiB, 40 GiB of it free for a program."""
    f_frsize, f_blocks, f_bavail, f_bfree = 4096, 26214400, 10485760, 10485760


@pytest.fixture
def ready(box, monkeypatch, capfd):  # noqa: F811
    """A machine that is ready, with one program of server-boot running, at its own keyboard."""
    monkeypatch.setattr("servertools.cleanroom.at_a_terminal", lambda: True, raising=False)
    monkeypatch.setattr(sys, "stdin", Terminal())
    monkeypatch.setattr("os.statvfs", lambda path: Space())
    box.write(f"etc/systemd/system/{PAGE}", "[Service]\nStandardOutput=append:/data/work/in-house-tools/boot/page.log\n")
    with open(box.folder / "active", "a", encoding="utf-8") as active:
        active.write(f"{PAGE}\n")
    for place in (PLACE, "/mnt/identity"):                     # as a private drive is made: its top folder shut to other accounts
        (box.root / place.lstrip("/")).mkdir(parents=True, mode=0o700)
    capfd.readouterr()
    return box


def calls(box):  # noqa: F811
    """What was run, but for questions."""
    path = box.folder / "calls"
    return [line for line in path.read_text(encoding="utf-8").splitlines() if " is-active " not in line] if path.exists() else []


def locked_last(box):  # noqa: F811
    """Whether the way back ends with the lock, and after it only puts the machine's own things back: the work disk, the logs on it, and what ran."""
    those = calls(box)
    while those and those[-1].startswith(("systemctl start ", "systemctl restart ", "systemctl reset-failed ", "mount -o remount,rw /data/work")):
        those.pop()
    return those[-1:] == ["cryptsetup close c07"]


def active(box):  # noqa: F811
    return sorted((box.folder / "active").read_text(encoding="utf-8").split())


def kept_on_the_drive(box, name, text):  # noqa: F811
    """A file in the drive's own folder, which is as cleanroom makes it: shut to other accounts."""
    box.write(f"{HELD.lstrip('/')}/{name}", text)
    (box.root / HELD.lstrip("/")).chmod(0o700)


def after_the_look(lines):
    """What was said after the line that ends the look at the machine; all, if there was none."""
    ends = [number for number, line in enumerate(lines) if " passed: " in line]
    return lines[ends[0] + 1:] if ends else lines


def opened(capfd, code="c07", left=0, more=()):
    """Open it; what was said after the checks."""
    assert cleanroom("open", code, *more) == left
    heard = capfd.readouterr()
    lines = [line[len("cleanroom: "):] for line in heard.out.splitlines()]
    return after_the_look(lines), heard.err


# Opened

def test_the_steps_in_their_order(ready, capfd):
    lines, err = opened(capfd)
    assert err == "" and calls(ready) == OPENING
    assert lines == ["type the drive's passphrase: nothing is shown as you type", f"unlocked, and mounted at {PLACE}", "c07 has 40.0 GiB free of 100.0 GiB",
                     "the first time that this drive is opened here: its folder cleanroom was made",
                     "stopped for now: in-house-tools/page", "the command log is on the drive now, and the journal in memory", "/data/work is read-only until the next start",
                     "from now on everything written under /data/work lands on the drive", "the FOLDER lines of /etc/cleanroom.conf are not used any more: they can be taken out",
                     "started again, with its output on the drive: in-house-tools/page",
                     "beside the drive, as added with no condition on one (--only-if-exists or --not-if-exists /run/miao/open): in-house-tools/page",
                     f"c07 is open at {PLACE}. When you are done: {typed.line('cleanroom', 'close')}"]


def test_the_free_space_of_the_drive_is_said_as_soon_as_it_is_mounted(ready, capfd):
    lines, _ = opened(capfd)
    assert lines[lines.index(f"unlocked, and mounted at {PLACE}") + 1] == "c07 has 40.0 GiB free of 100.0 GiB"


def test_a_drive_whose_free_space_cannot_be_read_is_still_opened_and_the_line_says_so(ready, capfd, monkeypatch):
    def broken(path):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr("os.statvfs", broken)
    lines, _ = opened(capfd)
    assert lines[lines.index(f"unlocked, and mounted at {PLACE}") + 1] == "the free space of c07 could not be read: Input/output error"


def test_the_command_log_goes_to_the_drive_and_keeps_its_other_settings(ready, capfd):
    opened(capfd)
    assert ready.read("etc/audit/auditd.conf") == AUDIT.replace("/data/work/log/audit", f"{HELD}/log/audit")
    assert (ready.root / HELD.lstrip("/") / "log/audit").stat().st_mode & 0o777 == 0o750
    assert ready.read(JOURNAL).endswith("[Journal]\nStorage=volatile\n")


def test_a_log_setting_that_is_missing_is_added(ready, capfd):
    ready.write("etc/audit/auditd.conf", "log_group = adm")
    opened(capfd)
    assert ready.read("etc/audit/auditd.conf") == f"log_group = adm\nlog_file = {HELD}/log/audit/audit.log\n"


def test_the_overlay_has_its_layers_on_the_drive_and_the_machines_disk_below_it_read_only(ready, capfd):
    opened(capfd)
    held = ready.root / HELD.lstrip("/")
    assert (held / "work-upper").is_dir() and (held / "work-wd").is_dir()
    mounts = ready.read("proc/mounts")
    assert f"overlay /data/work overlay rw,nosuid,nodev,lowerdir={LOWER},upperdir={HELD}/work-upper,workdir={HELD}/work-wd,metacopy=on 0 0" in mounts
    assert f"/dev/work {LOWER} ext4" in mounts


def test_the_card_folder_in_the_layer_holds_only_the_machines_card_conf_and_hides_the_machines_own_state(ready, capfd, monkeypatch):
    marked = []
    monkeypatch.setattr("os.setxattr", lambda path, name, value: marked.append((str(path).replace(str(ready.root), ""), name, value)), raising=False)
    ready.write("data/work/card-queue/state.json", json.dumps({"next": 1, "jobs": [], "reservation": None, "ended": []}))
    (ready.root / "data/work/card-queue").chmod(0o750)
    opened(capfd)
    own = ready.root / HELD.lstrip("/") / "work-upper/card-queue"
    assert os.listdir(own) == ["card.conf"] and ready.read(f"{HELD.lstrip('/')}/work-upper/card-queue/card.conf") == "OWNER=ana\n"
    assert own.stat().st_mode & 0o777 == 0o750
    assert marked == [(f"{HELD}/work-upper/card-queue", "trusted.overlay.opaque", b"y")]


def test_the_top_folder_of_the_layer_has_the_rights_of_the_machines_work_folder(ready, capfd):
    """The overlay shows the upper layer's top folder as /data/work's own (kernel: for a folder in both layers only the upper one's owner and rights show): so it must be made like the machine's."""
    (ready.root / "data/work").chmod(0o750)
    opened(capfd)
    assert (ready.root / HELD.lstrip("/") / "work-upper").stat().st_mode & 0o7777 == 0o750


def test_the_top_folder_of_the_layer_has_the_owner_of_the_machines_work_folder(ready, capfd, monkeypatch):
    given = []
    monkeypatch.setattr("shutil.chown", lambda path, user=None, group=None: given.append((str(path).replace(str(ready.root), ""), user, group)))
    own = (ready.root / "data/work").stat()
    opened(capfd)
    assert (f"{HELD}/work-upper", own.st_uid, own.st_gid) in given


def test_the_second_time_the_top_folder_takes_the_rights_the_machines_work_folder_has_now(ready, capfd):
    held = ready.root / HELD.lstrip("/")
    held.mkdir(mode=0o700)
    (held / "work-upper").mkdir()
    (held / "work-upper").chmod(0o700)
    (ready.root / "data/work").chmod(0o755)
    opened(capfd)
    assert (held / "work-upper").stat().st_mode & 0o7777 == 0o755


def metacopy_in_the_layer(ready, monkeypatch, rel, size=3):
    """A file in the drive's layer that holds only the machine's data (as the overlay marks it): the layer's entry, and the look at the marks."""
    layer = ready.root / HELD.lstrip("/") / "work-upper"
    file = layer / rel
    kept_on_the_drive(ready, f"work-upper/{rel}", "x" * size)

    def marks(path, name, follow_symlinks=True):
        if str(path) == str(file) and name == "trusted.overlay.metacopy":
            return b""
        raise OSError(61, "No data available")
    monkeypatch.setattr("os.getxattr", marks, raising=False)
    return file


def test_a_layer_that_holds_only_part_of_a_file_the_machine_has_since_deleted_says_so_and_the_drive_still_opens(ready, capfd, monkeypatch):
    metacopy_in_the_layer(ready, monkeypatch, "proj/big.bin")
    lines, _ = opened(capfd)
    said = ["1 of the drive's entries holds only part of a file or folder of the machine, and the machine has changed it since the last session:",
            "  /data/work/proj/big.bin: the machine has deleted it: opening it will give an I/O error"]
    assert said == lines[lines.index(said[0]):][:2]
    assert lines.index(said[0]) < next(n for n, line in enumerate(lines) if line.startswith("from now on everything written under /data/work"))


def test_a_layer_whose_files_the_machine_has_not_changed_says_nothing_of_it(ready, capfd, monkeypatch):   # a control: passes before the code, and must keep passing
    file = metacopy_in_the_layer(ready, monkeypatch, "proj/big.bin")
    machine = ready.root / "data/work/proj/big.bin"
    machine.parent.mkdir(parents=True, exist_ok=True)
    machine.write_bytes(b"x" * 3)
    stamp = file.stat().st_mtime_ns
    os.utime(machine, ns=(stamp, stamp))
    lines, _ = opened(capfd)
    assert not [line for line in lines if "the drive's entries" in line or "the drive's entry" in line]


def test_a_drive_whose_filesystem_cannot_hold_an_overlay_is_refused_and_locked(ready, capfd):
    (ready.folder / "fstype").write_text("exfat", encoding="utf-8")
    not_opened(ready, capfd, "c07 holds an exfat filesystem: the overlay under /data/work needs ext4 or xfs")


def test_folder_lines_in_the_settings_are_read_and_not_used(ready, capfd):
    lines, _ = opened(capfd)
    assert "the FOLDER lines of /etc/cleanroom.conf are not used any more: they can be taken out" in lines
    assert not (ready.root / HELD.lstrip("/") / "work/film-director-tools").exists()


def test_without_folder_lines_there_is_no_note(ready, capfd):
    ready.write("etc/cleanroom.conf", "CARD=/data/work/card-queue\n")
    lines, _ = opened(capfd)
    assert not any("FOLDER" in line for line in lines)


def test_what_a_program_says_goes_to_the_drive(ready, capfd):
    opened(capfd)
    assert ready.read(DROP_IN).endswith(f"[Service]\nStandardOutput=append:{HELD}/boot/in-house-tools.page.log\nEnvironment=SERVER_BOOT_LOG=\n")
    assert (ready.root / HELD.lstrip("/") / "boot").is_dir() and active(ready) == sorted(["auditd", "systemd-journald", PAGE])


def test_the_marks_say_which_drive_is_open(ready, capfd):
    opened(capfd)
    assert (ready.read("run/miao/client"), ready.read("run/miao/opened")) == ("c07\n", "c07\n")
    assert cleanroom("status") == 0
    assert capfd.readouterr().out == f"cleanroom: c07 is open at {PLACE}\n"


def test_ones_own_drive_has_its_own_place_and_is_no_clients(ready, capfd):
    ready.drives({"path": "/dev/sda", "fstype": "crypto_LUKS", "label": "i01", "model": None, "serial": None})
    lines, _ = opened(capfd, "i01")
    assert lines[-1] == f"i01 is open at /mnt/identity. When you are done: {typed.line('cleanroom', 'close')}"
    assert "mount -o ro,nosuid,nodev /dev/mapper/i01 /mnt/identity" in calls(ready)
    assert not (ready.root / "run/miao/client").exists() and ready.read("run/miao/opened") == "i01\n"


def test_the_second_time_the_drive_keeps_what_it_has(ready, capfd):
    held = HELD.lstrip("/")
    kept_on_the_drive(ready, "code", "c07\n")
    ready.write(f"{held}/log/audit/audit.log", "the session before\n")
    ready.write(f"{held}/work-upper/card-queue/state.json", "{}")
    ready.write(f"{held}/work-upper/card-queue/card.conf", "OWNER=old\n")
    lines, _ = opened(capfd)
    assert not any("first time" in line for line in lines)
    assert (ready.read(f"{held}/log/audit/audit.log"), ready.read(f"{held}/work-upper/card-queue/state.json")) == ("the session before\n", "{}")
    assert ready.read(f"{held}/work-upper/card-queue/card.conf") == "OWNER=ana\n"       # the machine's settings, not the old ones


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


def test_without_a_card_or_programs_there_is_less_to_do(ready, capfd):
    (ready.root / f"etc/systemd/system/{PAGE}").unlink()
    ready.write("etc/cleanroom.conf", "")
    lines, _ = opened(capfd)
    assert calls(ready) == [*OPENING[:3], *OPENING[4:11]]
    assert not any("stopped" in line or "started" in line or "in their place" in line for line in lines)


def test_a_program_that_does_not_start_again_is_said_and_the_drive_stays_open(ready, capfd):
    (ready.folder / "fails").write_text(f"systemctl start {PAGE}\n", encoding="utf-8")
    lines, err = opened(capfd, left=1)
    assert err == "cleanroom: in-house-tools/page did not start again: systemctl: for the test\n"
    assert lines[-1].startswith(f"c07 is open at {PLACE}.") and ready.read("run/miao/client") == "c07\n"


# For a private training: the pages left stopped, and what other accounts can reach at the drive's top (question 165)

LEFT_STOPPED = f"left stopped, as told: in-house-tools/page; to start one: {typed.line('server-boot', '--here', 'start', '--who', 'WHO', '--name', 'NAME')}"


def test_the_pages_can_be_left_stopped(ready, capfd):
    lines, err = opened(capfd, more=("--pages-stopped",))
    assert err == "" and calls(ready) == OPENING[:-1]
    assert PAGE not in active(ready)
    assert lines[-2:] == [LEFT_STOPPED, f"c07 is open at {PLACE}. When you are done: {typed.line('cleanroom', 'close')}"]
    assert not any("started again" in line for line in lines)


def test_a_page_started_by_hand_after_that_still_writes_on_the_drive(ready, capfd):
    opened(capfd, more=("--pages-stopped",))
    assert f"append:{HELD}/boot/in-house-tools.page.log" in ready.read(DROP_IN)


def test_with_no_pages_there_is_nothing_to_leave_stopped(ready, capfd):
    (ready.root / f"etc/systemd/system/{PAGE}").unlink()
    lines, err = opened(capfd, more=("--pages-stopped",))
    assert err == "" and not any("left stopped" in line for line in lines)


def top_of_the_drive(ready, mode):
    top = ready.root / PLACE.lstrip("/")
    (top / "add-ons").mkdir()
    (top / "add-ons").chmod(0o700)
    (top / "notes.txt").write_text("words\n", encoding="utf-8")
    (top / "notes.txt").chmod(0o644)
    top.chmod(mode)


def test_what_other_accounts_can_reach_at_the_top_of_the_drive_is_said_and_the_drive_is_open(ready, capfd):
    top_of_the_drive(ready, 0o711)
    lines, err = opened(capfd, left=1)
    assert err == (f"cleanroom: programs of other accounts, such as the pages, can reach this at the top of the drive: notes.txt (mode 644); only add-ons is meant for them. "
                   f"To shut one: sudo chmod go= {PLACE}/NAME\n")
    assert lines[-1].startswith(f"c07 is open at {PLACE}.") and ready.read("run/miao/open") == "c07\n"


def test_a_drive_whose_top_is_shut_has_nothing_said_of_it(ready, capfd):      # a control: passes before the code, and must keep passing
    top_of_the_drive(ready, 0o700)
    assert opened(capfd)[1] == ""


def test_a_top_folder_that_cannot_be_looked_at_is_said_and_the_drive_is_open(ready, capfd, monkeypatch):
    def look(path):
        raise PermissionError(errno.EACCES, "Permission denied")
    monkeypatch.setattr("os.scandir", look)
    _, err = opened(capfd, left=1)
    assert err == "cleanroom: what other accounts can reach at the top of the drive could not be looked at: Permission denied\n"


def test_a_shortened_flag_is_refused(ready, capfd):
    assert cleanroom("open", "c07", "--pages") == 2
    assert calls(ready) == []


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
    assert calls(ready) == [*OPENING[:1], "cryptsetup status c07"]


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


def test_a_drive_that_says_it_is_another_is_locked_again(ready, capfd):
    kept_on_the_drive(ready, "code", "c08\n")
    not_opened(ready, capfd, "this drive says that it is c08, not c07")
    assert calls(ready) == [*OPENING[:3], f"umount {PLACE}", "cryptsetup close c07"]


NEVER_KEPT = ("this drive's name was never kept on it (it was pulled out, or the machine lost its power, soon after it was first opened): c07 is written on it again; "
              "look whether all the files of that session are there")


def test_the_drives_name_is_on_the_drive_itself_before_anything_else_is_done(ready, capfd, monkeypatch):
    """A drive pulled out 16 seconds after its first opening kept an empty name, and was refused from then on (a throwaway machine, 24 December 2026)."""
    held, done = ready.root / HELD.lstrip("/"), []
    names = {"code.new": lambda: held / "code.new", "cleanroom": lambda: held, "the drive": lambda: held.parent}

    def fsync(fd):
        for name, path in names.items():
            if path().exists() and os.path.samestat(os.fstat(fd), path().stat()):
                done.append((name, path().read_text(encoding="utf-8")) if name == "code.new" else name)
    replace = os.replace
    monkeypatch.setattr("os.fsync", fsync)
    monkeypatch.setattr("os.replace", lambda a, b: (done.append(f"{Path(a).name} to {Path(b).name}"), replace(a, b)))
    opened(capfd)
    assert done[:4] == [("code.new", "c07\n"), "code.new to code", "cleanroom", "the drive"]
    assert (held / "code").read_text(encoding="utf-8") == "c07\n"
    assert not (held / "code.new").exists()


@pytest.mark.parametrize("kept", ["", "\n"])
def test_a_drive_whose_name_was_never_kept_is_named_again_and_opened(ready, capfd, kept):
    kept_on_the_drive(ready, "code", kept)
    ready.write(f"{HELD.lstrip('/')}/work-upper/film.txt", "words\n")
    said, _ = opened(capfd)
    assert NEVER_KEPT in said
    assert "the first time that this drive is opened here" not in said
    assert (ready.root / HELD.lstrip("/") / "code").read_text(encoding="utf-8") == "c07\n"
    assert (ready.root / HELD.lstrip("/") / "work-upper/film.txt").read_text(encoding="utf-8") == "words\n"


def test_a_drive_that_cannot_keep_its_name_is_locked_again(ready, capfd, monkeypatch):
    def fsync(fd):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr("os.fsync", fsync)
    not_opened(ready, capfd, "the drive's name cannot be written on it: Input/output error")
    assert calls(ready)[-2:] == [f"umount {PLACE}", "cryptsetup close c07"]
    assert not (ready.root / HELD.lstrip("/") / "code").exists()


@pytest.mark.parametrize("call", [c for c in OPENING[1:11]])
def test_when_a_step_fails_all_is_put_back(ready, capfd, call):
    (ready.folder / "fails-once").write_text(f"{call}\n" * (1 + call.endswith("auditd")), encoding="utf-8")          # auditd's is tried twice
    not_opened(ready, capfd, f"{call.split()[0]}: for the test")
    assert locked_last(ready)


def test_the_way_back_is_the_way_there_backwards(ready, capfd):
    """But for what lies on the work disk: the command log goes to memory, so that the drive can be unmounted, and the rest waits until it is locked."""
    (ready.folder / "fails-once").write_text(OPENING[10], encoding="utf-8")
    not_opened(ready, capfd, "mount: for the test")
    assert calls(ready)[11:] == [f"umount {LOWER}", "systemctl restart auditd", f"umount {PLACE}", "cryptsetup close c07",
                                "mount -o remount,rw /data/work", "systemctl restart systemd-journald", "systemctl restart auditd", f"systemctl start {PAGE}"]


def test_a_program_that_does_not_let_go_of_the_work_disk_is_named(ready, capfd):
    ready.program(602, "python3", "/data/work/in-house-tools/boot/page.log", "0102001", f"system.slice/{PAGE}")
    not_opened(ready, capfd, "still writing on /data/work, or standing in it: python3 (602): /data/work/in-house-tools/boot/page.log")


def test_what_cannot_be_put_back_is_said_and_asks_for_a_restart(ready, capfd):
    (ready.folder / "fails").write_text("systemctl restart auditd\n", encoding="utf-8")
    lines, err = opened(capfd, left=4)
    assert err == ("cleanroom: systemctl: for the test; and not all could be put back (systemctl: for the test): restart the machine before anything else\n")
    assert any(line.startswith("note: the command log cannot be moved off the drive (systemctl: for the test): auditd is stopped") for line in lines)
    assert locked_last(ready)


def test_a_drive_that_cannot_be_locked_again_is_said(ready, capfd):
    (ready.folder / "fails").write_text(f"systemctl restart systemd-journald\numount {PLACE}\n", encoding="utf-8")
    _, err = opened(capfd, left=4)
    assert f"umount: for the test" in err and "restart the machine before anything else" in err  # noqa: F541


def test_stopped_by_hand_half_way_all_is_put_back(ready, capfd, monkeypatch):
    from servertools import cleanroomsteps

    real = cleanroomsteps.log_to

    def stop(*_args):
        monkeypatch.setattr(cleanroomsteps, "log_to", real)          # once: a stop on the way back is not heard, and the way back moves the log too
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


def test_a_backup_drive_is_refused_and_the_main_drive_named(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    refused_backup(ready, capfd, "c08", f"c08 is the backup of c07: open c07, the main drive, instead (if the main drive is lost or broken: {typed.line('cleanroom', 'open', 'c08', '--the-main-drive-is-lost')})")
    assert ready.read("mnt/client/c08/.cleanroom-pair") == "MAIN=c07 BACKUP=c08\n"


def test_the_backup_of_ones_own_drive_is_refused_in_the_same_way(ready, capfd):
    a_drive_with(ready, "i02", "MAIN=i01 BACKUP=i02\n")
    refused_backup(ready, capfd, "i02", f"i02 is the backup of i01: open i01, the main drive, instead (if the main drive is lost or broken: {typed.line('cleanroom', 'open', 'i02', '--the-main-drive-is-lost')})")


def test_a_mark_that_cannot_be_read_is_refused_too(ready, capfd):
    a_drive_with(ready, "c08", "garbage\n")
    refused_backup(ready, capfd, "c08", "c08 carries a mark that cannot be read (the mark 'garbage' is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08): "
                   "a drive that may be a backup is not opened; ask whoever made it")


def test_a_mark_of_another_pair_is_refused_too(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c10\n")
    refused_backup(ready, capfd, "c08", "c08 carries the backup mark of another pair, c07 and c10: it is not opened; ask whoever made it")


def test_when_the_main_drive_is_lost_the_backup_can_be_opened_and_becomes_the_main_drive(ready, capfd):
    a_drive_with(ready, "c08", "MAIN=c07 BACKUP=c08\n")
    capfd.readouterr()
    assert cleanroom("open", "c08", "--the-main-drive-is-lost") == 0
    said = capfd.readouterr().out
    assert f"cleanroom: c08 was the backup of c07 and is the main drive now: it needs a backup of its own ({typed.line('cleanroom', 'backup', 'c08', 'NEWCODE', '--adopt')})\n" in said
    assert not (ready.root / "mnt/client/c08/.cleanroom-pair").exists()
    assert ready.read("mnt/client/c08/cleanroom/was-a-backup") == "MAIN=c07 BACKUP=c08\n"


def test_the_option_for_a_lost_main_drive_changes_nothing_for_a_drive_that_is_no_backup(ready, capfd):
    a_drive_with(ready, "c07", None)
    capfd.readouterr()
    assert cleanroom("open", "c07", "--the-main-drive-is-lost") == 0
    assert "backup" not in capfd.readouterr().out
    assert not (ready.root / "mnt/client/c07/cleanroom/was-a-backup").exists()


# A program that starts only while /run/miao/open is there (server-boot add --only-if-exists /run/miao/open; Settled 191, the private page): it does not run when the drive is
# opened, so it is not among the programs that ran; cleanroom open starts it all the same, after the witness is made, with its output on the drive.

PRIVATE = "server-boot-model-manager-tools.private-page.service"
CONDITIONAL = ('# server-boot {"who": "model-manager-tools", "name": "private-page", "user": "miao", "folder": "/data/work/model-manager-tools", '
               '"program": ["/opt/page"], "only_if": "/run/miao/open"}\n[Unit]\nConditionPathExists=/run/miao/open\n')


def test_a_program_that_starts_only_with_the_drive_open_is_started_after_the_opening(ready, capfd):
    ready.write(f"etc/systemd/system/{PRIVATE}", CONDITIONAL)
    opened(capfd)
    assert calls(ready)[-2:] == [f"systemctl start {PAGE}", f"systemctl start {PRIVATE}"]
    assert PRIVATE.replace("server-boot-", "") in ready.read(f"etc/systemd/system/{PRIVATE}.d/90-cleanroom.conf") or "private-page.log" in ready.read(f"etc/systemd/system/{PRIVATE}.d/90-cleanroom.conf")


def test_a_program_with_another_condition_or_none_is_not_started_by_the_opening(ready, capfd):
    ready.write("etc/systemd/system/server-boot-a.b.service", CONDITIONAL.replace('"only_if": "/run/miao/open"', '"only_if": "/run/other"'))
    ready.write("etc/systemd/system/server-boot-c.d.service", '# server-boot {"who": "c", "name": "d", "user": "x", "folder": "/f", "program": ["/p"]}\n[Unit]\n')
    opened(capfd)
    assert calls(ready) == OPENING


def test_a_unit_file_that_is_not_ours_to_read_is_passed_over(ready, capfd):
    ready.write("etc/systemd/system/server-boot-e.f.service", "# server-boot not json\n")
    ready.write("etc/systemd/system/server-boot-g.h.service", "")
    opened(capfd)
    assert calls(ready) == OPENING
