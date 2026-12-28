"""Tier 2: card install-release's work (qiang's Request 14, Settled 160; PLAN.md, "The design for the build"): a release file is checked,
unpacked beside the others in PROJECTS/NAME/releases/ID, and PROJECTS/NAME/current is switched to it by one rename; the old release
is kept; the same release again does nothing; an older one is refused unless asked for; `go_back` switches to the release installed
before the current one. Real folders under the test's own folder; nothing else is touched. The files are made by serverrelease."""
import io
import os
import tarfile

import pytest

from servertools import releaseinstall, serverrelease, typed
from servertools.cardbase import CardError

NAME = "film-director"
A, B, C = "a" * 12, "b" * 12, "c" * 12
T1, T2, T3 = "2026-12-19T08:00:00Z", "2026-12-19T09:00:00Z", "2026-12-19T10:00:00Z"
NOW1, NOW2, NOW3 = "2026-12-19T11:00:00Z", "2026-12-19T12:00:00Z", "2026-12-19T13:00:00Z"
TREE = [("run", "file", b"#!/bin/sh\necho run\n", 0o755), ("film", "dir", None, 0o775), ("film/main.py", "file", b"X = 1\n", 0o664),
        ("film/alias.py", "symlink", "main.py", 0o777)]


def make_tar(members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, kind, payload, mode in members:
            info = tarfile.TarInfo(name)
            info.mode = mode
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = payload
                tar.addfile(info)
            else:
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
    return out.getvalue()


def release(id_=A, made=T1, project=NAME, tree=TREE):
    """A release file whose commit begins with id_."""
    return serverrelease.make_release(project, id_, id_ + "0" * 28, made, make_tar(tree))


@pytest.fixture
def projects(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


def current(projects):
    link = projects / NAME / "current"
    return os.readlink(link) if link.is_symlink() else None


def snapshot(folder):
    """Every file's bytes and mode, every link's target and every folder, by relative path."""
    found = {}
    for root, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = os.path.join(root, name)
            key = os.path.relpath(path, folder)
            if os.path.islink(path):
                found[key] = ("link", os.readlink(path))
            elif os.path.isdir(path):
                found[key] = "dir"
            else:
                with open(path, "rb") as handle:
                    found[key] = (handle.read(), os.stat(path).st_mode & 0o777)
    return found


def put(projects, data, when=NOW1, **flags):
    return releaseinstall.install_release(data, projects, when, **flags)


def refusal(projects, data, code=132, **flags):
    with pytest.raises(CardError) as caught:
        put(projects, data, **flags)
    assert caught.value.code == code
    return caught.value.message


def test_a_first_release_is_unpacked_and_current_points_at_it(projects, capsys):
    assert put(projects, release()) == 0
    folder = projects / NAME / "releases" / A
    assert (folder / "run").read_bytes() == b"#!/bin/sh\necho run\n"
    assert (folder / "film" / "main.py").read_bytes() == b"X = 1\n"
    assert os.readlink(folder / "film" / "alias.py") == "main.py"
    assert current(projects) == f"releases/{A}"
    assert capsys.readouterr().out == (
        f"card: installed {NAME} {A} (made {T1}): {projects}/{NAME}/current now points to releases/{A} (it pointed nowhere).\n")


def test_installed_names_the_project_the_release_the_time_and_when_it_was_made(projects):
    put(projects, release())
    assert (projects / NAME / "releases" / A / "INSTALLED").read_text(encoding="utf-8") == f"{NAME} {A}\n{NOW1}\nmade: {T1}\n"


def test_files_keep_their_execute_bits_and_lose_write_for_group_and_others(projects):
    put(projects, release())
    folder = projects / NAME / "releases" / A
    assert (folder / "run").stat().st_mode & 0o777 == 0o755
    assert (folder / "film" / "main.py").stat().st_mode & 0o777 == 0o644
    assert (folder / "film").stat().st_mode & 0o777 == 0o755


def test_a_newer_release_is_switched_to_and_the_old_one_is_kept_whole(projects, capsys):
    put(projects, release(A, T1))
    old = snapshot(projects / NAME / "releases" / A)
    capsys.readouterr()
    assert put(projects, release(B, T2), NOW2) == 0
    assert current(projects) == f"releases/{B}"
    assert snapshot(projects / NAME / "releases" / A) == old
    assert capsys.readouterr().out == (
        f"card: installed {NAME} {B} (made {T2}): {projects}/{NAME}/current now points to releases/{B} "
        f"(it pointed to releases/{A}).\n")


def test_the_same_release_again_changes_nothing_and_says_so(projects, capsys):
    put(projects, release())
    before = snapshot(projects)
    capsys.readouterr()
    assert put(projects, release(), NOW2) == 0
    assert snapshot(projects) == before
    assert capsys.readouterr().out == f"card: nothing to do: {NAME} {A} is the current release already.\n"


def test_an_older_release_is_refused_with_the_way_back_and_changes_nothing(projects):
    put(projects, release(B, T2))
    before = snapshot(projects)
    assert refusal(projects, release(A, T1), when=NOW2) == (
        f"card: install-release: {NAME} {A} (made {T1}) is older than the current release {B} (made {T2}): to go back to the "
        f"release installed before the current one use {typed.line('card', 'install-release', '--back', NAME)}; to install this one all the same, "
        "add --allow-older; nothing was changed")
    assert snapshot(projects) == before


def test_an_older_release_is_installed_when_asked_for_and_says_so_first(projects, capsys):
    put(projects, release(B, T2))
    capsys.readouterr()
    assert put(projects, release(A, T1), NOW2, allow_older=True) == 0
    assert current(projects) == f"releases/{A}"
    assert capsys.readouterr().out == (
        f"card: {NAME} {A} (made {T1}) is older than the current release {B} (made {T2}): installing it all the same, as asked.\n"
        f"card: installed {NAME} {A} (made {T1}): {projects}/{NAME}/current now points to releases/{A} "
        f"(it pointed to releases/{B}).\n")


def test_a_release_made_at_the_same_time_but_with_another_id_is_not_older(projects):
    put(projects, release(A, T1))
    assert put(projects, release(B, T1), NOW2) == 0
    assert current(projects) == f"releases/{B}"


def without_a_made_line(projects, installed):
    """The current release A as server-card install of before 28 December 2026 left it, or one that says nothing of its time."""
    folder = projects / NAME / "releases" / A
    folder.mkdir(parents=True)
    (folder / "INSTALLED").write_text(installed, encoding="utf-8")
    os.symlink(f"releases/{A}", projects / NAME / "current")


def test_a_current_release_that_says_no_time_is_never_a_reason_to_call_another_older(projects):
    without_a_made_line(projects, f"{NAME} {A}\n")
    assert put(projects, release(B, T1), NOW2) == 0
    assert current(projects) == f"releases/{B}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_release_made_before_a_current_one_was_installed_from_the_mac_is_older(projects):
    """It has no made line: the time of its install stands for it."""
    without_a_made_line(projects, f"{NAME} {A}\n{NOW1}\n")
    assert refusal(projects, release(B, T3), when=NOW2).startswith(
        f"card: install-release: {NAME} {B} (made {T3}) is older than the current release {A} (installed {NOW1}): to go back ")
    assert current(projects) == f"releases/{A}"


def test_one_made_after_a_current_one_was_installed_from_the_mac_goes_on(projects):
    without_a_made_line(projects, f"{NAME} {A}\n{T2}\n")
    assert put(projects, release(B, T3), NOW2) == 0
    assert current(projects) == f"releases/{B}"


def test_a_release_already_on_the_box_is_switched_to_without_being_unpacked_again(projects, capsys):
    put(projects, release(A, T1))
    put(projects, release(B, T2), NOW2)
    kept = snapshot(projects / NAME / "releases" / A)
    capsys.readouterr()
    assert put(projects, release(A, T1), NOW3, allow_older=True) == 0
    assert snapshot(projects / NAME / "releases" / A) == kept
    assert current(projects) == f"releases/{A}"
    assert capsys.readouterr().out.endswith(
        f"card: {NAME} {A} was on the box already: {projects}/{NAME}/current now points to releases/{A} (it pointed to releases/{B}).\n")


def test_dry_run_writes_nothing_and_says_what_it_would_do(projects, capsys):
    assert put(projects, release(), dry_run=True) == 0
    assert os.listdir(projects) == []
    assert capsys.readouterr().out == (
        f"card: would install {NAME} {A} (made {T1}) in {projects}/{NAME}/releases/{A} (current points nowhere); "
        "nothing was changed.\n")


def test_dry_run_names_where_current_points_now(projects, capsys):
    put(projects, release(A, T1))
    before = snapshot(projects)
    capsys.readouterr()
    assert put(projects, release(B, T2), NOW2, dry_run=True) == 0
    assert snapshot(projects) == before
    assert capsys.readouterr().out == (
        f"card: would install {NAME} {B} (made {T2}) in {projects}/{NAME}/releases/{B} (current points to releases/{A}); "
        "nothing was changed.\n")


def test_a_file_cut_short_is_refused_and_nothing_is_made(projects):
    data = release()
    assert "cut short or damaged; nothing was changed" in refusal(projects, data[:-20])
    assert os.listdir(projects) == []


def test_a_file_that_is_not_a_release_is_refused_with_the_words_of_the_check(projects):
    assert refusal(projects, b"hello") == (
        "card: install-release: not a release file: the header is not followed by a blank line; nothing was changed")


def test_a_damaged_file_leaves_the_current_release_as_it_was(projects):
    put(projects, release(A, T1))
    before = snapshot(projects)
    data = bytearray(release(B, T2))
    data[-100] ^= 1
    assert "damaged; nothing was changed" in refusal(projects, bytes(data), when=NOW2)
    assert snapshot(projects) == before


def test_a_projects_folder_that_is_not_there_is_refused(tmp_path):
    missing = tmp_path / "nothing-here"
    assert refusal(missing, release()) == (
        f"card: install-release: {missing} is not a folder: give --projects with the folder that holds the projects; "
        "nothing was changed")
    assert not missing.exists()


def test_a_cut_off_in_the_unpack_leaves_no_release_and_current_as_it_was(projects, monkeypatch):
    put(projects, release(A, T1))
    before = snapshot(projects)

    def broken(*args, **kwargs):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "symlink", broken)
    assert refusal(projects, release(B, T2), code=133, when=NOW2) == (
        f"card: install-release: the release could not be put in {projects}/{NAME}/releases/{B}: No space left on device; "
        "current was not changed")
    monkeypatch.undo()
    assert snapshot(projects) == before


def test_a_failure_of_the_switch_leaves_current_pointing_at_the_old_release(projects, monkeypatch):
    put(projects, release(A, T1))

    def broken(*args, **kwargs):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(os, "replace", broken)
    assert refusal(projects, release(B, T2), code=133, when=NOW2) == (
        f"card: install-release: current could not be switched: Input/output error; it still points to releases/{A}")
    monkeypatch.undo()
    assert current(projects) == f"releases/{A}"
    assert (projects / NAME / "releases" / A / "run").is_file()


def test_a_partial_release_left_by_a_stick_pulled_out_is_cleared_and_the_install_goes_on(projects):
    left = projects / NAME / "releases" / f"{A}.partial"
    left.mkdir(parents=True)
    (left / "half").write_bytes(b"cut off")
    assert put(projects, release(A, T1)) == 0
    assert not left.exists()
    assert (projects / NAME / "releases" / A / "run").is_file()


def test_nothing_is_written_outside_the_project_folder(projects):
    put(projects, release())
    assert os.listdir(projects) == [NAME]
    assert sorted(os.listdir(projects / NAME)) == ["current", "releases"]


def test_go_back_switches_to_the_release_installed_before_the_current_one(projects, capsys):
    put(projects, release(A, T1), NOW1)
    put(projects, release(B, T2), NOW2)
    capsys.readouterr()
    assert releaseinstall.go_back(NAME, projects) == 0
    assert current(projects) == f"releases/{A}"
    assert capsys.readouterr().out == (
        f"card: went back: {projects}/{NAME}/current now points to releases/{A} ({NAME} {A}, installed {NOW1}; "
        f"it pointed to releases/{B}).\n")
    assert (projects / NAME / "releases" / B / "run").is_file()


def test_go_back_goes_one_release_at_a_time_down_the_installed_times(projects):
    for id_, made, when in ((A, T1, NOW1), (B, T2, NOW2), (C, T3, NOW3)):
        put(projects, release(id_, made), when)
    releaseinstall.go_back(NAME, projects)
    assert current(projects) == f"releases/{B}"
    releaseinstall.go_back(NAME, projects)
    assert current(projects) == f"releases/{A}"


def test_go_back_with_one_release_says_so_and_changes_nothing(projects):
    put(projects, release())
    before = snapshot(projects)
    with pytest.raises(CardError) as caught:
        releaseinstall.go_back(NAME, projects)
    assert (caught.value.message, caught.value.code) == (
        f"card: install-release: {NAME} has no release before the current one ({A}): nothing was changed", 132)
    assert snapshot(projects) == before


def test_go_back_with_no_current_release_says_so(projects):
    with pytest.raises(CardError) as caught:
        releaseinstall.go_back(NAME, projects)
    assert (caught.value.message, caught.value.code) == (
        f"card: install-release: {NAME} has no current release: nothing to go back from; nothing was changed", 132)


def test_go_back_dry_run_changes_nothing(projects, capsys):
    put(projects, release(A, T1), NOW1)
    put(projects, release(B, T2), NOW2)
    before = snapshot(projects)
    capsys.readouterr()
    assert releaseinstall.go_back(NAME, projects, dry_run=True) == 0
    assert snapshot(projects) == before
    assert capsys.readouterr().out == (
        f"card: would go back: {projects}/{NAME}/current to releases/{A} ({NAME} {A}, installed {NOW1}; "
        f"it points to releases/{B}); nothing was changed.\n")


def test_go_back_ignores_folders_that_are_no_release(projects):
    put(projects, release(A, T1), NOW1)
    put(projects, release(B, T2), NOW2)
    (projects / NAME / "releases" / "junk").mkdir()
    (projects / NAME / "releases" / f"{C}.partial").mkdir()
    releaseinstall.go_back(NAME, projects)
    assert current(projects) == f"releases/{A}"


def test_go_back_refuses_a_name_that_is_not_a_project_name(projects):
    with pytest.raises(CardError) as caught:
        releaseinstall.go_back("../x", projects)
    assert (caught.value.message, caught.value.code) == (
        "card: install-release: '../x' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit", 2)


def test_dry_run_of_a_release_already_on_the_box_says_it_would_only_switch(projects, capsys):
    put(projects, release(A, T1), NOW1)
    put(projects, release(B, T2), NOW2)
    before = snapshot(projects)
    capsys.readouterr()
    assert put(projects, release(A, T1), NOW3, dry_run=True, allow_older=True) == 0
    assert snapshot(projects) == before
    assert capsys.readouterr().out.endswith(
        f"card: would switch {projects}/{NAME}/current to releases/{A} ({NAME} {A} is on the box already); nothing was changed.\n")
