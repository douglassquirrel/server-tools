"""Tier 1: cleanroom's look at the drive's layer (qiang's question of 20 December 2026): the files and folders the layer holds only part of (an owner or rights changed, a folder renamed), and what the machine has done to them since."""
import importlib
import os
import stat

import pytest

OLD, NEW = 1_700_000_000_000_000_000, 1_700_000_900_000_000_000    # times in nanoseconds


def layer():
    return importlib.import_module("servertools.cleanroomlayer")


class Tree:
    """An upper layer and the machine's own disk below it, in a folder, with the extended attributes the overlay would have put on the layer's entries."""

    def __init__(self, tmp_path, monkeypatch):
        self.upper, self.lower = tmp_path / "upper", tmp_path / "lower"
        self.upper.mkdir()
        self.lower.mkdir()
        self.attrs = {}
        monkeypatch.setattr("os.getxattr", lambda path, name, follow_symlinks=True: self._attr(path, name), raising=False)
        monkeypatch.setattr("servertools.cleanroomlayer.is_whiteout", lambda path: str(path) in self.whiteouts, raising=False)
        self.whiteouts = set()

    def _attr(self, path, name):
        try:
            return self.attrs[(str(path), name)]
        except KeyError:
            raise OSError(61, "No data available") from None

    def file(self, where, rel, size=10, mtime=OLD):
        path = where / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)
        os.utime(path, ns=(mtime, mtime))
        return path

    def folder(self, where, rel, mtime=OLD):
        path = where / rel
        path.mkdir(parents=True, exist_ok=True)
        os.utime(path, ns=(mtime, mtime))
        return path

    def metacopy(self, rel, size=10, mtime=OLD, redirect=None):
        path = self.file(self.upper, rel, size, mtime)
        self.attrs[(str(path), "trusted.overlay.metacopy")] = b"\x00\x04\x00\x00"
        if redirect is not None:
            self.attrs[(str(path), "trusted.overlay.redirect")] = redirect.encode()
        return path

    def redirected(self, rel, redirect, mtime=NEW):
        path = self.folder(self.upper, rel, mtime)
        self.attrs[(str(path), "trusted.overlay.redirect")] = redirect.encode()
        return path

    def whiteout(self, rel, mtime):
        path = self.file(self.upper, rel, 0, mtime)
        self.whiteouts.add(str(path))
        return path

    def look(self):
        return layer().look(self.upper, self.lower)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    return Tree(tmp_path, monkeypatch)


# Files that hold only the machine's data

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_machine_has_not_touched_since_is_not_named(tree):
    tree.metacopy("proj/big.bin", size=60, mtime=OLD)
    tree.file(tree.lower, "proj/big.bin", size=60, mtime=OLD)
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_machine_has_replaced_by_one_of_another_size_is_named(tree):
    tree.metacopy("proj/big.bin", size=60, mtime=OLD)
    tree.file(tree.lower, "proj/big.bin", size=70, mtime=NEW)
    assert tree.look() == [("proj/big.bin", "file", "changed")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_machine_has_replaced_by_one_of_the_same_size_is_named_too(tree):
    tree.metacopy("big.bin", size=60, mtime=OLD)
    tree.file(tree.lower, "big.bin", size=60, mtime=NEW)
    assert tree.look() == [("big.bin", "file", "changed")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_machine_has_deleted_is_named_as_gone(tree):
    tree.metacopy("big.bin")
    assert tree.look() == [("big.bin", "file", "gone")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_session_wrote_is_never_named_whatever_the_machine_did(tree):
    tree.file(tree.upper, "copied.txt", size=18, mtime=NEW)                 # no metacopy mark: the layer holds all of it
    tree.file(tree.lower, "copied.txt", size=30, mtime=NEW + 5)
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_the_session_renamed_is_looked_for_where_it_came_from(tree):
    tree.metacopy("new-name.bin", redirect="/old/place.bin")
    tree.file(tree.lower, "old/place.bin")
    assert tree.look() == []
    (tree.lower / "old/place.bin").unlink()
    assert tree.look() == [("new-name.bin", "file", "gone")]


# Folders the session renamed

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_the_machine_has_removed_is_named_as_gone(tree):
    tree.redirected("dirB-moved", "/dirB")
    assert tree.look() == [("dirB-moved", "folder", "gone")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_the_machine_has_changed_since_the_rename_is_named(tree):
    tree.redirected("dirC-moved", "/dirC")
    tree.whiteout("dirC", mtime=NEW)                      # the session's deletion mark of the old name, made at the rename
    tree.folder(tree.lower, "dirC", mtime=NEW + 10)       # the machine made or changed it after that
    assert tree.look() == [("dirC-moved", "folder", "changed")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_the_machine_has_not_changed_since_the_rename_is_not_named(tree):
    tree.redirected("dirA-moved", "/dirA")
    tree.whiteout("dirA", mtime=NEW)
    tree.folder(tree.lower, "dirA", mtime=OLD)
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_renamed_folder_with_no_deletion_mark_to_compare_with_is_named_only_when_gone(tree):
    tree.redirected("moved", "/place")
    tree.folder(tree.lower, "place", mtime=NEW + 10)
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_inside_a_renamed_folder_is_looked_for_inside_the_folder_it_came_from(tree):
    tree.redirected("dirA-moved", "/dirA")
    tree.metacopy("dirA-moved/f.bin", size=5, mtime=OLD)
    tree.file(tree.lower, "dirA/f.bin", size=5, mtime=OLD)
    assert tree.look() == []
    (tree.lower / "dirA/f.bin").unlink()
    assert tree.look() == [("dirA-moved/f.bin", "file", "gone")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_redirect_that_is_not_from_the_top_is_taken_from_the_folder_it_lies_in(tree):
    tree.folder(tree.upper, "proj")
    tree.redirected("proj/new", "old")                    # no leading slash: next to the layer's own folder, in the machine's proj
    tree.folder(tree.lower, "proj/old")
    assert tree.look() == []
    (tree.lower / "proj/old").rmdir()
    assert tree.look() == [("proj/new", "folder", "gone")]


# Where the look does nothing

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_machine_that_cannot_read_such_attributes_names_nothing(tree, monkeypatch):
    tree.metacopy("big.bin")
    monkeypatch.delattr("os.getxattr")
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_empty_layer_names_nothing(tree):
    assert tree.look() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_cannot_be_read_is_passed_over(tree):
    tree.metacopy("ok/big.bin")
    locked = tree.folder(tree.upper, "locked")
    locked.chmod(0)
    try:
        assert tree.look() == [("ok/big.bin", "file", "gone")]
    finally:
        locked.chmod(stat.S_IRWXU)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_names_come_in_order(tree):
    tree.metacopy("b.bin")
    tree.metacopy("a/z.bin")
    tree.redirected("c-moved", "/c")
    assert [name for name, _, _ in tree.look()] == ["a/z.bin", "b.bin", "c-moved"]


# What is said

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_named_says_nothing(tree):
    assert layer().sayings([]) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_kind_of_change_is_said_in_plain_words_with_the_path_on_the_machine(tree):
    said = layer().sayings([("proj/a.bin", "file", "gone"), ("proj/b.bin", "file", "changed"), ("c-moved", "folder", "gone"), ("d-moved", "folder", "changed")])
    assert said[0] == "4 of the drive's entries hold only part of a file or folder of the machine, and the machine has changed it since the last session:"
    assert said[1:] == [
        "  /data/work/proj/a.bin: the machine has deleted it: opening it will give an I/O error",
        "  /data/work/proj/b.bin: the machine has replaced it: its size may show wrong",
        "  /data/work/c-moved: the machine has removed the folder it was renamed from: it shows empty",
        "  /data/work/d-moved: the machine has changed the folder it was renamed from: the old name stays hidden in this session",
    ]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_entry_is_said_in_the_singular_and_a_long_list_is_cut(tree):
    assert layer().sayings([("a.bin", "file", "gone")])[0].startswith("1 of the drive's entries holds only part of a file or folder of the machine, and the machine has changed it since")
    long = layer().sayings([(f"f{n:02d}.bin", "file", "gone") for n in range(25)])
    assert len(long) == 1 + 20 + 1 and long[-1] == "  and 5 more"
