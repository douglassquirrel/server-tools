"""Tier 2: cleanroom, after gardener's first reading for the air-gapped box (25 December 2026, 18:58Z; its A1 to A4, A-I1, A-I3 and A-I4): what a program of an account may do to keep `close` from working, and what the person at the screen is told then; and the lines that bring a
good file back from the backup. At the box there is nobody to ask, and no README. Stand-ins as in test_cleanroom_open.py and test_cleanroom_backup.py."""
import contextlib
import errno
import fcntl
import os
import pathlib
import shlex
import threading

import pytest
from test_cleanroom_backup import MARK, REAL, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_close import CLOSED, STATE, close, private, queue  # noqa: F401
from test_cleanroom_open import PLACE, calls, opened, ready  # noqa: F401
from test_cleanroom_second_reading import EARLIER, NOT_ALL, ODD, fault
from test_cleanroom_stops import stop, unlocked

from servertools import cleanroombackup, cleanroomclose, cleanroomlock

QUEUE = "/data/work/card-queue"
NOT_ASKED = "so card's jobs were not looked at, and none of its services was stopped"
OFF = "shut the machine down: once it is off, the drive is locked"


# A1: the lock

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_program_that_locks_the_folder_of_the_marks_keeps_no_drive_open(private, capfd):  # noqa: F811
    """Any account can open that folder, and so lock it."""
    held = os.open(private.root / "run/miao", os.O_RDONLY)
    fcntl.flock(held, fcntl.LOCK_EX)
    try:
        lines, err = close(capfd)
    finally:
        os.close(held)
    assert err == "" and lines == CLOSED


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lock_is_a_file_that_only_root_can_open(private, capfd):  # noqa: F811
    close(capfd)
    assert (private.root / "run/miao/lock").stat().st_mode & 0o7777 == 0o600


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lock_is_opened_through_no_link(private, capfd):  # noqa: F811
    lock = private.root / "run/miao/lock"
    lock.unlink(missing_ok=True)
    lock.symlink_to(private.root / "etc/cleanroom.conf")
    _, err = close(capfd, left=3)
    assert err.startswith("cleanroom: /run/miao/lock cannot be locked: ") and unlocked(private) == ["c07"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_whoever_finds_no_other_window_is_told_what_locks_the_drives():
    assert cleanroomlock.BUSY.endswith("; if none is found, shut the machine down: once it is off, every drive is locked")


# A2: what lies in card's folder

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", [(), ("--stop-now",), ("--when-done",)])
@pytest.mark.parametrize("text", ["[]", "{}", "7", '{"jobs": 3}', '{"jobs": [1]}', '{"jobs": [{"id": 1}]}'])
def test_a_state_that_is_not_cards_is_told_with_the_way_on(private, capfd, text, way):  # noqa: F811
    private.write(STATE, text)
    _, err = close(capfd, *way, left=3)
    assert err == f"cleanroom: c07 stays open: {QUEUE}/state.json cannot be read: move it aside, and card will start a fresh one (the queue and its record are lost)\n"
    (private.root / STATE).rename(private.root / f"{STATE}.aside")
    assert close(capfd, *way)[0][-1] == CLOSED[-1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("look", ["read_text", "is_file", "is_symlink"])
def test_a_card_conf_that_the_drive_cannot_read_keeps_no_drive_open(private, capfd, monkeypatch, look):  # noqa: F811
    real = getattr(pathlib.Path, look)

    def failing(path, *args, **more):
        if path == private.root / QUEUE.lstrip("/") / "card.conf":
            raise OSError(errno.EIO, "Input/output error")
        return real(path, *args, **more)
    monkeypatch.setattr(pathlib.Path, look, failing)
    lines, err = close(capfd)
    assert err == "" and lines.count(f"{QUEUE}/card.conf cannot be read (Input/output error): {NOT_ASKED}") == 1 and lines[-1] == CLOSED[-1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_that_never_ends_leaves_a_way_on(private, capfd, monkeypatch):  # noqa: F811
    """Its line in card's state may be invented: process 1 is always there."""
    queue(private, {**job(7, "running"), "pid": 1})
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: stop())
    lines, err = close(capfd, "--stop-now", left=3)
    [waits] = [line for line in lines if line.startswith("waiting for job 7")]
    assert waits.endswith(f"to end; Ctrl-C leaves the drive open; if it does not end within some minutes, {OFF}")
    assert err == "cleanroom: c07 stays open: stopped by hand\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", [(), ("--stop-now",)])
def test_a_drive_that_stays_open_by_a_fault_has_a_way_to_be_locked(private, capfd, monkeypatch, way):  # noqa: F811
    monkeypatch.setattr(cleanroomclose._Closing, "others", lambda _self: 1 / 0)
    _, err = close(capfd, *way, left=3)
    assert err == f"cleanroom: c07 stays open: a fault in cleanroom itself (ZeroDivisionError: division by zero); if it says the same again, {OFF}\n"


# A3: after "NOT all"

NOT_WELL = "c07 is closed and locked, but NOT all that was written reached it: restart the machine before any other work (sudo reboot), then look at its files again, before any backup"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_last_word_after_not_all_is_not_that_all_is_well(private, capfd):  # noqa: F811
    fault(private, PLACE)
    lines, _ = close(capfd, left=1)
    assert NOT_ALL in lines and lines[-1] == NOT_WELL and not any("you can unplug" in line for line in lines)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_of_two_drives_of_which_one_lacks_something(pair, capfd):  # noqa: F811
    (pair.folder / "fails").write_text("syncfs\ncryptsetup close c08\n", encoding="utf-8")
    backed_up(capfd, left=4)
    (pair.folder / "fails").unlink()
    pair.write("dev/mapper/c07", "/dev/sda\n")
    lines, _ = close(capfd, left=1)
    assert EARLIER.replace("c07", "c08") in lines
    assert lines[-1] == ("c07 and c08 are closed and locked, but NOT all that was written reached c08: restart the machine before any other work (sudo reboot), then look at its files again, before any backup")


# A3, A-I3 and A-I4: the lines that bring a good file back

def back(*names):
    """The lines, for these files of c07."""
    files = [f"  sudo cp -p {one} {other}; sudo cmp {one} {other}" for one, other in names]
    return ["if c07's are the damaged ones, make no backup; bring the good ones back from c08, by hand, and then run this again:",
            "  sudo ./cleanroom open c07",
            "  sudo cryptsetup open --readonly /dev/disk/by-label/c08 c08; sudo install -d -m 700 /run/cleanroom-back; sudo mkdir -p /run/cleanroom-back/c08; sudo mount -o ro,nosuid,nodev /dev/mapper/c08 /run/cleanroom-back/c08",
            "  then of the next lines those whose file is damaged on c07; cmp says nothing where the two are the same:",
            *files,
            "  sudo umount /run/cleanroom-back/c08; sudo cryptsetup close c08; sudo ./cleanroom close",
            "  sudo reboot          (once it said that c07 is closed and locked)",
            "  if it said NOT all as well: after the restart begin these lines again from the first, before any backup: a file on c07 may be half a one, and the backup would copy it over the good one"]


def pairs(*typed):
    return [(f"/run/cleanroom-back/c08/{name}", f"/mnt/client/c07/{name}") for name in typed]


def the_lines(lines):
    first = next(number for number, line in enumerate(lines) if line.startswith("if c07's are the damaged ones"))
    return lines[first:first + 7 + len([line for line in lines if line.startswith("  sudo cp -p ")])]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_file_has_a_whole_line_of_its_own(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-dry-1").write_text(ODD, encoding="utf-8")
    lines, _ = backed_up(capfd, left=3)
    assert the_lines(lines) == back(*pairs("voice.wav", "notes.txt"))


@pytest.mark.parametrize(("said", "name"), [
    ("Squirrel's notes.txt", "Squirrel's notes.txt"), ("a b $HOME `x`.txt", "a b $HOME `x`.txt"),
    (r"caf\#303\#251.txt", "café.txt"), ("café.txt", "café.txt"), (r"a\#134#101.txt", r"a\#101.txt")])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_line_can_be_typed_as_it_stands_whatever_the_name(said, name):
    [line] = [line for line in cleanroombackup.lines_to_bring_back("c07", "c08", [said]) if line.startswith("  sudo cp -p ")]
    one, other = f"/run/cleanroom-back/c08/{name}", f"/mnt/client/c07/{name}"
    assert shlex.split(line) == ["sudo", "cp", "-p", one, f"{other};", "sudo", "cmp", one, other]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_with_a_line_break_is_written_so_that_the_shell_reads_it():
    [line] = [line for line in cleanroombackup.lines_to_bring_back("c07", "c08", [r"a\#012b's \#377.txt"]) if line.startswith("  sudo cp -p ")]
    assert line.startswith(r"  sudo cp -p $'/run/cleanroom-back/c08/a\012b\047s \377.txt' $'/mnt/client/c07/a\012b\047s \377.txt'; ")


# A-I1: a file that cannot be read

UNREAD = ('rsync: [sender] read errors mapping "/mnt/cleanroom-backup/main/a film/voice.wav": Input/output error (5)', 'rsync: [sender] send_files failed to open "/mnt/cleanroom-backup/main/notes.txt": Input/output error (5)')
CODE_23 = "rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(1338) [sender=3.4.1]"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("when", "left"), [("rsync-err-1", 3), ("rsync-err-copy", 4)])
def test_a_file_that_the_main_drive_cannot_read_is_named_with_the_lines_that_bring_it_back(pair, capfd, when, left):  # noqa: F811
    (pair.folder / when).write_text("\n".join(line.replace("/mnt/", f"{pair.root}/mnt/") for line in (*UNREAD, CODE_23)) + "\n", encoding="utf-8")
    lines, err = backed_up(capfd, left=left)
    assert [line for line in lines if line in UNREAD] == list(UNREAD)
    assert the_lines(lines) == back(("'/run/cleanroom-back/c08/a film/voice.wav'", "'/mnt/client/c07/a film/voice.wav'"), *pairs("notes.txt"))
    assert CODE_23 in err and (when == "rsync-err-copy") == (REAL in calls(pair)) and (pair.root / MARK).exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_fault_of_rsyncs_that_names_no_file_of_the_main_drive_gives_no_lines(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-err-1").write_text(f'rsync: [generator] opendir "{pair.root}/mnt/cleanroom-backup/copy/x" failed: Input/output error (5)\n{CODE_23}\n', encoding="utf-8")
    lines, _ = backed_up(capfd, left=3)
    assert 'rsync: [generator] opendir "/mnt/cleanroom-backup/copy/x" failed: Input/output error (5)' in lines and not any("damaged ones" in line for line in lines)


# A4: card's lock, held by another before the closing begins

@contextlib.contextmanager
def lock_held(box):  # noqa: F811
    """Card's lock held by a program 812 of the account's; a list that is not empty if whoever waited for it had to be let go."""
    freed, held = [], os.open(box.root / QUEUE.lstrip("/") / "lock", os.O_RDWR | os.O_CREAT)
    fcntl.flock(held, fcntl.LOCK_EX)
    box.program(812, "flock", f"{QUEUE}/lock", "0100000")
    timer = threading.Timer(3, lambda: (freed.append(1), fcntl.flock(held, fcntl.LOCK_UN)))          # it ends the older code's endless wait
    timer.start()
    try:
        yield freed, held
    finally:
        timer.cancel()
        timer.join()
        os.close(held)


KEEPS = f"card cannot be asked, as flock (812) keeps its lock: {NOT_ASKED}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", [(), ("--stop-now",)])
def test_whoever_keeps_cards_lock_is_named_and_not_waited_for(private, capfd, monkeypatch, way):  # noqa: F811
    slept = []
    monkeypatch.setattr(cleanroomclose, "sleep", lambda _seconds: slept.append(1) if len(slept) < 100 else pytest.fail("it waits for ever"))
    queue(private, *([job(7, "running")] if way else []))
    private.write(STATE, private.read(STATE).replace('"ended": []', '"ended": [], "loaded": {"talk": {"since": 1}}'))
    with lock_held(private) as (freed, _):
        lines, err = close(capfd, *way, left=3)
    assert not freed and lines.count(KEEPS) == 1
    assert err == f"cleanroom: c07 stays open: in use by flock (812): {QUEUE}/lock: end it, and close again\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_when_done_the_holder_of_the_lock_is_waited_for_as_any_program(private, capfd, monkeypatch):  # noqa: F811
    with lock_held(private) as (freed, held):
        slept = []

        def wait(_seconds):
            slept.append(1)
            if len(slept) == cleanroomclose.LOCK_TRIES + 1:
                (private.root / "proc/812/fd/3").unlink()
                fcntl.flock(held, fcntl.LOCK_UN)
        monkeypatch.setattr(cleanroomclose, "sleep", wait)
        lines, err = close(capfd, "--when-done")
    assert not freed and err == "" and KEEPS in lines and f"waiting for flock (812): {QUEUE}/lock to end; Ctrl-C leaves the drive open" in lines and lines[-1] == CLOSED[-1]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_holder_that_is_not_found_is_said_so(private, capfd):  # noqa: F811
    with lock_held(private) as (freed, _):
        (private.root / "proc/812/fd/3").unlink()
        lines, _ = close(capfd)
    assert not freed and f"card cannot be asked, as another program keeps its lock: {NOT_ASKED}" in lines and lines[-1] == CLOSED[-1]


@pytest.fixture(autouse=True)
def _no_seconds(monkeypatch):
    monkeypatch.setattr(cleanroomlock, "sleep", lambda _seconds: None)
