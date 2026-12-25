"""Tier 2: cleanroom open looks whether the folders named with EMPTY= in /etc/cleanroom.conf hold anything on the machine's own disk (gardener's Request 33; PLAN.md, Settled 259): the overlay
would show it in the private session, and a write would copy it onto the drive. Looked at with the other checks, and again once /data/work is read-only, before the overlay is mounted."""
import errno
import os

import pytest
from test_cleanroom_checks import WELL, box, everything, look, refused  # noqa: F401
from test_cleanroom_open import OPENING, calls, cleanroom, not_opened, ready  # noqa: F401

from servertools import cleanroomsteps

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")
PRIVATE = "/data/work/model-manager-tools/run/private"
OTHER = "/data/work/other/private"
CONF = "CARD=/data/work/card-queue\n"
RIGHT = "ok: folders that must be empty: empty, or not there (expected empty, or not there)"


def wrong(words):
    return f"folders that must be empty: {words} (expected empty, or not there)"


@pytest.fixture
def named(box):  # noqa: F811
    """A machine whose settings name the private page's folder, which is not there."""
    box.write("etc/cleanroom.conf", f"{CONF}EMPTY={PRIVATE}\n")
    return box


def folder(machine, path=PRIVATE):
    found = machine.root / path.lstrip("/")
    found.mkdir(parents=True, exist_ok=True)
    return found


# Right

@waiting
@pytest.mark.parametrize("there", [False, True])
def test_a_folder_that_is_empty_or_not_there_is_right(named, capfd, there):
    if there:
        folder(named)
    before = everything(named)
    assert look(capfd) == (0, [*WELL, RIGHT, "open c07 passed: 10 ok, 0 to note", "--dry-run: nothing was changed"])
    assert everything(named) == before


def test_with_no_such_line_nothing_is_said_of_it(box, capfd):  # noqa: F811      # a control: passes before the code, and must keep passing
    box.write("etc/cleanroom.conf", CONF)
    assert not any("must be empty" in line for line in look(capfd)[1])


# Wrong, and no name in the folder is said

@waiting
@pytest.mark.parametrize("name", ["anna-smith.txt", ".anna-smith"])
def test_a_folder_that_holds_a_file_is_refused_and_the_file_is_not_named(named, capfd, name):
    (folder(named) / name).write_text("words\n", encoding="utf-8")
    left, lines = look(capfd)
    assert (left, [line for line in lines if line.startswith("NOT OK")]) == (3, [f"NOT OK: {wrong(f'{PRIVATE} holds something')}"])
    assert not any("anna-smith" in line for line in lines)


@waiting
def test_a_folder_that_holds_only_an_empty_folder_is_refused(named, capfd):
    (folder(named) / "data").mkdir()
    assert f"NOT OK: {wrong(f'{PRIVATE} holds something')}" in look(capfd)[1]


@waiting
@pytest.mark.parametrize("target", ["/nowhere", "../empty"])
def test_a_link_in_its_place_is_refused(named, capfd, target):
    folder(named).rmdir()
    folder(named, "/data/work/model-manager-tools/empty")
    os.symlink(target, named.root / PRIVATE.lstrip("/"))
    assert f"NOT OK: {wrong(f'{PRIVATE} is a link')}" in look(capfd)[1]


@waiting
def test_a_file_in_its_place_is_refused(named, capfd):
    named.write(PRIVATE.lstrip("/"), "words\n")
    assert f"NOT OK: {wrong(f'{PRIVATE} is not a folder')}" in look(capfd)[1]


@waiting
def test_a_folder_that_cannot_be_read_is_not_taken_for_empty(named, capfd, monkeypatch):
    place, real = folder(named), os.scandir

    def scandir(path="."):
        if str(path) == str(place):
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real(path)
    monkeypatch.setattr("os.scandir", scandir)
    assert f"NOT OK: {wrong(f'{PRIVATE} cannot be read: Permission denied')}" in look(capfd)[1]


@waiting
def test_a_folder_whose_way_there_cannot_be_read_is_not_taken_for_one_that_is_not_there(named, capfd):
    named.write("data/work/model-manager-tools/run", "a file where a folder should be\n")
    assert f"NOT OK: {wrong(f'{PRIVATE} cannot be read: Not a directory')}" in look(capfd)[1]


@waiting
def test_each_folder_is_looked_at_and_each_wrong_one_named(named, capfd):
    named.write("etc/cleanroom.conf", f"EMPTY={PRIVATE}\n{CONF}EMPTY={OTHER}\nEMPTY=/data/work/right\n")
    for path in (PRIVATE, OTHER):
        (folder(named, path) / "a").mkdir()
    assert f"NOT OK: {wrong(f'{PRIVATE} holds something; {OTHER} holds something')}" in look(capfd)[1]


@waiting
@pytest.mark.parametrize("value", ["/home/ana", "/data/work", "/data/work/../../etc", "model-manager-tools/run/private", ""])
def test_a_line_that_names_no_folder_under_the_work_folder_is_refused(named, capfd, value):
    named.write("etc/cleanroom.conf", f"{CONF}EMPTY={value}\n")
    refused(capfd, f"/etc/cleanroom.conf: line 2: EMPTY: {value} is not a folder under /data/work", "open", "c07", "--dry-run")


# Opening for real

@pytest.fixture
def ready_named(ready):  # noqa: F811
    ready.write("etc/cleanroom.conf", f"{CONF}EMPTY={PRIVATE}\n")
    return ready


@waiting
def test_a_folder_that_holds_something_is_refused_before_the_passphrase(ready_named, capfd):
    (folder(ready_named) / "data").mkdir()
    assert cleanroom("open", "c07") == 3
    assert "nothing was changed" in capfd.readouterr().out and calls(ready_named) == []


@waiting
def test_a_folder_that_is_right_does_not_hinder(ready_named, capfd):
    assert cleanroom("open", "c07") == 0
    assert calls(ready_named) == OPENING


@waiting
def test_what_came_into_it_after_the_look_is_found_before_the_overlay_and_all_is_put_back(ready_named, capfd, monkeypatch):
    """The passphrase may take minutes: a program may write in the meantime. Once /data/work is read-only nothing more can."""
    make_work, place = cleanroomsteps.make_work, folder(ready_named)

    def late(how):
        if how == "ro":
            (place / "data").mkdir()
        make_work(how)
    monkeypatch.setattr(cleanroomsteps, "make_work", late)
    not_opened(ready_named, capfd, f"a folder that must be empty on the machine's own disk is not: {PRIVATE} holds something")
    assert not any("overlay" in call for call in calls(ready_named)) and calls(ready_named)[-1] == "cryptsetup close c07"
