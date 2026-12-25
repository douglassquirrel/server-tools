"""Tier 2: what cleanroom, as root, writes and reads where another account may have put something (our own reading, 25 December 2026; PLAN.md, Settled 269 and 272): card's folder on the drive and on the machine, the drive's own
folder, the place of a backup's two drives, and card's lock at the closing. Stand-ins as in test_cleanroom_open.py; tests are not run as root, so whose a thing is, is looked at in tier 1 (test_cleanroom_top.py)."""
import os
import stat

import pytest
from test_cleanroom_backup import COPY, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom, job  # noqa: F401
from test_cleanroom_close import UNASKED, close, private, queue  # noqa: F401
from test_cleanroom_open import (  # noqa: F401
    HELD,
    calls,
    kept_on_the_drive,
    not_opened,
    opened,
    ready,
)
from test_cleanroom_stops import unlocked

from servertools import cardapart, cleanroomsteps
from servertools.serverreadonly import Failed

CONF = "data/work/card-queue/card.conf"
ON_DRIVE = f"{HELD.lstrip('/')}/work-upper/card-queue"
LOCK = "data/work/card-queue/lock"


@pytest.fixture
def elsewhere(ready):  # noqa: F811
    """A folder of root's, out of the drive, with one file."""
    folder = ready.folder / "root's own"
    folder.mkdir(mode=0o700)
    (folder / "file").write_text("as it was\n", encoding="utf-8")
    (folder / "file").chmod(0o600)
    return folder


def untouched(folder):
    return os.listdir(folder) == ["file"] and (folder / "file").read_text(encoding="utf-8") == "as it was\n" and (folder.stat().st_mode & 0o777, (folder / "file").stat().st_mode & 0o777) == (0o700, 0o600)


def brought(box):  # noqa: F811
    """card.conf on the drive, if it is a plain file."""
    path = box.root / ON_DRIVE / "card.conf"
    return path.read_text(encoding="utf-8") if stat.S_ISREG(path.lstat().st_mode) else None


# 1. card.conf, brought to a folder that a session before could write in

def test_a_link_that_a_session_left_in_the_place_of_card_conf_is_not_written_through(ready, elsewhere, capfd):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/card-queue/state.json", "{}")
    (ready.root / ON_DRIVE / "card.conf").symlink_to(elsewhere / "file")
    opened(capfd)
    assert untouched(elsewhere) and brought(ready) == "OWNER=ana\n"


@pytest.mark.parametrize("what", ["a pipe", "a folder"])
def test_whatever_a_session_left_in_the_place_of_card_conf_is_taken_away(ready, capfd, what):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/card-queue/state.json", "{}")
    there = ready.root / ON_DRIVE / "card.conf"
    if what == "a pipe":
        os.mkfifo(there)
    else:
        (there / "in it").mkdir(parents=True)
    opened(capfd)
    assert brought(ready) == "OWNER=ana\n" and ready.read(f"{ON_DRIVE}/state.json") == "{}"


@pytest.mark.parametrize("what", ["a link", "a file"])
def test_whatever_a_session_left_in_the_place_of_cards_folder_is_taken_away(ready, elsewhere, capfd, what):  # noqa: F811
    kept_on_the_drive(ready, "work-upper/film.txt", "words\n")
    if what == "a link":
        (ready.root / ON_DRIVE).symlink_to(elsewhere)
    else:
        ready.write(ON_DRIVE, "a file\n")
    opened(capfd)
    assert untouched(elsewhere) and brought(ready) == "OWNER=ana\n" and not (ready.root / ON_DRIVE).is_symlink()


def test_card_conf_on_the_drive_has_the_rights_of_the_machines(ready, capfd):  # noqa: F811
    (ready.root / CONF).chmod(0o640)
    opened(capfd)
    assert (ready.root / ON_DRIVE / "card.conf").stat().st_mode & 0o7777 == 0o640


def test_a_card_conf_that_is_a_link_is_refused_before_anything_is_done(ready, elsewhere, capfd):  # noqa: F811
    (ready.root / CONF).unlink()
    (ready.root / CONF).symlink_to(elsewhere / "file")
    assert cleanroom("open", "c07") == 3
    assert "NOT OK: the card's jobs: /data/work/card-queue/card.conf is a link: put the file itself in its place" in capfd.readouterr().out and calls(ready) == []


def test_a_card_conf_that_becomes_a_link_after_the_look_is_not_followed(ready, elsewhere):  # noqa: F811
    (ready.root / CONF).unlink()
    (ready.root / CONF).symlink_to(elsewhere / "file")
    with pytest.raises(Failed, match="card.conf cannot be brought to the drive: it is not a plain file"):
        cleanroomsteps.bring_card_conf("/data/work/card-queue", "/mnt/client/c07")
    assert not (ready.root / ON_DRIVE / "card.conf").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_swapped_once_its_card_conf_was_read_gives_the_layer_nobody_elses_owner(ready, elsewhere, monkeypatch):  # noqa: F811
    """gardener's M4: the text was read as one folder's, and the owner asked of the path once more: with a link to a folder of root's put there between the two, the account's words were root's in the layer. Whose it is cannot differ in a
    test, so the folder's rights tell which one was looked at."""
    folder, real = ready.root / "data/work/card-queue", cardapart.converse
    folder.chmod(0o750)
    elsewhere.chmod(0o711)

    def then_the_link(*args):
        real(*args)
        folder.rename(folder.with_name("moved"))
        folder.symlink_to(elsewhere)
    monkeypatch.setattr(cardapart, "converse", then_the_link)
    cleanroomsteps.bring_card_conf("/data/work/card-queue", "/mnt/client/c07")
    assert (ready.root / ON_DRIVE).stat().st_mode & 0o7777 == 0o750 and ready.read(f"{ON_DRIVE}/card.conf") == "OWNER=ana\n"


# 4. The drive's own folder

@pytest.mark.parametrize("what, why", [("a link", "it is a link"), ("a file", "it is no folder"), ("open to others", "others can reach it, mode 755")])
def test_a_drive_whose_folder_is_not_one_that_cleanroom_made_is_refused_and_nothing_is_written_in_it(ready, elsewhere, capfd, what, why):  # noqa: F811
    held = ready.root / HELD.lstrip("/")
    if what == "a link":
        held.symlink_to(elsewhere)
    elif what == "a file":
        ready.write(HELD.lstrip("/"), "a file\n")
    else:
        held.mkdir()
        held.chmod(0o755)
    not_opened(ready, capfd, f"its folder cleanroom is not as cleanroom makes it ({why}), so another account may have put it there, and root would write in it: ask whoever prepared c07")
    assert untouched(elsewhere) and calls(ready)[-1] == "cryptsetup close c07" and (what != "open to others" or os.listdir(held) == [])


# 3. The two drives of a backup

def test_the_folder_that_holds_a_backups_two_drives_is_shut_to_other_accounts_before_they_are_mounted(pair, capfd, monkeypatch):  # noqa: F811
    places, seen, real = (pair.root / COPY).parent, [], cleanroomsteps.mount
    places.chmod(0o755)
    monkeypatch.setattr(cleanroomsteps, "mount", lambda *args: (seen.append(places.stat().st_mode & 0o777), real(*args)))
    backed_up(capfd)
    assert seen == [0o700, 0o700]


# 6. The layer over /data/work gives nobody a program of root's, or a device, as the drive below it does not

def test_the_layer_is_mounted_as_the_drive_is_with_no_suid_programs_and_no_devices(ready, capfd):  # noqa: F811
    opened(capfd)
    [line] = [line for line in ready.read("proc/mounts").splitlines() if line.startswith("overlay /data/work ")]
    assert {"rw", "nosuid", "nodev"} <= set(line.split()[3].split(","))


# 2. Nothing in card's folder keeps a drive open, or holds the closing

CLOSED = "c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot"
NOT_ASKED = "so card's jobs were not looked at, and none of its services was stopped"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("way", [(), ("--stop-now",), ("--when-done",)])
@pytest.mark.parametrize("what, why", [(b"OWNER\n", "card.conf line 1: not KEY=value: 'OWNER'"), (b"\xff\xfe", "/data/work/card-queue/card.conf cannot be read: it is not text"),
                                       (None, "there is no card.conf in /data/work/card-queue: write one with a line OWNER=NAME"), ("a link", "/data/work/card-queue/card.conf is a link: put the file itself in its place")])
def test_a_card_conf_that_cannot_be_used_does_not_keep_the_drive_open(private, capfd, what, why, way):  # noqa: F811
    path = private.root / CONF
    path.unlink()
    if what == "a link":
        path.symlink_to(private.root / "etc/cleanroom.conf")
    elif what is not None:
        path.write_bytes(what)
    lines, err = close(capfd, *way, left=1)          # the drive is closed, but a service of card's may run on, with what it read in memory
    assert err == "" and lines.count(f"{why}: {NOT_ASKED}") == 1 and lines[-1] == UNASKED and unlocked(private) == []


def test_a_program_on_the_drive_keeps_it_open_as_ever_when_card_conf_cannot_be_used(private, capfd):  # noqa: F811
    private.write(CONF, "OWNER\n")
    private.program(812, "less", f"{HELD}/film.txt", "0100000")
    _, err = close(capfd, left=3)
    assert "in use by less (812)" in err


def test_a_link_in_the_place_of_cards_lock_does_not_hold_the_closing(private, elsewhere, capfd):  # noqa: F811
    (private.root / LOCK).unlink(missing_ok=True)
    (private.root / LOCK).symlink_to(elsewhere / "file")
    lines, _ = close(capfd, "--stop-now")
    assert lines[-1] == CLOSED and untouched(elsewhere)


def test_a_pipe_put_in_the_place_of_the_lock_once_the_card_is_held_does_not_hold_the_closing(private, capfd, monkeypatch):  # noqa: F811
    """From the moment that all is stopped no Ctrl-C is heard: whoever waited at the pipe there would wait for ever."""
    real = cardapart.stop_services

    def then_the_pipe(*args):
        real(*args)
        (private.root / LOCK).unlink()
        os.mkfifo(private.root / LOCK)
    monkeypatch.setattr(cardapart, "stop_services", then_the_pipe)
    waited, real_open = [], open

    def opening(path, *more, **others):
        """open, but that a pipe is not waited at: it is noted, and refused."""
        if not isinstance(path, int) and os.path.lexists(path) and stat.S_ISFIFO(os.lstat(path).st_mode):
            waited.append(str(path))
            raise OSError(5, "it would have waited at a pipe")
        return real_open(path, *more, **others)
    monkeypatch.setattr("builtins.open", opening)
    lines, _ = close(capfd, "--stop-now")
    assert waited == [] and lines[-1] == CLOSED and "the card is still reserved on c07, for 24 hours at most: card release frees it" in lines
