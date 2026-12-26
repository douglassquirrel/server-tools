"""Tier 2: `cleanroom open` and `backup` stop at a program that stands in the work disk (gardener, 26 December 2026, 22:20Z; PLAN.md, Settled 312): a copy to the Mac only reads, so it was not among the programs that may write, and went on beside the session. The machine is
that of test_cleanroom_open.py and test_cleanroom_backup.py."""
import os

import pytest
from test_cleanroom_backup import pair  # noqa: F401
from test_cleanroom_checks import box, cleanroom, everything, look  # noqa: F401
from test_cleanroom_open import PLACE, active, calls, not_opened, ready  # noqa: F401

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")
COPY = "sh (700): /data/work/film-director-tools/takes"
STANDS = f"still writing on /data/work, or standing in it: {COPY}"


def stands(box, number, name, path, group="user.slice/session-4.scope"):  # noqa: F811
    """A program whose folder is this one, with nothing open there."""
    box.write(f"proc/{number}/comm", f"{name}\n")
    box.write(f"proc/{number}/cgroup", f"0::/{group}\n")
    (box.root / f"proc/{number}/fd").mkdir()
    os.symlink(path, box.root / f"proc/{number}/cwd")


@waiting
def test_a_copy_that_goes_on_stops_the_opening(ready, capfd):  # noqa: F811
    stands(ready, 700, "sh", "/data/work/film-director-tools/takes")
    not_opened(ready, capfd, STANDS)


@waiting
def test_and_the_backup_and_all_is_put_back(pair, capfd):  # noqa: F811
    stands(pair, 700, "sh", "/data/work/film-director-tools/takes")
    capfd.readouterr()
    assert cleanroom("backup", "c07", "c08") == 3
    assert capfd.readouterr().err == f"cleanroom: {STANDS}; c08 and c07 are locked, and all is as it was\n"


@pytest.mark.parametrize("path", ["/", "/data", "/data/workshop", "/home/miao"])
def test_who_stands_elsewhere_stops_nothing(ready, path):  # noqa: F811
    stands(ready, 700, "sh", path)
    assert cleanroom("open", "c07") == 0


@waiting
def test_the_mark_is_there_before_it_is_looked_who_stands_there(ready, monkeypatch):  # noqa: F811
    """Else a copy could ask for the marks before the mark, and stand there after the look."""
    from servertools import cleanroomchecks
    seen = []
    real = cleanroomchecks.holders

    def holders(top, *args, **more):
        if more.get("standing"):
            seen.append({name for name in ("opened", "backup") if (ready.root / "run/miao" / name).exists()})
        return real(top, *args, **more)
    monkeypatch.setattr(cleanroomchecks, "holders", holders)
    cleanroom("open", "c07")
    assert seen == [{"opened"}]


@waiting
def test_the_first_look_names_them_as_a_note(box, capfd):  # noqa: F811
    """The card's services and the programs of server-boot may stand there, and are stopped later: so it is no refusal yet."""
    stands(box, 700, "bash", "/data/work")
    code, lines = look(capfd)
    assert code == 0 and "to note: programs standing in /data/work: bash (700): /data/work: nothing is opened while one stands there once the machine's own programs are stopped" in lines
