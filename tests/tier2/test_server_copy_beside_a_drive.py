"""Tier 2: `server-copy get` and a private drive on the server (gardener, 26 December 2026, 21:49Z and 22:20Z; PLAN.md, Settled 312). A copy to the Mac that began before a drive was opened went on beside the session, and `cleanroom open` did not see it. Now the
shell there first stands in what is copied, where `open` sees it, and then asks for cleanroom's marks: as `open` writes its mark first and then looks, one of the two always sees the other. The drive is invented: a mark in a folder of the test's own."""
import os
import subprocess
import threading
import time

import pytest

from servertools import servercopy

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def marks(tmp_path, monkeypatch):
    """The folder of cleanroom's marks on the server."""
    from servertools import drivemarks
    folder = tmp_path / "miao's $marks"
    folder.mkdir()
    monkeypatch.setattr(drivemarks, "MARKS", [str(folder / os.path.basename(mark)) for mark in drivemarks.MARKS])
    return folder


@waiting
def test_the_marks_are_cleanrooms_own():
    from servertools import cardstate, cleanroomchecks, cleanroomsteps, drivemarks
    assert set(drivemarks.MARKS) == {cleanroomsteps.OPEN, cleanroomsteps.BACKING, cleanroomchecks.OPENED, cardstate.CLOSING}


@waiting
@pytest.mark.parametrize("name", ["open", "closing", "backup", "opened"])
def test_beside_any_mark_of_a_private_drive_nothing_comes(site, marks, tmp_path, capfd, name):
    (marks / name).write_text("c07\n", encoding="utf-8")
    assert servercopy.main(["get", str(site.results), str(tmp_path / "home")]) == 223
    assert capfd.readouterr().err == f"a private drive ({marks}/{name} is there, or cannot be looked at): nothing is done beside it\nserver-copy: that is not to be done on gex now, as said above\n"
    assert not list((tmp_path / "home").rglob("*"))


@waiting
def test_with_no_mark_a_folder_and_a_file_come_as_before(site, marks, tmp_path):
    one = next(path for path in site.results.rglob("*") if path.is_file())
    assert servercopy.main(["get", str(site.results), str(one), str(tmp_path / "home")]) == 0
    assert (tmp_path / "home" / one.name).read_bytes() == one.read_bytes() and (tmp_path / "home" / site.results.name).is_dir()


@waiting
@pytest.mark.parametrize("what", ["a folder", "a file"])
def test_it_stands_in_what_it_copies_before_it_asks(site, marks, tmp_path, monkeypatch, what):
    from servertools import drivemarks
    where = tmp_path / "where"
    monkeypatch.setattr(drivemarks, "ASK", f"pwd -P > '{where}'\n{drivemarks.ASK}")
    one = next(path for path in site.results.rglob("*") if path.is_file())
    source, stands = (site.results, site.results) if what == "a folder" else (one, one.parent)
    assert servercopy.main(["get", str(source), str(tmp_path / "home")]) == 0
    assert where.read_text(encoding="utf-8").strip() == os.path.realpath(stands)


@waiting
def test_and_it_stands_there_until_the_copy_has_ended(site, marks, tmp_path, monkeypatch):
    """tar steps out into the folder above at once: the shell that began it does not."""
    wait = tmp_path / "waits"
    wait.write_text("", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_TAR_WAITS", str(wait))
    copying = threading.Thread(target=servercopy.main, args=(["get", str(site.results), str(tmp_path / "home")],))
    copying.start()
    try:
        until = time.monotonic() + 20
        while not (tmp_path / "waits.now").exists() and time.monotonic() < until:
            time.sleep(0.02)
        shells = subprocess.run(["pgrep", "-f", str(marks / "backup")], capture_output=True, text=True, check=False).stdout.split()
        stand = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fn", "-p", ",".join(shells)], capture_output=True, text=True, check=False).stdout.splitlines()
        assert f"n{os.path.realpath(site.results)}" in stand
    finally:
        wait.unlink()
        copying.join(30)


@waiting
def test_a_source_that_the_account_may_not_enter_is_said_as_before(site, marks, tmp_path, capfd):
    shut = site.results.parent / "shut"
    (shut / "in").mkdir(parents=True)
    shut.chmod(0o600)
    try:
        code = servercopy.main(["get", str(shut), str(tmp_path / "home")])
    finally:
        shut.chmod(0o755)
    assert code == 156 and "server-copy: the copy of " in capfd.readouterr().err.splitlines()[-1]
