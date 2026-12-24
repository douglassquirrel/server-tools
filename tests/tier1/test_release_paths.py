"""Tier 1: what a release of our own tools holds: every command run on the machine itself, the same for an install over ssh and for a drive."""
import inspect
from pathlib import Path

import pytest

from servertools import servercard, servercardbundle

HERE = ("card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "servertools")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_holds_every_command_run_on_the_machine_itself():
    assert servercardbundle.OWN_PATHS == HERE
    assert ", ".join(f'"{name}"' for name in HERE) in inspect.getsource(servercard)


def test_every_path_of_a_release_is_in_the_checkout():
    top = Path(servercard.__file__).parent.parent
    assert [name for name in servercardbundle.OWN_PATHS if not (top / name).exists()] == []
