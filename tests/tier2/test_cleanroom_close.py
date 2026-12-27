"""Tier 2: cleanroom close, part 3 (question 88; PLAN.md, Settled 183): a private drive closed in its three ways (plain, --when-done, --stop-now), what was written meanwhile, and a drive that
was pulled out. The drive is opened first by cleanroom itself; stand-ins as in test_cleanroom_open."""
import json
import os

import pytest
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    AUDIT,
    HELD,
    LOWER,
    PAGE,
    PLACE,
    TAKES,
    active,
    calls,
    ready,
)

from servertools import typed

STATE = "data/work/card-queue/state.json"
CLOSING = [f"syncfs {PLACE}", f"systemctl stop {PAGE}", "systemctl restart auditd", f"syncfs {PLACE}", "umount /data/work", f"umount {LOWER}", f"umount {PLACE}", "cryptsetup close c07"]
CLOSED = ["stopped: in-house-tools/page", "the command log is in memory now, until the next start", "leak check: nothing was written to the machine's own disks while c07 was open",
          "c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot"]
# the last word where card was not asked, or not to the end: nothing else says after it that its services may still run
UNASKED = "c07 is closed and locked: you can unplug it. Card's services may still run with what they read: restart the machine now, before anybody uses it: sudo reboot"
AGAIN = "end it, and close again, or shut the machine down: once it is off, the drive is locked"


@pytest.fixture
def private(ready, capfd, monkeypatch):  # noqa: F811
    """The machine with c07 open, and nothing running but the page."""
    from servertools import cleanroomclose, leakcheck
    monkeypatch.setattr(leakcheck, "ROOT", str(ready.root))
    ready.write("proc/self/mountinfo", "49 1 0:40 / / rw shared:1 - overlay LiveOS_rootfs rw\n60 49 259:1 / /data/work ro shared:90 - ext4 /dev/nvme1n1p1 ro\n")
    ready.slept = []
    monkeypatch.setattr(cleanroomclose, "sleep", ready.slept.append)
    assert cleanroom("open", "c07") == 0
    for path in (ready.root / "data/work").rglob("*"):
        os.utime(path, (1, 1), follow_symlinks=False)
    os.utime(ready.root / "run/miao/opened", (4_000_000_000, 4_000_000_000))    # so that all that the test itself wrote came before
    (ready.folder / "calls").unlink()
    capfd.readouterr()
    return ready


def close(capfd, *args, left=0):
    capfd.readouterr()
    assert cleanroom("close", *args) == left
    heard = capfd.readouterr()
    return [line[len("cleanroom: "):] for line in heard.out.splitlines()], heard.err


def queue(box, *jobs):  # noqa: F811
    box.write(STATE, json.dumps({"next": 9, "jobs": list(jobs), "reservation": None, "ended": []}))


def state(box):  # noqa: F811
    return json.loads(box.read(STATE))


def ends(box, number):  # noqa: F811
    """A job that ends by itself."""
    now = state(box)
    now["jobs"] = [one for one in now["jobs"] if one["id"] != number]
    now["ended"].append({"id": number, "who": "film", "command": ["true"], "exit": 0, "how": "ended", "started": 2, "ended": 3, "name": None, "expect": None})
    box.write(STATE, json.dumps(now))


# Closed

def test_the_steps_in_their_order(private, capfd):
    lines, err = close(capfd)
    assert (err, calls(private), lines) == ("", CLOSING, CLOSED)
    assert PLACE not in private.read("proc/mounts") and "/data/work ext4 ro" in private.read("proc/mounts")


def test_the_command_log_goes_to_memory_and_the_marks_go(private, capfd):
    close(capfd)
    assert private.read("etc/audit/auditd.conf") == AUDIT.replace("/data/work/log/audit", "/run/miao/audit")
    assert (private.root / "run/miao/audit").stat().st_mode & 0o777 == 0o750
    assert not (private.root / "run/miao/client").exists() and not (private.root / "run/miao/closing").exists()
    assert private.read("run/miao/opened") == "c07\n"


def test_with_no_drive_open_there_is_nothing_to_do(box, capfd):  # noqa: F811
    assert close(capfd) == (["no private drive is open: nothing to do"], "")


def test_a_drive_that_is_unlocked_but_not_mounted_is_locked(box, capfd):  # noqa: F811
    box.write("dev/mapper/c07", "")
    lines, _ = close(capfd, left=1)
    assert calls(box) == ["cryptsetup close c07"] and lines[-1].startswith("c07 is closed and locked")
    assert "leak check: NOT made: /run/miao/opened cannot be read (No such file or directory), so it is not known since when to look" in lines


def test_opened_again_in_the_same_start_its_programs_come_back(private, capfd):
    close(capfd)
    (private.folder / "calls").unlink()
    assert active(private) == ["auditd", "systemd-journald"]
    assert cleanroom("open", "c07") == 0
    assert calls(private)[-1] == f"systemctl start {PAGE}" and PAGE in active(private)


def test_the_cards_services_are_stopped(private, capfd):
    services = private.root / "data/work/services"
    services.mkdir()
    private.write("data/work/services/talk.conf", "START=true\nSTOP=true\nHEALTH=true\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    private.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")
    assert "stopped: the card's service talk, in-house-tools/page" in close(capfd)[0]


# In use

def stays_open(box, capfd, why, *args):  # noqa: F811
    _, err = close(capfd, *args, left=3)
    assert err == f"cleanroom: c07 stays open: {why}\n"
    assert calls(box) == [] and box.read("run/miao/client") == "c07\n" and PAGE in active(box) and not (box.root / "run/miao/closing").exists()


def test_a_job_keeps_it_open_and_is_named(private, capfd):
    queue(private, {**job(7, "running"), "name": "scene"}, job(8, "waiting"))
    stays_open(private, capfd, 'job 7 "scene" (film) runs, job 8 (film) waits: let them end, or close with --when-done or --stop-now')


@pytest.mark.parametrize("path, group", [(f"{PLACE}/letter.txt", "user.slice"), (f"{TAKES}/one.mp4", "user.slice"), ("/data/work/card-queue/output/7.log", "user.slice")])
def test_a_program_that_has_a_file_open_there_is_named_though_it_only_reads(private, capfd, path, group):
    private.program(812, "less", path, "0100000", group)
    stays_open(private, capfd, f"in use by less (812): {path}: {AGAIN}")


def test_a_terminal_that_stands_in_the_drive_is_named(private, capfd):
    (private.root / "proc/813/fd").mkdir(parents=True)
    os.symlink(PLACE, private.root / "proc/813/cwd")
    private.write("proc/813/comm", "bash\n")
    stays_open(private, capfd, f"in use by bash (813): {PLACE} (cd / leaves it): {AGAIN}")


def test_the_logs_and_the_page_are_its_own_business(private, capfd):
    private.program(600, "auditd", f"{HELD}/log/audit/audit.log", group="system.slice/auditd.service")
    private.program(602, "sh", f"{HELD}/boot/in-house-tools.page.log", group=f"system.slice/{PAGE}")
    assert close(capfd)[0] == CLOSED


def test_a_service_stopped_before_it_was_refused_is_said(private, capfd):
    services = private.root / "data/work/services"
    services.mkdir()
    private.write("data/work/services/talk.conf", "START=true\nSTOP=true\nHEALTH=true\nMAINTAINER=us\n")
    (services / "talk.conf").chmod(0o600)
    private.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={services}\n")
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    stays_open(private, capfd, f"in use by less (812): {PLACE}/letter.txt: {AGAIN} (the card's service talk was stopped; card starts it when a job needs it)")


# When done

def test_when_done_waits_for_the_job_and_starts_no_other(private, capfd):
    queue(private, job(7, "running"), job(8, "waiting"))
    seen = []

    def wait(_seconds):
        now = state(private)
        seen.append(([one["id"] for one in now["jobs"]], (now["reservation"] or {}).get("who"), private.read("run/miao/closing").split()[0]))
        if len(seen) == 3:
            ends(private, 7)
    from servertools import cleanroomclose
    cleanroomclose.sleep = wait
    lines, err = close(capfd, "--when-done")
    assert err == "" and lines == ["job 8 (film) was waiting, and is taken off the queue", "waiting for job 7 (film) to end; Ctrl-C leaves the drive open", *CLOSED]
    assert seen == [([7], "ana", "c07")] * 3
    assert state(private)["reservation"] is None and calls(private) == CLOSING


def test_when_done_says_that_a_card_which_somebody_else_has_reserved_is_not_held(private, capfd):
    """The README promises that nothing new starts: whoever has the reservation still may."""
    theirs = {"who": "film", "until": 4000000000}
    private.write(STATE, json.dumps({"next": 9, "jobs": [], "reservation": theirs, "ended": []}))
    lines, err = close(capfd, "--when-done")
    assert err == "" and lines == ["card did not let itself be reserved for this closing (somebody else has reserved it, it seems): a job of theirs may still start", *CLOSED]
    assert state(private)["reservation"] == theirs


def test_when_done_waits_for_other_programs_too(private, capfd):
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    from servertools import cleanroomclose
    cleanroomclose.sleep = lambda _seconds: (private.root / "proc/812/fd/3").unlink()
    lines, _ = close(capfd, "--when-done")
    assert lines == [f"waiting for less (812): {PLACE}/letter.txt to end; Ctrl-C leaves the drive open", *CLOSED]


def test_stopped_by_hand_while_it_waits_the_drive_stays_open_and_work_goes_on(private, capfd):
    queue(private, job(7, "running"))

    def stop(_seconds):
        raise KeyboardInterrupt
    from servertools import cleanroomclose
    cleanroomclose.sleep = stop
    stays_open(private, capfd, "stopped by hand", "--when-done")
    assert state(private)["reservation"] is None


# Stop now

def test_stop_now_stops_what_runs_and_what_waits(private, capfd, monkeypatch):
    from servertools import cleanroomclose
    queue(private, job(7, "running"), job(8, "waiting"))
    asked = []

    def stopped(_seconds):
        asked.append([one.get("stop") for one in state(private)["jobs"]])
        ends(private, 7)
    monkeypatch.setattr(cleanroomclose, "sleep", stopped)
    lines, err = close(capfd, "--stop-now")
    assert err == "" and lines == ["job 8 (film) was waiting, and is taken off the queue", "waiting for job 7 (film) to end; Ctrl-C leaves the drive open; if it does not end within some minutes, shut the machine down: once it is off, the drive is locked",
                                   "job 7 (film) is stopped", *CLOSED]
    assert asked == [[True]] and state(private)["reservation"] is None


def test_stop_now_stops_no_program_that_is_no_job(private, capfd):
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    stays_open(private, capfd, f"in use by less (812): {PLACE}/letter.txt: {AGAIN}", "--stop-now")


# What was written meanwhile

def test_what_was_written_to_the_machines_disks_is_listed(private, capfd):
    private.write("data/work/stray.txt", "x")
    os.utime(private.root / "run/miao/opened", (5, 5))
    lines, _ = close(capfd, left=1)
    assert "leak check: NOT OK: written to the machine's own disks while c07 was open:" in lines
    assert any(line.endswith(" /data/work/stray.txt") for line in lines)
    assert not any(PLACE in line for line in lines if "leak" in line or "T" in line[:12]) and lines[-1] == CLOSED[-1]


# Not closed

@pytest.mark.parametrize("call, where", [(CLOSING[1], "open"), (CLOSING[2], "open"), (CLOSING[6], "open"), (CLOSING[7], "unlocked")])
def test_a_step_that_fails_says_that_it_is_not_locked_and_it_can_be_run_again(private, capfd, call, where):
    (private.folder / "fails-once").write_text(f"{call}\n" * (1 + call.endswith("auditd")), encoding="utf-8")          # auditd's is tried twice
    _, err = close(capfd, left=4)
    assert err.startswith(f"cleanroom: {call.split()[0]}: for the test; c07 is NOT locked yet, it is still {where}: close it again ({typed.line('cleanroom', 'close')}), and do not unplug it; if it says the same again: sudo ")
    lines, err = close(capfd)
    assert err == "" and lines[-1] == CLOSED[-1] and not list(private.root.glob("dev/mapper/*"))


# Pulled out

def test_a_drive_that_was_pulled_out_is_let_go_and_a_restart_asked_for(private, capfd):
    private.drives()
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")
    (private.folder / "fails").write_text("cryptsetup close\n", encoding="utf-8")
    lines, err = close(capfd, left=1)
    assert calls(private) == [CLOSING[1], CLOSING[2], "umount -l /data/work", f"umount -l {LOWER}", f"umount -l {PLACE}", "cryptsetup close c07", "cryptsetup status c07"]
    assert lines[0] == "c07 was pulled out while it was open: what was written in its last moments may be lost"
    assert lines[-1] == "c07 is let go, but it is still unlocked until the restart. Restart the machine now, before anything else: sudo reboot; then open c07 again and look at its files" and err == ""


# Flags

@pytest.mark.parametrize("args", [("close", "c07"), ("close", "--when"), ("close", "--when-done", "--stop-now")])
def test_wrong_arguments_are_refused(box, capfd, args):  # noqa: F811
    assert cleanroom(*args) == 2
    assert "usage: cleanroom open CODE | status | close" in capfd.readouterr().err


# What the session changed of the machine's own files

def the_session_changed(private, monkeypatch):
    """A file of the machine's own that the session wrote to (the drive's layer holds a copy), one it deleted (a whiteout), one that is new, and the card's folder, which cleanroom itself made."""
    from servertools import cleanroomsteps
    private.write("run/cleanroom-lower/in-house-tools/direct/film.txt", "machine\n")
    private.write("run/cleanroom-lower/in-house-tools/direct/gone.txt", "machine\n")
    upper = f"{HELD.lstrip('/')}/work-upper"
    private.write(f"{upper}/in-house-tools/direct/film.txt", "machine\nsession\n")
    private.write(f"{upper}/in-house-tools/direct/gone.txt", "")
    private.write(f"{upper}/in-house-tools/direct/new.txt", "session\n")
    monkeypatch.setattr(cleanroomsteps, "is_whiteout", lambda path: str(path).endswith("/gone.txt"), raising=False)


def test_the_machines_own_files_that_the_session_changed_or_deleted_are_listed_at_the_close(private, capfd, monkeypatch):
    the_session_changed(private, monkeypatch)
    lines, err = close(capfd)
    found = [line for line in lines if line.startswith("the machine's own files that this session changed or deleted")]
    assert err == "" and len(found) == 1
    assert found[0].endswith("in-house-tools/direct/film.txt (changed), in-house-tools/direct/gone.txt (deleted)")
    assert "new.txt" not in found[0] and "card-queue" not in found[0]


def test_a_close_that_changed_nothing_of_the_machines_says_nothing_of_it(private, capfd):
    lines, _ = close(capfd)
    assert not any("this session changed or deleted" in line for line in lines)


def test_a_witness_exists_only_while_a_drive_is_open(private, capfd):
    """For programs that must start only with a private drive open (model-manager's request 46): /run/miao/open holds the code from the opening to the closing, own drives included."""
    assert private.read("run/miao/open") == "c07\n"
    close(capfd)
    assert not (private.root / "run/miao/open").exists() and (private.root / "run/miao/opened").exists()


# A services folder that card cannot list (qiang's Request 24, round 1, finding F2): the drive is closed all the same

def test_a_services_folder_that_cannot_be_listed_does_not_keep_the_drive_open(private, capfd):
    private.write("data/work/card-queue/card.conf", "OWNER=ana\nSERVICES=services\n")
    lines, err = close(capfd, left=1)          # 0 until 26 December 2026: one that is loaded runs on (gardener's N1)
    said = [line for line in lines if line.startswith("the card's services could not be listed, so none was stopped by cleanroom: ")]
    assert err == "" and len(said) == 1 and "does not exist" in said[0]
    assert calls(private) == CLOSING and lines[-1] == UNASKED


# No drive is left open unsaid (gardener's Request 54)

COPIES = "/mnt/cleanroom-backup"


@pytest.fixture
def cut_off(private):
    """A backup whose window was closed: both drives are unlocked and mounted, and nobody put anything back."""
    kept = [line for line in private.read("proc/mounts").splitlines(True) if "/dev/mapper/" not in line and LOWER not in line and not line.startswith("overlay ")]
    private.write("proc/mounts", "".join(kept) + f"/dev/mapper/c07 {COPIES}/main ext4 ro,nosuid,nodev 0 0\n/dev/mapper/c08 {COPIES}/copy ext4 rw,nosuid,nodev 0 0\n")
    for code, disk in (("c07", "/dev/sda"), ("c08", "/dev/sdb")):
        private.write(f"dev/mapper/{code}", f"{disk}\n")
    private.drives({"path": "/dev/sda", "fstype": "crypto_LUKS", "label": "c07", "model": "PSSD T7", "serial": "S5TXNS0T111111A"}, {"path": "/dev/sdb", "fstype": "crypto_LUKS", "label": "c08", "model": "PSSD T7", "serial": "S5TXNS0T222222A"})
    return private


def test_after_a_cut_off_backup_one_close_locks_both_and_only_then_says_unplug(cut_off, capfd):
    lines, err = close(capfd)
    assert err == "" and not list(cut_off.root.glob("dev/mapper/*")) and [call for call in calls(cut_off) if "cryptsetup close" in call] == ["cryptsetup close c07", "cryptsetup close c08"]
    assert [line for line in lines if "unplug" in line] == ["c07 is closed and locked, but c08 is still open: do not unplug anything yet",
                                                            "c07 and c08 are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot"]
    assert lines[-1].startswith("c07 and c08 are closed") and "leak check: nothing was written to the machine's own disks while c07 and c08 were open" in lines


def test_the_second_that_cannot_be_locked_is_named_and_nothing_may_be_unplugged(cut_off, capfd):
    (cut_off.folder / "fails-once").write_text("cryptsetup close c08", encoding="utf-8")
    lines, err = close(capfd, left=4)
    assert err == f"cleanroom: cryptsetup: for the test; c08 is NOT locked yet, it is still unlocked: close it again ({typed.line('cleanroom', 'close')}), and do not unplug it; if it says the same again: sudo cryptsetup close c08; or shut the machine down: once it is off, the drive is locked\n"
    assert not any("you can unplug" in line for line in lines)


def test_one_that_is_mounted_and_another_that_is_only_unlocked_are_both_closed(private, capfd):
    private.write("dev/mapper/c08", "")
    lines, _ = close(capfd)
    assert not list(private.root.glob("dev/mapper/*")) and lines[-1].startswith("c07 and c08 are closed and locked: you can unplug them.")


def test_closed_again_after_a_failed_lock_the_leak_check_is_made(private, capfd):
    private.write("data/work/stray.txt", "x")
    os.utime(private.root / "run/miao/opened", (5, 5))
    (private.folder / "fails-once").write_text(CLOSING[7], encoding="utf-8")
    close(capfd, left=4)
    lines, _ = close(capfd, left=1)
    assert "leak check: NOT OK: written to the machine's own disks while c07 was open:" in lines and lines[-1] == CLOSED[-1]


def test_with_no_mark_of_when_it_was_opened_the_leak_check_is_said_not_to_be_made(private, capfd):
    (private.root / "run/miao/opened").unlink()
    lines, _ = close(capfd, left=1)
    assert "leak check: NOT made: /run/miao/opened cannot be read (No such file or directory), so it is not known since when to look" in lines


# A model that card has loaded, whose service file has a fault since

def with_a_faulty_service(box):  # noqa: F811
    box.write("etc/card-services/broken.conf", "NONSENSE\n")
    (box.root / "etc/card-services").chmod(0o755)
    (box.root / "etc/card-services/broken.conf").chmod(0o644)
    box.write("data/work/card-queue/card.conf", f"OWNER=ana\nSERVICES={box.root}/etc/card-services\n")
    box.write(STATE, json.dumps({"next": 9, "jobs": [], "reservation": None, "ended": [], "loaded": {"broken": {"since": 1, "job": None}}}))


def test_close_names_it_and_goes_on(private, capfd):
    with_a_faulty_service(private)
    lines, _ = close(capfd, left=1)          # 0 until 26 December 2026: it runs on, with what it read (gardener's N1)
    assert any(line.startswith("card has broken loaded, and cannot stop it: its service file cannot be used (") for line in lines) and lines[-1] == UNASKED


def test_open_refuses_it_and_puts_all_back(ready, capfd):  # noqa: F811
    with_a_faulty_service(ready)
    assert cleanroom("open", "c07") == 3
    err = capfd.readouterr().err
    assert err.startswith("cleanroom: card has broken loaded, and cannot stop it: its service file cannot be used (") and "c07 is locked, and all is as it was" in err


def changes(private, *steps):
    """What happens at each of close's waits, in turn; then the program has ended."""
    left = list(steps)

    def sleep(_seconds):
        (left.pop(0) if left else lambda: (private.root / "proc/812/fd/3").unlink(missing_ok=True))()
    return sleep


def test_when_done_says_a_program_once_though_it_opens_one_file_after_another(private, capfd, monkeypatch):
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")

    def next_file():
        link = private.root / "proc/812/fd/3"
        link.unlink()
        link.symlink_to(f"{PLACE}/letter-2.txt")
    from servertools import cleanroomclose
    monkeypatch.setattr(cleanroomclose, "sleep", changes(private, next_file))
    lines, _ = close(capfd, "--when-done")
    assert lines == [f"waiting for less (812): {PLACE}/letter.txt to end; Ctrl-C leaves the drive open", *CLOSED]


def test_when_done_says_a_program_that_comes_while_it_waits(private, capfd, monkeypatch):
    private.program(812, "less", f"{PLACE}/letter.txt", "0100000")

    def another():
        (private.root / "proc/812/fd/3").unlink()
        private.program(813, "vi", f"{PLACE}/notes.txt", "0100001")

    def ends():
        (private.root / "proc/813/fd/3").unlink()
    from servertools import cleanroomclose
    monkeypatch.setattr(cleanroomclose, "sleep", changes(private, another, ends))
    lines, _ = close(capfd, "--when-done")
    assert lines == [f"waiting for less (812): {PLACE}/letter.txt to end; Ctrl-C leaves the drive open",
                     f"waiting for vi (813): {PLACE}/notes.txt to end; Ctrl-C leaves the drive open", *CLOSED]
