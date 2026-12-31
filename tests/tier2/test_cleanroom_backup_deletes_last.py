"""Tier 2: what is gone on the main drive goes from the backup last, once all that is new is whole there; first only where there is no room for both, and then that is said before the question (gardener's second reading of 64d48bc, 31 December 2026,
M1 and M2). A film that was renamed had its good second copy deleted hours before the new one was whole; and on a drive filled to the last block no folder could be made before the deletion that would have made room.
What the real rsync 3.5.2 does was seen that day: with --delete-after it deletes nothing after a read error; a run that only deletes works on a full drive; it refuses a --temp-dir that is not there."""
import errno
import os
import pathlib

import pytest
from test_cleanroom_backup import (  # noqa: F401
    COPY,
    EXCLUDES,
    MAIN,
    REAL,
    SOURCE,
    TARGET,
    backed_up,
    calls,
    pair,
)
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_room import film, free, listed  # noqa: F401

waits = pytest.mark.xfail(strict=True, reason="waiting for the code")
HALF_DONE = f"{COPY}/.cleanroom-backup-log/half-done"
ONLY_DELETING = f"rsync -aHAX --delete {EXCLUDES} --existing --ignore-existing {SOURCE} {TARGET}"
ALONE = ("note: there is room on c08 only once what c07 no longer has is deleted there, so that goes first: until the copy is whole, what was renamed or moved on c07 is on c07 alone")
WAY_ON = "take away on c07 what is no longer needed, or take a larger drive as the backup: delete nothing on c08; restart the machine, and run once more: "


@pytest.fixture
def no_folder(monkeypatch, pair):  # noqa: F811
    """No folder for half files can be made, for want of room or as told, for as long as `until` says."""
    def set_it(number=errno.ENOSPC, until=lambda: False):
        real = pathlib.Path.mkdir

        def mkdir(path, *args, **more):
            if path.name == "half-done" and not until():
                raise OSError(number, os.strerror(number))
            return real(path, *args, **more)
        monkeypatch.setattr(pathlib.Path, "mkdir", mkdir)
    return set_it


@waits
def test_where_there_is_room_for_both_the_old_goes_last_and_nothing_is_said(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, "gone.mov", 60)
    listed(pair, ">f+++++++++ new.mov", "*deleting   gone.mov")
    free(133)
    lines, _ = backed_up(capfd)
    assert " --delete-after " in REAL and REAL in calls(pair) and ONLY_DELETING not in calls(pair) and ALONE not in lines


@waits
def test_where_only_the_deleting_makes_room_it_goes_first_and_that_is_said_before_the_question(pair, capfd, free, monkeypatch):  # noqa: F811
    film(pair, MAIN, "new.mov", 100)
    film(pair, COPY, "gone.mov", 60)
    listed(pair, ">f+++++++++ new.mov", "*deleting   gone.mov")
    free(100)
    before = []
    monkeypatch.setattr("servertools.cleanroombackuprun.ask", lambda _question: (before.append(capfd.readouterr().out), "yes")[1])
    backed_up(capfd)
    assert f"cleanroom: {ALONE}\n" in before[0]
    did = calls(pair)
    assert did.index("mount -o remount,ro /data/work") < did.index(ONLY_DELETING) < did.index(REAL)


@waits
def test_a_drive_full_to_the_last_block_is_helped_by_a_run_that_deletes(pair, capfd, free, no_folder):  # noqa: F811
    """As d29290c could leave it: no folder for half files yet, and a large file taken away on the main drive since."""
    film(pair, COPY, "gone.mov", 60)
    listed(pair, "*deleting   gone.mov")
    free(0)
    no_folder(until=lambda: ONLY_DELETING in calls(pair))
    lines, err = backed_up(capfd)
    assert err == "" and "copied, and compared: the two are the same" in lines
    assert calls(pair).index(ONLY_DELETING) < calls(pair).index(REAL)


@waits
def test_a_full_drive_with_nothing_to_copy_or_delete_is_compared_without_that_folder(pair, capfd, free, no_folder):  # noqa: F811
    listed(pair)
    free(0)
    no_folder()
    lines, err = backed_up(capfd)
    assert err == "" and "copied, and compared: the two are the same" in lines
    real, = (call for call in calls(pair) if call.startswith("rsync -aHAXc "))
    assert "--temp-dir" not in real


@waits
@pytest.mark.parametrize(("number", "way"), [(errno.ENOSPC, WAY_ON), (errno.EIO, "restart the machine, and run once more: ")])
def test_a_folder_that_cannot_be_made_ends_the_run_with_nothing_copied(pair, capfd, no_folder, number, way):  # noqa: F811
    no_folder(number)
    _, err = backed_up(capfd, left=4)
    assert err.startswith(f"cleanroom: /{HALF_DONE} cannot be made ready: {os.strerror(number)}; both drives are locked; nothing was copied: {way}") and REAL not in calls(pair)


@waits
def test_the_folder_is_emptied_and_stays(pair, capfd):  # noqa: F811
    """Taken away and made anew it would give up a block that the command log may take."""
    pair.write(f"{HALF_DONE}/.film.mov.Ab12Cd", "half a film")
    pair.write(f"{HALF_DONE}/deep/er", "x")
    (pair.root / HALF_DONE).chmod(0o755)
    was = (pair.root / HALF_DONE).stat().st_ino
    backed_up(capfd)
    now = (pair.root / HALF_DONE).stat()
    assert now.st_ino == was and now.st_mode & 0o777 == 0o700 and not os.listdir(pair.root / HALF_DONE)


# What is said once a copy has failed

def unread(pair, name):  # noqa: F811
    (pair.folder / "rsync-err-copy").write_text(f'rsync: [sender] read errors mapping "{pair.root}/{MAIN}/{name}": Input/output error (5)\nrsync error: some files/attrs were not transferred (code 23)\n', encoding="utf-8")


@waits
def test_a_file_that_cannot_be_read_and_has_no_such_name_on_the_backup_gets_no_line_that_cannot_work(pair, capfd):  # noqa: F811
    unread(pair, "new.txt")
    lines, _ = backed_up(capfd, left=4)
    assert "c07 cannot give new.txt, and c08 has no file of that name: if it was renamed or moved on c07, its good copy is on c08 still, under the old name: look for that before anything else is done with either drive" in lines
    assert not any(line.lstrip().startswith("sudo cp -p") for line in lines)


@waits
def test_and_where_the_old_names_went_first_it_says_so(pair, capfd, free):  # noqa: F811
    film(pair, MAIN, "new.txt", 100)
    film(pair, COPY, "gone.txt", 60)
    free(100)
    unread(pair, "new.txt")
    lines, _ = backed_up(capfd, left=4)
    assert "c07 cannot give new.txt, and c08 has no file of that name: if it was renamed or moved on c07, its old copy was among what was deleted on c08 to make room" in lines


@waits
def test_a_copy_that_ran_out_of_room_all_the_same_gives_the_way_on(pair, capfd):  # noqa: F811
    (pair.folder / "rsync-err-copy").write_text("rsync: [receiver] write failed on \"/x\": No space left on device (28)\nrsync error: error in file IO (code 11)\n", encoding="utf-8")
    _, err = backed_up(capfd, left=4)
    assert f"; the copy stopped half way: the main drive is unharmed, and c08 holds some of it: {WAY_ON}" in err


@waits
def test_a_replaced_file_that_keeps_another_name_on_the_backup_frees_nothing(pair, capfd, free):  # noqa: F811
    for name in ("one.mov", "two.mov"):
        film(pair, MAIN, name, 50)
        film(pair, COPY, name, 50)
        os.link(pair.root / COPY / name, pair.root / COPY / f"stays-{name}")
    listed(pair, ">fcst...... one.mov", ">fcst...... two.mov")
    free(131)
    _, err = backed_up(capfd, left=3)
    assert "c08 has 131.0 MiB free, and the copy with its log needs 132.0 MiB" in err
    free(133)
    (pair.folder / "rsync-n").unlink()
    backed_up(capfd)
