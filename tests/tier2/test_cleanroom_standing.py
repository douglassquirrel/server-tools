"""Tier 2: `cleanroom open` and `backup` stop at a program that stands in the work disk (gardener, 26 December 2026, 22:20Z, and 27 December, 08:12Z; PLAN.md, Settled 312 and 314): a copy to the Mac only reads, so it was not among the programs that may write, and went on beside the session.
Before the passphrase wherever it can be told, but never for cleanroom's own line: the shell that it was typed in stands there where somebody types ./cleanroom in the release's folder. The machine is that of test_cleanroom_open.py and test_cleanroom_backup.py."""
import os

import pytest
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom, everything, look, refused_for  # noqa: F401
from test_cleanroom_close import close, private  # noqa: F401
from test_cleanroom_every_ending import services
from test_cleanroom_open import PLACE, active, calls, not_opened, opened, ready  # noqa: F401

from servertools import cleanroomchecks

TAKES = "/data/work/film-director-tools/takes"
COPY = f"sh (700): {TAKES}"
STANDS = f"still writing on /data/work, or standing in it: {COPY}"
REFUSED = f"programs standing in /data/work: {COPY}: somebody's shell leaves it with cd /, and a copy to the Mac ends by itself (expected none but those that are stopped for the drive)"
RELEASE = "/data/work/server-tools/releases/abc"


def stands(box, number, name, path, group="user.slice/session-4.scope", parent=1):  # noqa: F811
    """A program whose folder is this one, with nothing open there."""
    box.write(f"proc/{number}/comm", f"{name}\n")
    box.write(f"proc/{number}/cgroup", f"0::/{group}\n")
    box.write(f"proc/{number}/status", f"Name:\t{name}\nPPid:\t{parent}\n")
    (box.root / f"proc/{number}/fd").mkdir()
    os.symlink(path, box.root / f"proc/{number}/cwd")


@pytest.fixture
def comes_later(monkeypatch):
    """Has a copy begin once the first look and the one after the passphrase are over, for the look that counts."""
    def arm(box):  # noqa: F811
        real, looks = cleanroomchecks._writers, []

        def writers(*args):
            found = real(*args)
            looks.append(1)
            if len(looks) == 2:
                stands(box, 700, "sh", TAKES)
            return found
        monkeypatch.setattr(cleanroomchecks, "_writers", writers)
    return arm


def test_a_copy_that_begins_after_the_first_two_looks_stops_the_opening(ready, comes_later, capfd):  # noqa: F811
    comes_later(ready)
    assert cleanroom("open", "c07") == 3
    assert capfd.readouterr().err == f"cleanroom: {STANDS}; c07 is locked, and all is as it was\n"
    assert not list(ready.root.glob("dev/mapper/*"))


def test_and_the_backup_and_all_is_put_back(pair, comes_later, capfd):  # noqa: F811
    comes_later(pair)
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == f"cleanroom: {STANDS}; c08 and c07 are locked, and all is as it was\n"


@pytest.mark.parametrize("path", ["/", "/data", "/data/workshop", "/home/miao"])
def test_who_stands_elsewhere_stops_nothing(ready, path):  # noqa: F811
    stands(ready, 700, "sh", path)
    assert cleanroom("open", "c07") == 0


@pytest.mark.parametrize("verb, marks", [("open", {"opened"}), ("backup", {"backup", "opened"})])
def test_the_mark_is_there_before_it_is_looked_who_stands_there(request, monkeypatch, verb, marks):
    """Else a copy could ask for the marks before the mark, and stand there after the look."""
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    seen = []
    real = cleanroomchecks.holders

    def holders(top, *args, **more):
        if more.get("standing"):
            seen.append({name for name in ("opened", "backup") if (machine.root / "run/miao" / name).exists()})
        return real(top, *args, **more)
    monkeypatch.setattr(cleanroomchecks, "holders", holders)
    cleanroom(verb, "c07", *(["c08"] if verb == "backup" else []))
    assert seen == [set(), marks, marks, marks]          # the first look, the one before the mount, and the two that count: before the work disk is read-only, and after it


# The first look

def test_somebody_who_stands_there_is_refused_before_the_passphrase(box, capfd):  # noqa: F811
    stands(box, 700, "sh", TAKES)
    refused_for(capfd, REFUSED)


def test_and_by_a_backup_before_both_drives_are_read_whole(pair, capfd):  # noqa: F811
    stands(pair, 700, "sh", TAKES)
    assert cleanroom("backup", "c07", "c08") == 3
    assert f"cleanroom: NOT OK: {REFUSED}\n" in capfd.readouterr().out and calls(pair) == []


@pytest.mark.parametrize("group", ["user.slice/user-1000.slice/user@1000.service/card-service-voice.scope", "system.slice/card-svc-voice.service"])
def test_a_service_of_cards_is_stopped_later_and_only_noted(box, capfd, group):  # noqa: F811
    stands(box, 700, "python3", TAKES, group)
    code, lines = look(capfd)
    assert code == 0 and f"to note: programs standing in /data/work: python3 (700): {TAKES}: nothing is opened while one stands there once the machine's own programs are stopped" in lines


def test_where_a_service_runs_in_no_group_of_its_own_nobody_is_refused_yet(ready, capfd):  # noqa: F811
    """It cannot be told from others then, and may be the one that stands there: it is stopped later."""
    services(ready, "")
    stands(ready, 700, "python3", TAKES)
    code, lines = look(capfd)
    assert code == 0 and any(line.startswith(f"to note: programs standing in /data/work: python3 (700): {TAKES}: ") for line in lines)


# Our own line

def typed_in_the_release(box):  # noqa: F811
    """`sudo ./cleanroom` typed in the folder of the release: the shell, its sudo and we ourselves stand there."""
    stands(box, 501, "bash", RELEASE, parent=400)
    stands(box, 502, "sudo", RELEASE, parent=501)
    stands(box, os.getpid(), "python3", RELEASE, parent=502)
    stands(box, 400, "sshd", "/", parent=1)


def test_cleanroom_typed_in_the_releases_folder_opens(ready, capfd):  # noqa: F811
    typed_in_the_release(ready)
    assert cleanroom("open", "c07") == 0
    assert "standing in" not in capfd.readouterr().out


def test_and_backs_up(pair):  # noqa: F811
    typed_in_the_release(pair)
    assert cleanroom("backup", "c07", "c08") == 0


def test_another_shell_of_the_same_login_is_not_in_our_line(ready, capfd):  # noqa: F811
    typed_in_the_release(ready)
    stands(ready, 700, "sh", TAKES, parent=400)
    refused_for(capfd, REFUSED)


def test_who_began_us_and_writes_there_is_named_all_the_same(ready, capfd):  # noqa: F811
    """`script`, say, that keeps a log there of what we say: it goes on writing."""
    typed_in_the_release(ready)
    os.symlink("/data/work/said.log", ready.root / "proc/501/fd/5")
    ready.write("proc/501/fdinfo/5", "pos:\t0\nflags:\t0100001\n")
    code, lines = look(capfd)
    assert code == 3 and "NOT OK: programs writing on /data/work: bash (501): /data/work/said.log (expected none)" in lines


def test_a_program_whose_open_files_cannot_be_listed_is_still_looked_at(ready, capfd):  # noqa: F811
    stands(ready, 700, "sh", TAKES)
    shut = ready.root / "proc/700/fd"
    shut.chmod(0)
    try:
        refused_for(capfd, REFUSED)
    finally:
        shut.chmod(0o755)


# What stands there at rest, seen on a real server on 27 December 2026: the home of the account that card runs as lies in the work disk

BUS = "user.slice/user-999.slice/user@999.service/session.slice/dbus.service"


@pytest.mark.parametrize("verb", ["open", "backup"])
def test_the_message_bus_of_an_account_whose_home_is_there_stops_nothing(request, capfd, verb):
    """systemd starts it in the account's home and it stays for as long as the account lingers; it copies nothing."""
    machine = request.getfixturevalue("ready" if verb == "open" else "pair")
    stands(machine, 700, "dbus-daemon", "/data/work/miao-home", BUS)
    capfd.readouterr()
    assert cleanroom(verb, "c07", *(["c08"] if verb == "backup" else [])) == 0
    assert "standing in" not in capfd.readouterr().out


@pytest.mark.parametrize("group", [f"{BUS}/more", "user.slice/user-999.slice/user@999.service/app.slice/dbus.service", "user.slice/user-999.slice/user@999.service/app.slice/server-job-film-light.service"])
def test_but_no_other_program_of_that_account(box, capfd, group):  # noqa: F811
    stands(box, 700, "sh", TAKES, group)
    refused_for(capfd, REFUSED)


# The closing: who stood in the work disk from before the opening stands in the machine's own disk below the drive's layer, under the same path

@pytest.fixture
def devices(monkeypatch):
    """The filesystem that a folder is on: this one for where a program stands, and another for the drive's layer."""
    def are(stands_on, layer=52):
        monkeypatch.setattr(cleanroomchecks, "_device", lambda path: stands_on if "/proc/" in str(path) else layer, raising=False)
    return are


@pytest.mark.parametrize("name, group", [("dbus-daemon", BUS), ("bash", "user.slice/session-4.scope")])
def test_who_stands_below_the_layer_keeps_no_drive_open(private, devices, capfd, name, group):  # noqa: F811
    """The shell that ./cleanroom open was typed in, and the message bus: seen on a real machine."""
    devices(66305)
    stands(private, 700, name, RELEASE, group)
    assert close(capfd)[1] == "" and not list(private.root.glob("dev/mapper/*"))


@pytest.mark.parametrize("stands_on", [52, None])
def test_who_stands_in_the_layer_or_cannot_be_told_still_does(private, devices, capfd, stands_on):  # noqa: F811
    devices(stands_on)
    stands(private, 700, "bash", TAKES)
    assert close(capfd, left=3)[1].startswith(f"cleanroom: c07 stays open: in use by bash (700): {TAKES}: ")


def test_and_who_has_a_file_open_there_wherever_he_stands(private, devices, capfd):  # noqa: F811
    devices(66305)
    stands(private, 700, "less", RELEASE)
    os.symlink(f"{TAKES}/letter.txt", private.root / "proc/700/fd/3")
    assert close(capfd, left=3)[1].startswith(f"cleanroom: c07 stays open: in use by less (700): {TAKES}/letter.txt: ")
