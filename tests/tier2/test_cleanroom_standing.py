"""Tier 2: `cleanroom open` and `backup` stop at a program that stands in the work disk (gardener, 26 December 2026, 22:20Z, and 27 December, 08:12Z; PLAN.md, Settled 312 and 314): a copy to the Mac only reads, so it was not among the programs that may write, and went on beside the session.
Before the passphrase wherever it can be told, but never for cleanroom's own line: the shell that it was typed in stands there where somebody types ./cleanroom in the release's folder. The machine is that of test_cleanroom_open.py and test_cleanroom_backup.py."""
import os
import pwd

import pytest
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom, everything, look, refused_for  # noqa: F401
from test_cleanroom_close import close, private  # noqa: F401
from test_cleanroom_every_ending import services
from test_cleanroom_open import PLACE, active, calls, not_opened, opened, ready  # noqa: F401

from servertools import cleanroomchecks, typed

TAKES = "/data/work/film-director-tools/takes"
COPY = f"sh (700): {TAKES}"
STANDS = f"still writing on /data/work, or standing in it: {COPY} (cd / leaves it)"
REFUSED = f"programs standing in /data/work: {COPY}: somebody's shell leaves it with cd /, a copy to the Mac ends by itself, and anything else has to be ended (expected none but those that are stopped for the drive)"
RELEASE = "/data/work/server-tools/releases/abc"
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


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
    real = cleanroomchecks.standing

    def standing(top):
        seen.append({name for name in ("opened", "backup") if (machine.root / "run/miao" / name).exists()})
        return real(top)
    monkeypatch.setattr(cleanroomchecks, "standing", standing)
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
    assert code == 0 and f"to note: programs standing in /data/work: python3 (700): {TAKES}: nothing is opened while one stands there once the machine's own programs are stopped (somebody's shell leaves it with cd /)" in lines


@WAITING
def test_where_a_service_runs_in_no_group_of_its_own_who_stands_there_is_refused_with_the_way_on(ready, capfd):  # noqa: F811
    """It cannot be told from others then: a copy to the Mac may be the one that stands there (gardener, 27 December 2026, 10:56Z, point 1; until then it was only noted)."""
    services(ready, "")
    stands(ready, 700, "python3", TAKES)
    code, lines = look(capfd)
    found = [line for line in lines if line.startswith("NOT OK: ")]
    assert code == 3 and len(found) == 1 and found[0].startswith(f"NOT OK: programs standing in /data/work: python3 (700): {TAKES}: somebody's shell leaves it with cd /, ")
    assert f"; if it is the card's service talk, which runs in no group of its own and so cannot be told from others: {typed.card('/data/work/card-queue', 'free')} stops it, and the line SCOPE=user in " in found[0]


def test_but_one_that_is_in_a_group_of_a_services_is_still_only_noted_there(ready, capfd):  # noqa: F811
    services(ready, "")
    stands(ready, 700, "python3", TAKES, "system.slice/card-svc-voice.service")
    code, lines = look(capfd)
    assert code == 0 and any(line.startswith(f"to note: programs standing in /data/work: python3 (700): {TAKES}: ") for line in lines)


@WAITING
def test_at_the_look_that_counts_cd_is_said_to_a_shell_alone(ready, capfd):  # noqa: F811
    group = "user.slice/user-1000.slice/user@1000.service/card-service-voice.scope"
    stands(ready, 700, "python3", TAKES, group)
    stands(ready, 701, "bash", TAKES, group)
    assert f"standing in it: python3 (700): {TAKES} (end it); bash (701): {TAKES} (cd / leaves it); c07 is locked" in opened(capfd, left=3)[1]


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


# The closing: who stood in the work disk from before the opening stands in the machine's own disk below the drive's layer, under the same path. The kernel's numbers of the filesystems as seen on a real overlay (26.04, kernel 7.0): the layer has its own,
# and the lower disk, bound elsewhere, keeps the disk's; a program's own file and what it has mapped have the number of where they were opened

LAYER, DISK = 62, 64769
USES = "cleanroom: c07 stays open: in use by"
SHELLS = "(cd / leaves it)"


@pytest.fixture
def devices(monkeypatch):
    """The filesystem that each thing is on: the layer for the work disk, the disk for what is below it, and for a program's links what is said here (the disk, if nothing is)."""
    said = {}

    def device(path):
        path = str(path)
        if "/proc/" in path:
            return said.get(path.partition("/proc/")[2], DISK)
        return {"cleanroom-lower": DISK, "work": LAYER}.get(os.path.basename(path), 7)
    monkeypatch.setattr(cleanroomchecks, "_device", device, raising=False)
    return said


@pytest.mark.parametrize("name, group", [("dbus-daemon", BUS), ("bash", "user.slice/session-4.scope")])
def test_who_stands_below_the_layer_keeps_no_drive_open(private, devices, capfd, name, group):  # noqa: F811
    """The shell that ./cleanroom open was typed in, and the message bus: seen on a real machine."""
    stands(private, 700, name, RELEASE, group)
    assert close(capfd)[1] == "" and not list(private.root.glob("dev/mapper/*"))


@pytest.mark.parametrize("stands_on", [LAYER, None, 66])
def test_who_stands_in_the_layer_or_in_a_mount_within_it_or_cannot_be_told_still_does(private, devices, capfd, stands_on):  # noqa: F811
    """66: a memory disk mounted in the layer. Only who stands on the machine's own disk is passed over."""
    devices["700/cwd"] = stands_on
    stands(private, 700, "bash", TAKES)
    assert close(capfd, left=3)[1].startswith(f"{USES} bash (700): {TAKES} {SHELLS}: ")


def test_and_who_has_a_file_open_there_wherever_he_stands(private, devices, capfd):  # noqa: F811
    stands(private, 700, "less", RELEASE)
    os.symlink(f"{TAKES}/letter.txt", private.root / "proc/700/fd/3")
    assert close(capfd, left=3)[1].startswith(f"{USES} less (700): {TAKES}/letter.txt: ")


VENV = "/data/work/model-manager-tools/envs/voice"


def maps(box, number, path, area="7f0000000000-7f0000001000"):  # noqa: F811
    """A library that a program has mapped, with no file open: in the kernel's list, and as the link that leads to it."""
    box.write(f"proc/{number}/maps", f"560000000000-560000001000 r-xp 00000000 fd:01 12 /usr/bin/python3.14\n{area} r--p 00000000 00:3e 13 {path}\n7ffc00000000-7ffc00001000 rw-p 00000000 00:00 0 [stack]\n")
    (box.root / f"proc/{number}/map_files").mkdir(exist_ok=True)
    os.symlink(path, box.root / f"proc/{number}/map_files/{area}")
    return f"{number}/map_files/{area}"


@pytest.mark.parametrize("folder", [RELEASE, "/"])
def test_a_program_that_was_started_from_the_layer_is_named_wherever_it_stands(private, devices, capfd, folder):  # noqa: F811
    """By its whole path, from the shell that the drive was opened in: unmounting would fail, and nobody would be named."""
    stands(private, 700, "python3", folder)
    os.symlink(f"{VENV}/bin/python3", private.root / "proc/700/exe")
    devices["700/exe"] = LAYER
    assert close(capfd, left=3)[1].startswith(f"{USES} python3 (700): {VENV}/bin/python3: end it, and close again")


@pytest.mark.parametrize("folder", [RELEASE, "/"])
def test_and_so_is_one_that_has_a_library_of_the_layer_mapped(private, devices, capfd, folder):  # noqa: F811
    stands(private, 700, "python3", folder)
    devices[maps(private, 700, f"{VENV}/lib/numpy.so")] = LAYER
    assert close(capfd, left=3)[1].startswith(f"{USES} python3 (700): {VENV}/lib/numpy.so: end it, and close again")


def test_but_not_one_that_was_started_and_mapped_before_the_drive_was_opened(private, devices, capfd):  # noqa: F811
    stands(private, 700, "python3", RELEASE)
    os.symlink(f"{VENV}/bin/python3", private.root / "proc/700/exe")
    maps(private, 700, f"{VENV}/lib/numpy.so")
    assert close(capfd)[1] == ""


def test_where_the_drive_cannot_be_unmounted_who_was_passed_over_is_named(private, devices, capfd):  # noqa: F811
    stands(private, 700, "bash", RELEASE)
    (private.folder / "fails").write_text("umount /data/work\n", encoding="utf-8")
    err = close(capfd, left=4)[1]
    assert err.startswith(f"cleanroom: umount: for the test (passed over, as they stand on the machine's own disk below the drive: bash (700): {RELEASE}); c07 is NOT locked yet, ")


# `close` typed in the layer (gardener, 27 December 2026, 09:39Z, point 5)

HERE = "/data/work/server-tools/releases/abc"


def typed_in(box, *numbers, path=HERE):  # noqa: F811
    """A shell, its sudo and we ourselves; those of these numbers stand in the layer."""
    line = [(501, "bash", 400), (502, "sudo", 501), (os.getpid(), "python3", 502)]
    for number, name, parent in line:
        stands(box, number, name, path if number in numbers else "/", parent=parent)


@pytest.mark.parametrize("words", [(), ("--when-done",), ("--stop-now",)])
def test_a_close_typed_in_the_layer_says_cd_and_the_line_and_waits_for_nothing(private, devices, capfd, monkeypatch, words):  # noqa: F811
    monkeypatch.setattr("servertools.cleanroomclose.sleep", lambda _seconds: pytest.fail("it waits for itself"))
    typed_in(private, 501, 502, os.getpid())
    devices.update({f"{number}/cwd": LAYER for number in (501, 502, os.getpid())})
    assert close(capfd, *words, left=3)[1].startswith(f"cleanroom: c07 stays open: this shell stands on the drive ({HERE}): type cd / first, and then {typed.line('cleanroom', 'close', *words)}")
    assert not (private.root / "run/miao/closing").exists()


def test_and_so_where_only_the_shell_that_we_were_begun_by_stands_there(private, devices, capfd):  # noqa: F811
    typed_in(private, 501)
    devices["501/cwd"] = LAYER
    assert "this shell stands on the drive" in close(capfd, left=3)[1]


def test_but_the_shell_that_the_drive_was_opened_in_closes_it_too(private, devices, capfd):  # noqa: F811
    typed_in(private, 501, 502, os.getpid())
    assert close(capfd)[1] == ""


# A shell within a shell (gardener, 27 December 2026, 10:56Z, point 3): `cd /` moves the innermost alone

def within(box, devices, *line):  # noqa: F811
    """Programs that each began the next, and the last one us: (number, name, whether it stands in the layer)."""
    parent = 1
    for number, name, there in (*line, (os.getpid(), "python3", False)):
        stands(box, number, name, HERE if there else "/", parent=parent)
        devices[f"{number}/cwd"] = LAYER
        parent = number


def leave(named, *words):
    return (f"cleanroom: c07 stays open: what this was typed in stands on the drive, and cd / would move one shell alone: {named}: type exit until only the first of them is left, and cd / there; end it if it is no shell "
            f"(tmux: exit in each of its windows); and then, in a shell outside /data/work, {typed.line('cleanroom', 'close', *words)}, or shut the machine down: once it is off, the drive is locked\n")


@pytest.mark.parametrize("words", [(), ("--when-done",), ("--stop-now",)])
@WAITING
def test_after_sudo_s_in_a_folder_of_the_layer_all_that_stand_there_are_named(private, devices, capfd, words):  # noqa: F811
    within(private, devices, (501, "bash", True), (502, "sudo", True), (503, "bash", True))
    assert close(capfd, *words, left=3)[1] == leave(f"bash (501): {HERE}; sudo (502): {HERE}; bash (503): {HERE}", *words)
    assert not (private.root / "run/miao/closing").exists()


@WAITING
def test_and_those_that_are_left_once_the_inner_one_has_typed_cd(private, devices, capfd):  # noqa: F811
    within(private, devices, (501, "bash", True), (502, "sudo", True), (503, "bash", False))
    assert close(capfd, left=3)[1] == leave(f"bash (501): {HERE}; sudo (502): {HERE}")


@WAITING
def test_and_a_tmux_that_was_begun_there(private, devices, capfd):  # noqa: F811
    within(private, devices, (501, "tmux: server", True), (502, "bash", False), (503, "sudo", False))
    assert close(capfd, left=3)[1] == leave(f"tmux: server (501): {HERE}")


@WAITING
def test_and_a_program_that_is_no_shell_and_began_us(private, devices, capfd):  # noqa: F811
    within(private, devices, (501, "bash", False), (502, "python3", True), (503, "sudo", True))
    assert close(capfd, left=3)[1] == leave(f"python3 (502): {HERE}; sudo (503): {HERE}")


def test_one_shell_and_its_two_sudos_are_told_cd(private, devices, capfd):  # noqa: F811
    """sudo may keep a second process of its own between the shell and us. (A control.)"""
    within(private, devices, (501, "bash", True), (502, "sudo", True), (503, "sudo", True))
    assert f"this shell stands on the drive ({HERE}): type cd / first, and then " in close(capfd, left=3)[1]


@WAITING
def test_somebody_elses_program_that_only_stands_there_is_not_told_cd(private, devices, capfd):  # noqa: F811
    stands(private, 700, "tmux: server", TAKES)
    stands(private, 701, "zsh", TAKES)
    devices.update({"700/cwd": LAYER, "701/cwd": LAYER})
    assert close(capfd, left=3)[1].startswith(f"{USES} tmux: server (700): {TAKES}; zsh (701): {TAKES} {SHELLS}: end it, and close again")


def bus_of(number):
    return BUS.replace("999", str(number))


@pytest.mark.parametrize("number, account", [(4123999, "4123999"), (os.getuid(), pwd.getpwuid(os.getuid()).pw_name)])
@WAITING
def test_a_message_bus_that_began_in_the_session_is_named_with_the_line_that_ends_it(private, devices, capfd, number, account):  # noqa: F811
    """By account and name, never by a number that may be another's by then. Tried on a real machine: it ends alone, and the services of the account run on."""
    stands(private, 700, "dbus-daemon", "/data/work/miao-home", bus_of(number))
    devices["700/cwd"] = LAYER
    assert close(capfd, left=3)[1].startswith(f"{USES} dbus-daemon (700): /data/work/miao-home (an account's message bus: sudo pkill -x -u {account} dbus-daemon ends it alone): end it, and close again")


@WAITING
def test_what_the_bus_itself_started_is_not_called_a_bus(private, devices, capfd):  # noqa: F811
    stands(private, 700, "helper", "/data/work/miao-home", BUS)
    devices["700/cwd"] = LAYER
    assert close(capfd, left=3)[1].startswith(f"{USES} helper (700): /data/work/miao-home: end it, and close again")


@WAITING
def test_and_when_done_says_so_while_it_waits(private, devices, capfd, monkeypatch):  # noqa: F811
    stands(private, 700, "dbus-daemon", "/data/work/miao-home", bus_of(4123999))
    devices["700/cwd"] = LAYER
    monkeypatch.setattr("servertools.cleanroomclose.sleep", lambda _seconds: (_ for _ in ()).throw(KeyboardInterrupt))
    lines, _ = close(capfd, "--when-done", left=3)
    assert "waiting for dbus-daemon (700): /data/work/miao-home (an account's message bus: sudo pkill -x -u 4123999 dbus-daemon ends it alone) to end; Ctrl-C leaves the drive open" in lines


# The words of the opening's refusals

@pytest.mark.parametrize("group", ["user.slice/user-7.slice/app.slice/x", f"evil.slice/{BUS}"])
def test_a_group_that_only_ends_as_a_bus_does_is_no_bus(box, capfd, group):  # noqa: F811
    stands(box, 700, "sh", TAKES, group)
    refused_for(capfd, REFUSED)
