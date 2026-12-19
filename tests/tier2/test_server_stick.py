"""Tier 2: server-setup stick, the folder of our tools on a drive that is carried to a machine with no network (question 97; PLAN.md, Settled 152):
filled on the Mac from the checkout's commit, read back, and checked beside its list of SHA-256 sums anywhere. git is the stand-in
(tests/stubs/git), which archives an invented tree; the drive is a folder of the test's own, with a space, an apostrophe and a $ in its name."""
import errno
import hashlib
import os

import pytest
from conftest import FIRST, SECOND, git_calls

from servertools import serverstick

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
LATER = NOW + 3600
EXPECT = "PROCESSOR=Example 9000X\nMEMORY=250G\n"
NO_EXPECT = "to note: no expected values (--expect FILE): accept will only note most of what it finds"
NO_PACKAGES = "to note: no Ubuntu packages (--programs FOLDER): the burn-in will find only the programs the machine has"


def said(*lines):
    return "".join(f"server-setup: stick: {line}\n" for line in lines)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """The checkout's commit: two programs, a module, and a tests folder that must stay behind, with a link in it."""
    folder = tmp_path / "tree"
    (folder / "servertools").mkdir(parents=True)
    (folder / "tests").mkdir()
    (folder / "server-setup").write_text("#!/bin/sh\necho setup\n", encoding="utf-8")
    (folder / "server-setup").chmod(0o755)
    (folder / "README.md").write_text("Für alle\n", encoding="utf-8")
    (folder / "README.md").chmod(0o644)
    (folder / "servertools" / "card.py").write_text("VERSION = 1\n", encoding="utf-8")
    (folder / "tests" / "test_card.py").write_text("", encoding="utf-8")
    (folder / "tests" / "stub").symlink_to("test_card.py")
    monkeypatch.setenv("AFTER_TEST_GIT_LOG", str(tmp_path / "git calls"))
    monkeypatch.setenv("AFTER_TEST_GIT_TREE", str(folder))
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", FIRST)
    monkeypatch.setattr(serverstick, "CHECKOUT", tmp_path / "the checkout")
    return folder


@pytest.fixture
def drive(site, tree, tmp_path):
    folder = tmp_path / "the $drive's"
    (folder / "models").mkdir(parents=True)
    (folder / "models" / "m.bin").write_bytes(b"not ours")
    return folder


@pytest.fixture
def expect(tmp_path):
    path = tmp_path / "miao.conf"
    path.write_text(EXPECT, encoding="utf-8")
    return path


@pytest.fixture
def packages(tmp_path):
    folder = tmp_path / "packages"
    folder.mkdir()
    (folder / "fio_3.39_amd64.deb").write_bytes(b"\x00fio\xff")
    (folder / "libaio1t64_0.3%3a1_amd64.deb").write_bytes(b"libaio")
    (folder / "._fio_3.39_amd64.deb").write_bytes(b"macOS's own")
    (folder / "notes.txt").write_text("not a package", encoding="utf-8")
    return folder


def contents(folder):
    """Every file under the folder, by its path, with what is in it."""
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def fill(drive, now=NOW, **given):
    return serverstick.fill(str(drive), given.get("expect"), given.get("programs"), given.get("commit"), given.get("dry_run", False), now)


# Filling

def test_fill_writes_the_tools_the_values_the_packages_and_the_list(drive, expect, packages, tmp_path, capfd):
    assert fill(drive, expect=str(expect), programs=str(packages)) == 0
    current = drive / "server-tools" / "current"
    files = contents(current)
    sums = files.pop("SHA256SUMS").decode("utf-8")
    assert files == {
        "FILLED": f"server-tools {FIRST[:12]}\n2027-01-15T08:00:00Z\n".encode(),
        "debs/fio_3.39_amd64.deb": b"\x00fio\xff",
        "debs/libaio1t64_0.3%3a1_amd64.deb": b"libaio",
        "expect.conf": EXPECT.encode(),
        "tools/README.md": "Für alle\n".encode(),
        "tools/server-setup": b"#!/bin/sh\necho setup\n",
        "tools/servertools/card.py": b"VERSION = 1\n"}
    assert sums == "".join(f"{hashlib.sha256(files[path]).hexdigest()}  {path}\n" for path in sorted(files))
    assert capfd.readouterr() == (said(
        f"server-tools {FIRST[:12]}: 3 files", "expected values: miao.conf", "2 Ubuntu packages",
        f"filled {current}: 7 files, read back as written"), "")
    assert git_calls(tmp_path) == [
        ["-C", str(tmp_path / "the checkout"), "rev-parse", "--verify", "HEAD^{commit}"],
        ["-C", str(tmp_path / "the checkout"), "status", "--porcelain"],
        ["-C", str(tmp_path / "the checkout"), "archive", "--format=tar", FIRST]]


def test_the_programs_stay_programs_and_the_rest_does_not_become_one(drive):
    assert fill(drive) == 0
    tools = drive / "server-tools" / "current" / "tools"
    assert (tools / "server-setup").stat().st_mode & 0o111
    assert not (tools / "README.md").stat().st_mode & 0o111


def test_what_was_not_given_is_said(drive, capfd):
    assert fill(drive) == 0
    current = drive / "server-tools" / "current"
    assert capfd.readouterr() == (said(
        f"server-tools {FIRST[:12]}: 3 files", NO_EXPECT, NO_PACKAGES, f"filled {current}: 4 files, read back as written"), "")
    assert sorted(path.name for path in current.iterdir()) == ["FILLED", "SHA256SUMS", "tools"]


def test_a_commit_named_is_the_one_read(drive, tmp_path):
    assert fill(drive, commit="v1") == 0
    assert git_calls(tmp_path)[0][-1] == "v1^{commit}"


def test_nothing_else_on_the_drive_is_touched(drive):
    assert fill(drive) == 0
    assert sorted(path.name for path in drive.iterdir()) == ["models", "server-tools"]
    assert contents(drive / "models") == {"m.bin": b"not ours"}
    assert [path.name for path in (drive / "server-tools").iterdir()] == ["current"]


def test_a_second_fill_keeps_the_first_copy_beside_it(drive, capfd, monkeypatch):
    assert fill(drive) == 0
    first = contents(drive / "server-tools" / "current")
    capfd.readouterr()
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", SECOND)
    assert fill(drive, now=LATER) == 0
    ours = drive / "server-tools"
    assert sorted(path.name for path in ours.iterdir()) == ["before-2027-01-15T090000Z", "current"]
    assert contents(ours / "before-2027-01-15T090000Z") == first
    assert (ours / "current" / "FILLED").read_text(encoding="utf-8") == f"server-tools {SECOND[:12]}\n2027-01-15T09:00:00Z\n"
    assert capfd.readouterr().out.endswith(said("the copy that was there is kept as before-2027-01-15T090000Z"))


def test_dry_run_reads_everything_and_writes_nothing(drive, expect, packages, capfd):
    assert fill(drive, expect=str(expect), programs=str(packages), dry_run=True) == 0
    assert capfd.readouterr() == (said(
        f"server-tools {FIRST[:12]}: 3 files", "expected values: miao.conf", "2 Ubuntu packages",
        f"--dry-run: would fill {drive / 'server-tools' / 'current'}; nothing was written"), "")
    assert not (drive / "server-tools").exists()


# What fill refuses: 242, and nothing written

def refused(capfd, drive, words, **given):
    assert fill(drive, **given) == 242
    assert capfd.readouterr() == ("", said(f"{words}; nothing was written"))
    assert not (drive / "server-tools").exists()


def test_a_drive_that_is_not_there_is_never_made(drive, tmp_path, capfd):
    gone = tmp_path / "unplugged"
    refused(capfd, gone, f"{gone} is not a folder: is the drive plugged in?")
    assert not gone.exists()


def test_changes_not_committed_are_refused(drive, tmp_path, capfd, monkeypatch):
    (tmp_path / "status").write_text(" M server-setup\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(tmp_path / "status"))
    refused(capfd, drive, f"{tmp_path / 'the checkout'} has changes not committed: commit them first")


@pytest.mark.parametrize("verb", ["rev-parse", "status", "archive"])
def test_a_git_that_fails_is_said(drive, capfd, monkeypatch, verb):
    monkeypatch.setenv("AFTER_TEST_GIT_FAIL", verb)
    refused(capfd, drive, f"git {verb} failed (exit 128): fatal: {verb} failed, for the test")


def test_an_archive_that_is_no_archive_is_refused(drive, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    refused(capfd, drive, "git's archive cannot be read")


def test_a_link_outside_the_tests_is_refused(drive, tree, capfd):
    (tree / "latest").symlink_to("server-setup")
    refused(capfd, drive, "latest is a link, which a drive may not hold")


def test_expected_values_that_cannot_be_read_are_refused(drive, tmp_path, capfd):
    refused(capfd, drive, f"{tmp_path / 'none.conf'} cannot be read: No such file or directory", expect=str(tmp_path / "none.conf"))


def test_expected_values_that_are_wrong_are_refused_before_the_day(drive, expect, capfd):
    expect.write_text("MEMORY=250G\nMEMORY=250G\n", encoding="utf-8")
    refused(capfd, drive, f"{expect}: line 2: MEMORY is there twice", expect=str(expect))


def test_expected_values_that_are_no_text_are_refused(drive, expect, capfd):
    expect.write_bytes(b"MEMORY=\xff\xfe")
    refused(capfd, drive, f"{expect} cannot be read: it is not text", expect=str(expect))


def test_a_folder_with_no_packages_is_refused(drive, packages, capfd):
    for package in packages.glob("[a-z]*.deb"):
        package.unlink()
    refused(capfd, drive, f"{packages} has no Ubuntu packages (.deb) in it", programs=str(packages))


# When the writing itself fails: 242, what was there as it was, and our unfinished folder gone

@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_drive_that_cannot_be_written_is_said(drive, capfd):
    drive.chmod(0o555)
    try:
        assert fill(drive) == 242
    finally:
        drive.chmod(0o755)
    assert capfd.readouterr().err == said(f"{drive / 'server-tools'} cannot be written: Permission denied; current is as it was")


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read anything")
def test_a_package_that_cannot_be_read_is_not_blamed_on_the_drive(drive, packages, capfd):
    package = packages / "fio_3.39_amd64.deb"
    package.chmod(0)
    assert fill(drive, programs=str(packages)) == 242
    assert capfd.readouterr().err == said(f"{package} cannot be read: Permission denied; current is as it was")
    assert list((drive / "server-tools").iterdir()) == []


def test_an_unfinished_folder_that_is_there_already_is_left_alone(drive, capfd):
    other = drive / "server-tools" / "filling-2027-01-15T080000Z"
    other.mkdir(parents=True)
    (other / "mark").write_text("another's", encoding="utf-8")
    assert fill(drive) == 242
    assert capfd.readouterr().err == said(f"{drive / 'server-tools'} cannot be written: File exists; current is as it was")
    assert contents(drive / "server-tools") == {"filling-2027-01-15T080000Z/mark": b"another's"}


def test_a_copy_that_does_not_read_back_is_not_made_current(drive, capfd, monkeypatch):
    assert fill(drive) == 0
    before = contents(drive)
    capfd.readouterr()
    monkeypatch.setattr(serverstick, "compare", lambda folder: ["changed: tools/README.md"])
    assert fill(drive, now=LATER) == 242
    assert capfd.readouterr().err == said("what was written does not read back as it should: changed: tools/README.md; current is as it was")
    assert contents(drive) == before
    assert [path.name for path in (drive / "server-tools").iterdir()] == ["current"]


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), OSError(errno.ENOSPC, "No space left on device")])
def test_a_stop_in_the_middle_leaves_nothing_behind(drive, capfd, monkeypatch, stop):
    assert fill(drive) == 0
    before = contents(drive)

    def stopped(folder):
        raise stop

    monkeypatch.setattr(serverstick, "compare", stopped)
    if isinstance(stop, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            fill(drive, now=LATER)
    else:
        assert fill(drive, now=LATER) == 242
        assert capfd.readouterr().err == said(f"{drive / 'server-tools'} cannot be written: No space left on device; current is as it was")
    assert contents(drive) == before
    assert [path.name for path in (drive / "server-tools").iterdir()] == ["current"]


def test_a_drive_that_spoils_a_file_is_caught(drive, packages, capfd, monkeypatch):
    """The sums are those of what was read, not of what the drive made of it."""
    real = os.fsync

    def spoil(fd):
        if os.fstat(fd).st_size == len(b"libaio"):
            os.write(fd, b"!")
        real(fd)

    monkeypatch.setattr(serverstick.os, "fsync", spoil)
    assert fill(drive, programs=str(packages)) == 242
    assert capfd.readouterr().err == said(
        "what was written does not read back as it should: changed: debs/libaio1t64_0.3%3a1_amd64.deb; current is as it was")
    assert list((drive / "server-tools").iterdir()) == []


def test_a_drive_that_takes_a_little_at_a_time_gets_it_all(drive, expect, packages, monkeypatch):
    real = os.write
    monkeypatch.setattr(serverstick.os, "write", lambda fd, data: real(fd, bytes(data)[:5]))
    assert fill(drive, expect=str(expect), programs=str(packages)) == 0
    current = drive / "server-tools" / "current"
    assert (current / "expect.conf").read_text(encoding="utf-8") == EXPECT
    assert (current / "debs" / "libaio1t64_0.3%3a1_amd64.deb").read_bytes() == b"libaio"
    assert (current / "tools" / "server-setup").read_bytes() == b"#!/bin/sh\necho setup\n"


# Checking

@pytest.fixture
def filled(drive, expect, packages, capfd):
    assert fill(drive, expect=str(expect), programs=str(packages)) == 0
    capfd.readouterr()
    return drive / "server-tools" / "current"


def test_check_passes_a_whole_copy_and_changes_nothing(drive, filled, capfd):
    before = contents(drive)
    assert serverstick.check(str(drive)) == 0
    assert capfd.readouterr() == (said(f"7 files as listed (server-tools {FIRST[:12]}, filled 2027-01-15T08:00:00Z)"), "")
    assert contents(drive) == before


def test_check_passes_over_what_macos_puts_beside_the_files(drive, filled, capfd):
    (filled / "._FILLED").write_bytes(b"x")
    (filled / "debs" / "._fio_3.39_amd64.deb").write_bytes(b"x")
    (filled / ".DS_Store").write_bytes(b"x")
    assert serverstick.check(str(drive)) == 0


def test_check_names_each_file_that_is_wrong(drive, filled, capfd):
    (filled / "tools" / "README.md").write_text("Fur alle\n", encoding="utf-8")
    (filled / "debs" / "fio_3.39_amd64.deb").unlink()
    (filled / "tools" / "extra.py").write_text("", encoding="utf-8")
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr() == ("", said(
        "missing: debs/fio_3.39_amd64.deb", "changed: tools/README.md", "not in the list: tools/extra.py", "NOT as listed: 3 files"))


def test_check_says_one_file_as_one(drive, filled, capfd):
    (filled / "expect.conf").write_bytes(b"")
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr().err == said("changed: expect.conf", "NOT as listed: 1 file")


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read anything")
def test_check_says_a_file_that_cannot_be_read(drive, filled, capfd):
    (filled / "expect.conf").chmod(0)
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr().err == said("cannot be read: expect.conf: Permission denied", "NOT as listed: 1 file")


def test_check_with_nothing_there_is_said(drive, capfd):
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr() == ("", said(
        f"{drive / 'server-tools' / 'current' / 'SHA256SUMS'} cannot be read: No such file or directory"))


@pytest.mark.parametrize("line", ["nonsense", "0" * 63 + "  FILLED", "0" * 64 + "  ../../models/m.bin", "0" * 64 + "  /etc/hosts"])
def test_a_list_that_is_damaged_is_said(drive, filled, capfd, line):
    with open(filled / "SHA256SUMS", "a", encoding="utf-8") as file:
        file.write(line + "\n")
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr() == ("", said(f"{filled / 'SHA256SUMS'}: line 8 is not a sum and a path of ours: the list is damaged"))


def test_a_list_that_is_no_text_is_said(drive, filled, capfd):
    (filled / "SHA256SUMS").write_bytes(b"\xff\xfe\x00")
    assert serverstick.check(str(drive)) == 243
    assert capfd.readouterr() == ("", said(f"{filled / 'SHA256SUMS'} cannot be read: it is not text"))
