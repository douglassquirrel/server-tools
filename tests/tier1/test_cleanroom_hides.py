"""Tier 1: what of the machine's a private drive hides while it is open (model-manager-tools' find of 25 December 2026; PLAN.md, Settled 261): a project's newer release behind the drive's own `current`, and a whole
folder behind one that was first made while the drive was open (the overlay marks it opaque)."""
import importlib
import os

import pytest
from test_cleanroom_layer import Tree

CARD = "/data/work/card-queue"


@pytest.fixture
def tree(tmp_path, monkeypatch):
    return Tree(tmp_path, monkeypatch)


def said(tree):
    return importlib.import_module("servertools.cleanroomlayer").hidden(tree.upper, tree.lower, CARD)


def release(tree, where, project, name):
    tree.folder(where, f"{project}/releases/{name}")
    os.symlink(f"releases/{name}", where / project / "current")


def opaque(tree, rel):
    tree.attrs[(str(tree.folder(tree.upper, rel)), "trusted.overlay.opaque")] = b"y"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_of_the_drive_that_hides_another_of_the_machine_is_named(tree):
    release(tree, tree.upper, "model-manager-tools", "eecf17ef0411")
    release(tree, tree.lower, "model-manager-tools", "d2ac4a5e5cd7")
    assert said(tree) == ["model-manager-tools: this drive has its own release eecf17ef0411, which hides the machine's d2ac4a5e5cd7"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_same_release_on_both_hides_nothing(tree):
    release(tree, tree.upper, "film", "eecf17ef0411")
    release(tree, tree.lower, "film", "eecf17ef0411")
    assert said(tree) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_project_that_only_the_drive_or_only_the_machine_has_hides_nothing(tree):
    release(tree, tree.upper, "film", "eecf17ef0411")
    release(tree, tree.lower, "cast", "d2ac4a5e5cd7")
    assert said(tree) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_hides_a_whole_folder_of_the_machine_is_named(tree):
    opaque(tree, "film/takes")
    tree.folder(tree.lower, "film/takes")
    assert said(tree) == ["1 folder of the drive hides the machine's whole folder of the same name:", "  /data/work/film/takes"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_two_folders_and_what_lies_in_one_that_hides_is_not_named_again(tree):
    for rel in ("a", "a/b", "c"):
        opaque(tree, rel)
        tree.folder(tree.lower, rel)
    assert said(tree) == ["2 folders of the drive hide the machine's whole folders of the same names:", "  /data/work/a", "  /data/work/c"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_marked_so_that_the_machine_does_not_have_hides_nothing(tree):
    opaque(tree, "watch-logs")
    tree.file(tree.lower, "watch-logs-of-old")
    assert said(tree) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_of_the_drive_without_the_mark_hides_nothing(tree):
    tree.folder(tree.upper, "film")
    tree.file(tree.lower, "film/a.txt")
    assert said(tree) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cards_own_folder_is_hidden_on_purpose_and_not_named(tree):
    opaque(tree, "card-queue")
    tree.folder(tree.lower, "card-queue")
    assert said(tree) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_only_the_first_twenty_folders_are_named(tree):
    for number in range(23):
        opaque(tree, f"f{number:02}")
        tree.folder(tree.lower, f"f{number:02}")
    lines = said(tree)
    assert len(lines) == 22 and lines[0].startswith("23 folders ") and lines[-1] == "  and 3 more"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_release_and_the_folder_are_both_named_the_release_first(tree):
    release(tree, tree.upper, "film", "old")
    release(tree, tree.lower, "film", "new")
    opaque(tree, "film")
    assert said(tree) == ["film: this drive has its own release old, which hides the machine's new", "1 folder of the drive hides the machine's whole folder of the same name:", "  /data/work/film"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_empty_or_missing_layer_hides_nothing(tree):
    tree.upper.rmdir()
    assert said(tree) == []
