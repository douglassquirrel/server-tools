"""Tier 2: what rsync has not finished when the power goes, or when it has to be killed, lies in a folder of its own on the backup (gardener's second reading of d29290c, 29 December 2026, mend 1). Beside the good files
it was newer than anything on the main drive, and the next backup was refused: "work done on the backup would be lost". The drives are the invented ones of test_cleanroom_backup.py."""
import errno
import shutil
import stat

import pytest
from test_cleanroom_backup import COPY, EXCLUDES, SOURCE, TARGET, backed_up, pair  # noqa: F401
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_open import calls

from servertools import cleanroombackuprun

HALF_DONE = f"{COPY}/.cleanroom-backup-log/half-done"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_is_not_finished_has_a_folder_of_its_own_which_only_root_reads(pair, capfd):  # noqa: F811
    backed_up(capfd)
    assert f"rsync -aHAXc --delete {EXCLUDES} --delete-after --temp-dir=/{HALF_DONE} {SOURCE} {TARGET}" in calls(pair)
    assert stat.S_IMODE((pair.root / HALF_DONE).stat().st_mode) == 0o700


def test_the_two_looks_need_no_such_folder_as_the_backup_can_only_be_read_at_the_first(pair, capfd):  # noqa: F811
    backed_up(capfd)
    looks = [call for call in calls(pair) if call.startswith("rsync -aHAXnci")]
    assert len(looks) == 2 and not any("--temp-dir" in call for call in looks)


def test_half_a_file_that_a_power_cut_left_is_no_work_of_anybodys_and_is_gone_before_the_copy(pair, capfd, monkeypatch):  # noqa: F811
    pair.write(f"{HALF_DONE}/.film.mov.Ab12Cd", "half a film")          # of now, and so newer than all on the main drive
    there, rsync = [], cleanroombackuprun._rsync

    def looked(*flags, **more):
        there.append(sorted(path.name for path in (pair.root / HALF_DONE).iterdir()))
        return rsync(*flags, **more)
    monkeypatch.setattr(cleanroombackuprun, "_rsync", looked)
    _, err = backed_up(capfd)
    assert err == "" and there == [[".film.mov.Ab12Cd"], [], []]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_cannot_be_emptied_ends_the_run_in_words(pair, capfd, monkeypatch):  # noqa: F811
    pair.write(f"{HALF_DONE}/deep/.film.mov.Ab12Cd", "half a film")

    def broken(path, *_args, **_more):
        raise OSError(errno.EIO, "Input/output error", str(path))
    monkeypatch.setattr(shutil, "rmtree", broken)
    _, err = backed_up(capfd, left=4)
    assert err.startswith(f"cleanroom: /{HALF_DONE} cannot be made ready: Input/output error; both drives are locked; nothing was copied: restart the machine, and run once more: ")
