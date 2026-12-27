"""Tier 2: what cleanroom does before it mounts a drive, and on a way back that fails (gardener's reading of c8c3c79, 27 December 2026, 09:39Z, points 1 and 2; PLAN.md, Settled 316). The marks in /run/miao are what every copy to the Mac and every everyday page looks at: whoever stood in the work disk
before them is looked for before the drive can be read, and they go only once the drive is locked; the programs that were stopped start again only then. The machines are those of test_cleanroom_open.py and test_cleanroom_backup.py."""
import pytest
from test_cleanroom_backup import MAIN, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_every_ending import services
from test_cleanroom_open import JOURNAL, PAGE, PLACE, active, calls, opened, ready  # noqa: F401
from test_cleanroom_standing import TAKES, stands

from servertools import cardapart, cleanroomchecks, cleanroomopen, cleanroomsteps, typed

COPY = f"programs standing in /data/work: sh (700): {TAKES}: "


def begins(monkeypatch, where, name, machine, *, after=False):
    """Has a copy to the Mac begin at the moment when this step is taken, or just after it."""
    real, begun = getattr(where, name), []

    def step(*args, **more):
        if not after and not begun:
            begun.append(stands(machine, 700, "sh", TAKES))
        found = real(*args, **more)
        if after and not begun:
            begun.append(stands(machine, 700, "sh", TAKES))
        return found
    monkeypatch.setattr(where, name, step)


# Point 1: who began while the passphrase was typed is looked for before the drive is mounted

def test_a_copy_begun_during_the_passphrase_is_found_before_the_drive_is_mounted(ready, capfd, monkeypatch):  # noqa: F811
    begins(monkeypatch, cleanroomsteps, "unlock", ready)
    _, err = opened(capfd, left=3)
    assert err.startswith(f"cleanroom: {COPY}") and err.endswith("; c07 is locked, and all is as it was\n")
    assert calls(ready) == ["cryptsetup open /dev/sda c07", "cryptsetup close c07"]


def test_and_before_either_drive_of_a_backup_is_unlocked(pair, capfd, monkeypatch):  # noqa: F811
    begins(monkeypatch, cleanroomchecks, "look_for_backup", pair, after=True)
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err.startswith(f"cleanroom: {COPY}") and calls(pair) == []


@pytest.mark.parametrize("verb", ["open", "backup"])
def test_the_mark_is_there_when_that_is_looked_at(request, monkeypatch, verb):
    """A copy that asks for the marks after this look must find one."""
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    real, seen = cleanroomchecks._writers, []

    def writers(*args):
        seen.append((machine.root / "run/miao/opened").exists())
        return real(*args)
    monkeypatch.setattr(cleanroomchecks, "_writers", writers)
    cleanroom(verb, "c07", *(["c08"] if verb == "backup" else []))
    assert seen == [False, True]


def test_a_service_of_cards_that_stands_there_does_not_stop_it_then(ready, capfd):  # noqa: F811
    """As at the first look: it is stopped later. (A control.)"""
    group = "user.slice/user-1000.slice/user@1000.service/card-service-voice.scope"
    stands(ready, 700, "python3", TAKES, group)
    assert f"still writing on /data/work, or standing in it: python3 (700): {TAKES}" in opened(capfd, left=3)[1]


# A service that card starts between the look at the work disk and the moment when it can be written no more (model-manager-tools, 27 December 2026, 09:50Z)

@pytest.mark.parametrize("verb", ["open", "backup"])
def test_who_comes_just_before_the_work_disk_is_read_only_is_found_after_it(request, capfd, monkeypatch, verb):
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    begins(monkeypatch, cleanroomsteps, "make_work", machine)
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 3
    assert f"standing in it: sh (700): {TAKES}" in capfd.readouterr().err
    assert not any("overlay" in call or "rsync -aHAXc " in call for call in calls(machine)) and not list(machine.root.glob("dev/mapper/*"))


# Point 2: a way back that fails leaves the marks, and starts nothing

BACK_ON_THE_DISK = ["mount -o remount,rw /data/work", "systemctl restart systemd-journald", "systemctl restart auditd"]

def cannot(machine, *lines):
    (machine.folder / "fails").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def marks(machine):
    return {path.name for path in (machine.root / "run/miao").glob("*")} & {"open", "client", "opened", "backup"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_drive_that_cannot_be_locked_keeps_its_marks_and_nothing_starts_over_it(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomopen._Opening, "_no_page", lambda _opening: (_ for _ in ()).throw(cleanroomchecks.Failed("a page runs")))
    cannot(ready, "umount /data/work", f"umount {PLACE}")
    _, err = opened(capfd, left=4)
    assert marks(ready) == {"open", "client", "opened"} and PAGE not in active(ready)
    assert err == ("cleanroom: a page runs; c07 is NOT locked, and not all could be put back (umount: for the test; cryptsetup: Device c07 is still in use.): restart the machine before anything else "
                   "(until then the marks of an open drive stay, so that nothing is brought to the Mac beside it, the machine's own disk under /data/work stays read-only, and what was stopped for it stays stopped: in-house-tools/page)\n")


def test_and_so_does_one_whose_opening_failed_early(ready, capfd):  # noqa: F811
    cannot(ready, "systemctl restart systemd-journald", f"umount {PLACE}")
    _, err = opened(capfd, left=4)
    assert marks(ready) == {"opened"} and PAGE not in active(ready) and "c07 is NOT locked" in err


def test_once_it_is_locked_the_marks_go_first_and_then_the_programs_start(ready, capfd):  # noqa: F811
    """A page added with --not-if-exists /run/miao/open would be passed over otherwise."""
    (ready.folder / "fails-once").write_text("mount -t overlay", encoding="utf-8")
    opened(capfd, left=3)
    assert calls(ready)[-5:] == ["cryptsetup close c07", *BACK_ON_THE_DISK, f"systemctl start {PAGE}"]
    assert marks(ready) == set() and PAGE in active(ready)


def test_where_something_else_could_not_be_put_back_the_marks_go_all_the_same(ready, capfd):  # noqa: F811
    """The drive is locked: nothing of it can be read. (A control.)"""
    cannot(ready, "systemctl restart auditd")
    _, err = opened(capfd, left=4)
    assert marks(ready) == set() and PAGE in active(ready) and "NOT locked" not in err


@pytest.fixture
def running(pair):  # noqa: F811
    """The machine of a backup, with a program of server-boot that runs."""
    pair.write(f"etc/systemd/system/{PAGE}", "[Service]\n")
    with open(pair.folder / "active", "a", encoding="utf-8") as those:
        those.write(f"{PAGE}\n")
    return pair


def test_a_backup_that_cannot_lock_a_drive_keeps_its_marks_too(running, capfd):
    cannot(running, "systemctl restart systemd-journald", f"umount /{MAIN}")
    assert cleanroom("backup", "c07", "c08") == 4
    err = capfd.readouterr().err
    assert marks(running) == {"backup", "opened"} and PAGE not in active(running)
    assert "c07 is NOT locked" in err and err.endswith("restart the machine before anything else (until then the marks of an open drive stay, so that nothing is brought to the Mac beside it, and what was stopped for it stays stopped: in-house-tools/page)\n")


def test_a_backup_that_locks_both_takes_them_away_and_then_starts_what_ran(running, capfd):
    (running.folder / "fails-once").write_text("systemctl restart systemd-journald", encoding="utf-8")
    assert cleanroom("backup", "c07", "c08") == 3
    assert calls(running)[-5:] == ["cryptsetup close c08", "cryptsetup close c07", *BACK_ON_THE_DISK[1:], f"systemctl start {PAGE}"]
    assert marks(running) == set() and PAGE in active(running) and "all is as it was" in capfd.readouterr().err


# The third round (gardener's reading of 2f12581, 27 December 2026, 10:56Z; PLAN.md, Settled 318)

# Its point 1: who stands there and cannot be told from card's services is refused, at both looks

FREE = typed.card("/data/work/card-queue", "free")
UNTOLD = f"; if it is the card's service talk, which runs in no group of its own and so cannot be told from others: {FREE} stops it, and the line SCOPE=user in /data/work/card-queue/card.conf gives it a group when it is started again"


@pytest.mark.parametrize("verb", ["open", "backup"])
def test_a_copy_begun_during_the_passphrase_is_refused_where_a_service_has_no_group_of_its_own_too(request, capfd, monkeypatch, verb):
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    services(machine, "")
    begins(monkeypatch, *((cleanroomsteps, "unlock", machine) if verb == "open" else (cleanroomchecks, "look_for_backup", machine)), after=verb == "backup")
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 3
    err = capfd.readouterr().err
    assert err.startswith(f"cleanroom: {COPY}") and UNTOLD in err
    assert not any(call.startswith("mount ") for call in calls(machine)) and not list(machine.root.glob("dev/mapper/*"))


def test_and_where_card_gives_no_answer_at_the_second_look(ready, capfd, monkeypatch):  # noqa: F811
    real = cardapart.without_groups

    def without_groups(card):
        if list(ready.root.glob("dev/mapper/*")):
            raise cardapart.CardUnusable("card cannot be asked: for the test")
        return real(card)
    monkeypatch.setattr(cardapart, "without_groups", without_groups)
    begins(monkeypatch, cleanroomsteps, "unlock", ready)
    _, err = opened(capfd, left=3)
    assert err.startswith(f"cleanroom: {COPY}") and "; whether it is a service of card's cannot be told: card cannot be asked: for the test" in err
    assert calls(ready) == ["cryptsetup open /dev/sda c07", "cryptsetup close c07"]


def test_but_where_nobody_stands_there_a_service_with_no_group_keeps_nothing_shut(ready, capfd):  # noqa: F811
    """A control."""
    services(ready, "")
    opened(capfd)


# Its point 2: a way back that cannot lock leaves the work disk read-only, and the logs in memory

IN_MEMORY = "log_file = /run/miao/audit/audit.log"
STAYS_SHUT = "the machine's own disk under /data/work stays read-only"


def fails_late(monkeypatch):
    """A page is found once the work disk is read-only."""
    real = cleanroomchecks.running_pages
    monkeypatch.setattr(cleanroomchecks, "running_pages", lambda pages, when: "a page of the test" if when == cleanroomchecks.LAST else real(pages, when))


@pytest.mark.parametrize("verb, place", [("open", PLACE), ("backup", f"/{MAIN}")])
def test_a_drive_that_cannot_be_locked_leaves_the_work_disk_read_only_and_the_logs_in_memory(request, capfd, monkeypatch, verb, place):
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    fails_late(monkeypatch)
    cannot(machine, f"umount {place}")
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 4
    assert "mount -o remount,ro /data/work" in calls(machine) and "mount -o remount,rw /data/work" not in calls(machine)
    assert IN_MEMORY in machine.read("etc/audit/auditd.conf") and "Storage=volatile" in machine.read(JOURNAL)
    err = capfd.readouterr().err
    assert "c07 is NOT locked" in err and STAYS_SHUT in err


def test_one_that_was_not_read_only_yet_is_not_said_to_be(ready, capfd):  # noqa: F811
    """A control."""
    cannot(ready, "systemctl restart systemd-journald", f"umount {PLACE}")
    assert STAYS_SHUT not in opened(capfd, left=4)[1]


@pytest.mark.parametrize("verb", ["open", "backup"])
def test_once_all_is_locked_the_marks_go_then_the_disk_the_logs_on_it_and_the_programs(request, capfd, monkeypatch, verb):
    machine = request.getfixturevalue("ready" if verb == "open" else "running")
    before = machine.read("etc/audit/auditd.conf")
    fails_late(monkeypatch)
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 3
    after = calls(machine)[calls(machine).index("cryptsetup close c07") + 1:]
    assert after == [*BACK_ON_THE_DISK, f"systemctl start {PAGE}"]
    assert machine.read("etc/audit/auditd.conf") == before and not (machine.root / JOURNAL).exists() and marks(machine) == set()


# The mark of `open` is there before the passphrase, as a backup's is

def test_the_mark_is_there_while_the_passphrase_is_asked_for(ready, capfd, monkeypatch):  # noqa: F811
    real, seen = cleanroomsteps.unlock, []
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *args: (seen.append(marks(ready)), real(*args))[1])
    opened(capfd)
    assert seen == [{"opened"}]


def test_and_is_gone_after_a_wrong_one(ready, capfd):  # noqa: F811
    """A control."""
    cannot(ready, "cryptsetup open")
    _, err = opened(capfd, left=3)
    assert marks(ready) == set() and err.endswith("cleanroom: c07 was not unlocked; nothing was changed\n")


def test_a_drive_that_is_unlocked_by_a_passphrase_cut_off_and_cannot_be_locked_keeps_the_mark(ready, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.unlock
    monkeypatch.setattr(cleanroomsteps, "unlock", lambda *args: (real(*args), (_ for _ in ()).throw(KeyboardInterrupt)))
    cannot(ready, "cryptsetup close")
    _, err = opened(capfd, left=4)
    assert marks(ready) == {"opened"} and "c07 is NOT locked" in err and "the marks of an open drive stay" in err


def test_where_the_mark_cannot_be_written_no_passphrase_is_asked_for_and_it_says_why(ready, capfd, monkeypatch):  # noqa: F811
    real = cleanroomsteps.write

    def write(path, text):
        if path == cleanroomchecks.OPENED:
            raise cleanroomchecks.Failed(f"{path} cannot be written: for the test")
        real(path, text)
    monkeypatch.setattr(cleanroomsteps, "write", write)
    _, err = opened(capfd, left=3)
    assert calls(ready) == [] and err == "cleanroom: /run/miao/opened cannot be written: for the test; c07 was not unlocked; nothing was changed\n"


# A second opening of the same drive since the start: the work disk and the logs are shut from the first one's close until the restart, and one that fails leaves them so

@pytest.mark.parametrize("verb", ["open", "backup"])
def test_what_an_earlier_session_left_shut_until_the_restart_stays_shut_after_an_opening_that_fails(request, capfd, monkeypatch, verb):
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    machine.write(JOURNAL, cleanroomsteps.JOURNAL_TEXT)
    machine.write("proc/mounts", machine.read("proc/mounts").replace("/data/work ext4 rw", "/data/work ext4 ro"))
    cleanroomsteps.log_to("/run/miao/audit")
    fails_late(monkeypatch)
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 3
    assert "mount -o remount,ro /data/work" in calls(machine) and "mount -o remount,rw /data/work" not in calls(machine)
    assert (machine.root / JOURNAL).exists() and IN_MEMORY in machine.read("etc/audit/auditd.conf")
    assert "locked, and all is as it was" in capfd.readouterr().err


# Seen on a real machine on 27 December 2026: the kernel lets the drive and the lower mount be unmounted from beneath the layer. `close` then found nothing to unmount, and in the mount namespaces of other programs the layer stayed, so that the drive was in use until the restart, though whoever stood in the layer had ended

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_layer_that_cannot_be_unmounted_keeps_the_drive_mounted_so_that_close_can_end_it(ready, capfd, monkeypatch):  # noqa: F811
    with monkeypatch.context() as late:
        fails_late(late)
        cannot(ready, "umount /data/work")
        _, err = opened(capfd, left=4)
    assert not {f"umount {PLACE}", f"umount {cleanroomchecks.LOWER}"} & set(calls(ready)) and "c07 is NOT locked" in err
    (ready.folder / "fails").unlink()
    assert cleanroom("close") in (0, 1) and calls(ready)[-4:] == ["umount /data/work", f"umount {cleanroomchecks.LOWER}", f"umount {PLACE}", "cryptsetup close c07"]
