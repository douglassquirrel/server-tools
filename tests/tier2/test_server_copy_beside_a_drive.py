"""Tier 2: what server-copy brings to the Mac and a private drive on the server (gardener, 26 December 2026, 21:49Z and 22:20Z, and 27 December, 08:12Z; PLAN.md, Settled 312 and 314). A copy to the Mac that began before a drive was opened went on beside the session, and `cleanroom open` did not see
it. Now each call to the server for get, home and ls first stands in the work disk, whatever it copies and wherever that lies, and then asks for cleanroom's marks: as `open` writes its mark first and then looks who stands there, one of the two always sees the other. The drive is invented: a mark in
a folder of the test's own, and so is the work disk."""
import os
import shlex
import subprocess
import threading
import time

import pytest

from servertools import copyhome, drivemarks, servercopy, servers

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOT_NOW = "server-copy: that is not to be done on gex now, as said above\n"


@pytest.fixture
def work(tmp_path, monkeypatch):
    """The work disk of the server."""
    folder = tmp_path / "the work's $disk"
    folder.mkdir()
    monkeypatch.setattr(drivemarks, "WORK", str(folder), raising=False)
    return folder


@pytest.fixture
def marks(tmp_path, monkeypatch, work):
    """The folder of cleanroom's marks on the server."""
    folder = tmp_path / "miao's $marks"
    folder.mkdir()
    monkeypatch.setattr(drivemarks, "MARKS", [str(folder / os.path.basename(mark)) for mark in drivemarks.MARKS])
    return folder


@pytest.fixture
def stood(tmp_path, monkeypatch, marks):
    """Where each question for the marks was asked from, one after the other."""
    where = tmp_path / "where"
    monkeypatch.setattr(drivemarks, "STAND", drivemarks.STAND.replace("while [", f"pwd -P >> '{where}'\nwhile [", 1), raising=False)
    return lambda: where.read_text(encoding="utf-8").splitlines() if where.exists() else []


def beside(marks, name):
    return f"a private drive ({marks}/{name} is there, or cannot be looked at): nothing is done beside it\n"


def test_the_marks_and_the_work_disk_are_cleanrooms_own():
    from servertools import cardstate, cleanroomchecks, cleanroomsteps
    assert set(drivemarks.MARKS) == {cleanroomsteps.OPEN, cleanroomsteps.BACKING, cleanroomchecks.OPENED, cardstate.CLOSING}
    assert getattr(drivemarks, "WORK", cleanroomchecks.WORK) == cleanroomchecks.WORK == "/data/work"


@pytest.mark.parametrize("name", ["open", "closing", "backup", "opened"])
def test_beside_any_mark_of_a_private_drive_nothing_comes(site, marks, tmp_path, capfd, name):
    (marks / name).write_text("c07\n", encoding="utf-8")
    assert servercopy.main(["get", str(site.results), str(tmp_path / "home")]) == 223
    assert capfd.readouterr().err == beside(marks, name) + NOT_NOW
    assert not list((tmp_path / "home").rglob("*"))


def test_with_no_mark_a_folder_and_a_file_come_as_before(site, marks, tmp_path):
    one = next(path for path in site.results.rglob("*") if path.is_file())
    assert servercopy.main(["get", str(site.results), str(one), str(tmp_path / "home")]) == 0
    assert (tmp_path / "home" / one.name).read_bytes() == one.read_bytes() and (tmp_path / "home" / site.results.name).is_dir()


@waiting
def test_each_call_of_a_get_stands_in_the_work_disk_and_asks(site, stood, work, tmp_path):
    """What there is to copy, the copy, and the check after it; the source lies elsewhere, as /mnt or / would."""
    assert servercopy.main(["get", str(site.results), str(tmp_path / "home")]) == 0
    assert stood() == [os.path.realpath(work)] * 3


@waiting
@pytest.mark.parametrize("words", [("get", "--dry-run"), ("ls",)])
def test_what_only_looks_asks_too(site, marks, tmp_path, capfd, words):
    """It would say names and sizes of the drive's own files."""
    (marks / "open").write_text("c07\n", encoding="utf-8")
    paths = [str(site.results), *([str(tmp_path / "home")] if words[0] == "get" else [])]
    assert servercopy.main([*words, *paths]) == 223
    heard = capfd.readouterr()
    assert (heard.out, heard.err) == ("", beside(marks, "open") + NOT_NOW)


def while_it_packs(site, tmp_path, monkeypatch, act):
    """Run a get, and this while its tar on the server is at work; the get's exit code."""
    wait, codes = tmp_path / "waits", []
    wait.write_text("", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_TAR_WAITS", str(wait))
    copying = threading.Thread(target=lambda: codes.append(servercopy.main(["get", str(site.results), str(tmp_path / "home")])))
    copying.start()
    try:
        until = time.monotonic() + 20
        while not (tmp_path / "waits.now").exists() and time.monotonic() < until:
            time.sleep(0.02)
        act()
    finally:
        wait.unlink()
        copying.join(30)
    return codes[0]


@waiting
def test_a_shell_stands_in_the_work_disk_until_the_copy_has_ended(site, marks, work, tmp_path, monkeypatch):
    """tar steps out into the folder of the source at once: the shell that began it does not."""
    stand = []

    def look():
        shells = subprocess.run(["pgrep", "-f", str(marks / "backup")], capture_output=True, text=True, check=False).stdout.split()
        stand.extend(subprocess.run(["lsof", "-a", "-d", "cwd", "-Fn", "-p", ",".join(shells)], capture_output=True, text=True, check=False).stdout.splitlines())
    assert while_it_packs(site, tmp_path, monkeypatch, look) == 0
    assert f"n{os.path.realpath(work)}" in stand


@waiting
def test_a_drive_that_is_opened_after_the_copy_is_not_read_by_the_check(site, marks, tmp_path, monkeypatch, capfd):
    """Up to ten names of its files came to the Mac, as missing there."""
    assert while_it_packs(site, tmp_path, monkeypatch, lambda: (marks / "opened").write_text("c07\n", encoding="utf-8")) == 223
    assert capfd.readouterr().err == beside(marks, "opened") + NOT_NOW


@waiting
def test_a_work_disk_that_cannot_be_entered_is_no_place_to_stand(site, marks, work, tmp_path, capfd):
    work.chmod(0o600)
    try:
        code = servercopy.main(["get", str(site.results), str(tmp_path / "home")])
    finally:
        work.chmod(0o755)
    assert (code, capfd.readouterr().err) == (223, f"{work} cannot be entered, so a private drive that is opened meanwhile would not wait for this: nothing is done\n{NOT_NOW}")


def test_a_server_without_a_work_disk_is_copied_from_as_before(site, marks, work, tmp_path):
    work.rmdir()
    assert servercopy.main(["get", str(site.results), str(tmp_path / "home")]) == 0


def test_a_source_named_from_the_logins_folder_is_still_found_there(site, marks, tmp_path, monkeypatch):
    monkeypatch.chdir(site.results.parent)
    assert servercopy.main(["--settings", str(site.settings), "get", site.results.name, str(tmp_path / "home")]) == 0
    assert (tmp_path / "home" / site.results.name).is_dir()


@waiting
def test_a_source_whose_name_begins_with_a_dash_is_no_option(site, marks, tmp_path):
    odd = site.results.parent / "-odd"
    odd.mkdir()
    (odd / "one.txt").write_text("one", encoding="utf-8")
    assert servercopy.main(["get", str(odd), str(tmp_path / "home")]) == 0
    assert (tmp_path / "home/-odd/one.txt").read_text(encoding="utf-8") == "one"


def test_a_source_that_the_account_may_not_enter_is_said_as_before(site, marks, tmp_path, capfd):
    shut = site.results.parent / "shut"
    (shut / "in").mkdir(parents=True)
    shut.chmod(0o600)
    try:
        code = servercopy.main(["get", str(shut), str(tmp_path / "home")])
    finally:
        shut.chmod(0o755)
    assert code == 156 and "server-copy: the copy of " in capfd.readouterr().err.splitlines()[-1]


@waiting
def test_what_is_asked_first_stands_there_to_its_end(marks, work):
    """card-try's words, for each of its steps: the same shell goes on to the command, in the work disk."""
    done = subprocess.run([*drivemarks.asked_first(), "pwd", "-P"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout) == (0, f"{os.path.realpath(work)}\n")


# home, and after-job, which brings home by the same rsync

def rsync_words(argv):
    """The command that ssh gives to the server's shell, from rsync's arguments: the Mac's rsync splits --rsync-path as a shell does, and ssh joins the words again (seen, 27 December 2026)."""
    [given] = [word[len("--rsync-path="):] for word in argv if word.startswith("--rsync-path=")]
    return " ".join(shlex.split(given))


def home_argv():
    return copyhome.rsync_argv("ssh", {"user": "root", "address": "203.0.113.7"}, "/data/work/x", "/tmp/home", [], False, False)


@waiting
@pytest.mark.parametrize("mark", [None, "open"])
def test_homes_rsync_is_begun_by_the_same_question(marks, work, tmp_path, monkeypatch, mark):
    (tmp_path / "bin").mkdir()
    os.symlink("/bin/echo", tmp_path / "bin/rsync")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    if mark:
        (marks / mark).write_text("c07\n", encoding="utf-8")
    done = subprocess.run(["sh", "-c", f"{rsync_words(home_argv())} --server . '/data/work/it'\\''s x'"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout, done.stderr) == ((223, "", beside(marks, "open")) if mark else (0, "--server . /data/work/it's x\n", ""))


@waiting
def test_a_shell_stands_in_the_work_disk_until_homes_rsync_has_ended(work, marks):
    said = rsync_words(home_argv())
    assert said.endswith(" rsync")
    begun = subprocess.Popen(["sh", "-c", f"{said[:-len('rsync')]} sh -c 'cd / && exec sleep 47'"])
    try:
        until, stand = time.monotonic() + 10, ""
        while f"n{os.path.realpath(work)}\n" not in stand and time.monotonic() < until:
            family = subprocess.run(["pgrep", "-f", str(marks / "backup")], capture_output=True, text=True, check=False).stdout.split()
            stand = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fn", "-p", ",".join(family) or "0"], capture_output=True, text=True, check=False).stdout
        assert f"n{os.path.realpath(work)}\n" in stand and begun.poll() is None
    finally:
        subprocess.run(["pkill", "-f", "^sleep 47"], check=False)
        begun.wait(10)


@waiting
@pytest.mark.parametrize("code", [223, 12])
def test_a_home_beside_a_drive_is_refused_and_not_tried_again(code):
    """rsync ends as the server's shell did, or as where a connection was lost: our own words tell which."""
    from servertools.copybase import Refused
    said = "a private drive (/run/miao/open is there, or cannot be looked at): nothing is done beside it"
    done = subprocess.CompletedProcess([], code, "", f"{said}\nrsync(53362): error: unexpected end of file\n")
    with pytest.raises(Refused) as refused:
        copyhome._judge(done, "gex", "/data/work/x")
    assert (refused.value.code, refused.value.message) == (servers.NOT_FIRST, f"server-copy: nothing of /data/work/x is copied from gex now: {said}")


@waiting
def test_the_help_names_the_code(capfd):
    assert servercopy.main(["--help"]) == 0
    assert "\n  223  " in capfd.readouterr().out
