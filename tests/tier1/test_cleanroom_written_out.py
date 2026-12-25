"""Tier 1: that all was written out to a private drive is known from the kernel's own answer to syncfs, not from a program's (gardener's reading of d83a309, S), and a file of a drive is kept whole or not at all."""
import ctypes
import os

import pytest

from servertools import cleanroomsteps

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


class Libc:
    """The C library, whose syncfs answers as it is told; it keeps which folder it was asked for."""

    def __init__(self, answer, number=0):
        self.answer, self.number, self.asked, self.fd = answer, number, [], None

    def syncfs(self, fd):
        self.asked.append(os.fstat(fd).st_ino)
        self.fd = fd
        ctypes.set_errno(self.number)
        return self.answer


@pytest.fixture
def libc(monkeypatch):
    def put(answer, number=0):
        found = Libc(answer, number)
        monkeypatch.setattr(cleanroomsteps, "c_library", lambda: found)
        return found
    return put


def is_closed(fd):
    """Whether a file number is closed again: one left open would keep the drive from being unmounted."""
    try:
        os.fstat(fd)
    except OSError:
        return True
    return False


@waiting
def test_the_kernel_is_asked_for_the_filesystem_at_this_place(tmp_path, libc):
    asked = libc(0)
    cleanroomsteps.syncfs(tmp_path)
    assert asked.asked == [tmp_path.stat().st_ino] and is_closed(asked.fd)


@waiting
def test_what_the_kernel_says_did_not_get_there_is_an_error(tmp_path, libc):
    asked = libc(-1, 5)
    with pytest.raises(OSError) as failed:
        cleanroomsteps.syncfs(tmp_path)
    assert (failed.value.errno, failed.value.strerror) == (5, "Input/output error") and is_closed(asked.fd)


@waiting
def test_a_file_is_on_the_drive_itself_before_it_has_its_name(tmp_path, monkeypatch):
    (tmp_path / "log").mkdir()
    new, path = tmp_path / "log/pair.new", tmp_path / "pair"
    done, replace = [], os.replace

    def fsync(fd):
        done.append("the folder" if os.fstat(fd).st_ino == tmp_path.stat().st_ino else ("the new file", new.read_text(encoding="utf-8")))
    monkeypatch.setattr("os.fsync", fsync)
    monkeypatch.setattr("os.replace", lambda a, b: (done.append("named"), replace(a, b)))
    cleanroomsteps.keep_whole(path, "words\n", new)
    assert done == [("the new file", "words\n"), "named", "the folder"]
    assert path.read_text(encoding="utf-8") == "words\n" and not new.exists()
