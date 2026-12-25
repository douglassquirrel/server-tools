"""Tier 1: what a release of our own tools holds: every command run on the machine itself, the same for an install over ssh and for a drive."""
from pathlib import Path

from servertools import servercard, servercardbundle

HERE = ("card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools")


def test_a_release_holds_every_command_run_on_the_machine_itself():
    assert servercardbundle.OWN_PATHS == HERE


def test_every_path_of_a_release_is_in_the_checkout():
    top = Path(servercard.__file__).parent.parent
    assert [name for name in servercardbundle.OWN_PATHS if not (top / name).exists()] == []
