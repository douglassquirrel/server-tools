"""Tier 2: what cleanroom does before it mounts a drive, and on a way back that fails (gardener's reading of c8c3c79, 27 December 2026, 09:39Z, points 1 and 2; PLAN.md, Settled 316). The marks in /run/miao are what every copy to the Mac and every everyday page looks at: whoever stood in the work disk
before them is looked for before the drive can be read, and they go only once the drive is locked; the programs that were stopped start again only then. The machines are those of test_cleanroom_open.py and test_cleanroom_backup.py."""
import pytest
from test_cleanroom_backup import MAIN, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom  # noqa: F401
from test_cleanroom_open import PAGE, PLACE, active, calls, opened, ready  # noqa: F401
from test_cleanroom_standing import TAKES, stands

from servertools import cleanroomchecks, cleanroomopen, cleanroomsteps

COPY = f"programs standing in /data/work: sh (700): {TAKES}: "
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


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

@WAITING
def test_a_copy_begun_during_the_passphrase_is_found_before_the_drive_is_mounted(ready, capfd, monkeypatch):  # noqa: F811
    begins(monkeypatch, cleanroomsteps, "unlock", ready)
    _, err = opened(capfd, left=3)
    assert err.startswith(f"cleanroom: {COPY}") and err.endswith("; c07 is locked, and all is as it was\n")
    assert calls(ready) == ["cryptsetup open /dev/sda c07", "cryptsetup close c07"]


@WAITING
def test_and_before_either_drive_of_a_backup_is_unlocked(pair, capfd, monkeypatch):  # noqa: F811
    begins(monkeypatch, cleanroomchecks, "look_for_backup", pair, after=True)
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err.startswith(f"cleanroom: {COPY}") and calls(pair) == []


@WAITING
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

@WAITING
@pytest.mark.parametrize("verb", ["open", "backup"])
def test_who_comes_just_before_the_work_disk_is_read_only_is_found_after_it(request, capfd, monkeypatch, verb):
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    begins(monkeypatch, cleanroomsteps, "make_work", machine)
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 3
    assert f"standing in it: sh (700): {TAKES}" in capfd.readouterr().err
    assert not any("overlay" in call or "rsync -aHAXc " in call for call in calls(machine)) and not list(machine.root.glob("dev/mapper/*"))


# Point 2: a way back that fails leaves the marks, and starts nothing

def cannot(machine, *lines):
    (machine.folder / "fails").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def marks(machine):
    return {path.name for path in (machine.root / "run/miao").glob("*")} & {"open", "client", "opened", "backup"}


@WAITING
def test_a_drive_that_cannot_be_locked_keeps_its_marks_and_nothing_starts_over_it(ready, capfd, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cleanroomopen._Opening, "_no_page", lambda _opening: (_ for _ in ()).throw(cleanroomchecks.Failed("a page runs")))
    cannot(ready, "umount /data/work", f"umount {PLACE}")
    _, err = opened(capfd, left=4)
    assert marks(ready) == {"open", "client", "opened"} and PAGE not in active(ready)
    assert err == ("cleanroom: a page runs; c07 is NOT locked, and not all could be put back (umount: for the test; umount: for the test; cryptsetup: Device c07 is still in use.): restart the machine before anything else "
                   "(until then the marks of an open drive stay, so that nothing is brought to the Mac beside it, and what was stopped for it stays stopped: in-house-tools/page)\n")


@WAITING
def test_and_so_does_one_whose_opening_failed_early(ready, capfd):  # noqa: F811
    cannot(ready, "systemctl restart systemd-journald", f"umount {PLACE}")
    _, err = opened(capfd, left=4)
    assert marks(ready) == {"opened"} and PAGE not in active(ready) and "c07 is NOT locked" in err


@WAITING
def test_once_it_is_locked_the_marks_go_first_and_then_the_programs_start(ready, capfd):  # noqa: F811
    """A page added with --not-if-exists /run/miao/open would be passed over otherwise."""
    (ready.folder / "fails-once").write_text("mount -t overlay", encoding="utf-8")
    opened(capfd, left=3)
    assert calls(ready)[-2:] == ["cryptsetup close c07", f"systemctl start {PAGE}"]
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


@WAITING
def test_a_backup_that_cannot_lock_a_drive_keeps_its_marks_too(running, capfd):
    cannot(running, "systemctl restart systemd-journald", f"umount /{MAIN}")
    assert cleanroom("backup", "c07", "c08") == 4
    err = capfd.readouterr().err
    assert marks(running) == {"backup", "opened"} and PAGE not in active(running)
    assert "c07 is NOT locked" in err and err.endswith("restart the machine before anything else (until then the marks of an open drive stay, so that nothing is brought to the Mac beside it, and what was stopped for it stays stopped: in-house-tools/page)\n")


@WAITING
def test_a_backup_that_locks_both_takes_them_away_and_then_starts_what_ran(running, capfd):
    (running.folder / "fails-once").write_text("systemctl restart systemd-journald", encoding="utf-8")
    assert cleanroom("backup", "c07", "c08") == 3
    assert calls(running)[-3:] == ["cryptsetup close c08", "cryptsetup close c07", f"systemctl start {PAGE}"]
    assert marks(running) == set() and PAGE in active(running) and "all is as it was" in capfd.readouterr().err
