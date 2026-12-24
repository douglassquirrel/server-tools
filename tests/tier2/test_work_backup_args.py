"""Tier 2: work-backup's arguments, its help and its program file (Settled 240 and 241)."""
import subprocess
import sys
from pathlib import Path

import pytest

from servertools import workbackup


@pytest.mark.parametrize("args", [[], ["--drive"], ["--driv", "b01"], ["--drive", "i01"], ["--drive", "c07"], ["--drive", "b1"], ["--drive", "/dev/sda1"], ["--drive", "b01", "--dry"], ["--drive", "b01", "x"]])
def test_wrong_arguments_are_2(capfd, args):
    assert workbackup.main(args) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_private_drive_s_code_is_refused_in_words(capfd):
    assert workbackup.main(["--drive", "c07"]) == 2
    assert "'c07': a backup drive's label is b and two or three digits, such as b01: a private drive is never the target" in capfd.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_help_names_every_flag_and_exit_code(capfd):
    assert workbackup.main(["--help"]) == 0
    text = capfd.readouterr().out
    for word in ("--drive CODE", "--new-drive", "--allow-deletions", "--dry-run", "/etc/work-backup.conf", "backup.list", *(f"\n  {code}  " for code in range(5))):
        assert word in text


def test_the_work_backup_file_is_the_program():
    program = Path(workbackup.__file__).parent.parent / "work-backup"
    done = subprocess.run([sys.executable, str(program), "--help"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "")
