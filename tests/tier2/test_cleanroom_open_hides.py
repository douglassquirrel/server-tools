"""Tier 2: cleanroom open says what of the machine's the drive hides, and opens it all the same, with an exit code of its own (product-manager, 25 December 2026, 02:21Z; PLAN.md, Settled 261)."""
import os

import pytest
from test_cleanroom_checks import box  # noqa: F401
from test_cleanroom_open import HELD, OPENING, PLACE, calls, opened, ready, top_of_the_drive  # noqa: F401

RELEASE = "film: this drive has its own release old, which hides the machine's new"
LAST = "cleanroom: c07 hides something of the machine's, named above: this session uses what is on the drive\n"


def two_releases(box):  # noqa: F811
    for place, name in ((f"{HELD}/work-upper", "old"), ("/data/work", "new")):
        project = box.root / place.lstrip("/") / "film"
        (project / "releases" / name).mkdir(parents=True)
        os.symlink(f"releases/{name}", project / "current")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_hidden_release_is_said_before_the_overlay_and_the_drive_is_open_with_code_5(ready, capfd):  # noqa: F811
    two_releases(ready)
    lines, err = opened(capfd, left=5)
    assert err == LAST and calls(ready) == OPENING
    assert lines.index(RELEASE) < next(n for n, line in enumerate(lines) if line.startswith("from now on everything written"))
    assert lines[-1].startswith(f"c07 is open at {PLACE}.") and ready.read("run/miao/open") == "c07\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_is_taken_off_the_drive(ready, capfd):  # noqa: F811
    two_releases(ready)
    opened(capfd, left=5)
    assert os.readlink(ready.root / HELD.lstrip("/") / "work-upper/film/current") == "releases/old"
    assert os.readlink(ready.root / "data/work/film/current") == "releases/new"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_something_else_to_look_at_both_are_said_and_the_code_is_5(ready, capfd):  # noqa: F811
    two_releases(ready)
    top_of_the_drive(ready, 0o711)
    _, err = opened(capfd, left=5)
    assert "notes.txt (mode 644)" in err and err.endswith(LAST)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_help_names_the_code(ready, capfd):  # noqa: F811
    from test_cleanroom_open import cleanroom
    assert cleanroom("--help") == 0
    assert "  5  open: the drive is open, but it hides something of the machine's, such as a newer release" in capfd.readouterr().out
