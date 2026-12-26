"""Tier 2: work-backup, part 1 (Settled 240; PLAN.md, "work-backup"): the settings, the projects' lists, and the look at the work disk, on folders of the test's own."""
import os

import pytest

from servertools import serverreadonly, workbackuplists
from servertools.serverreadonly import Failed

CONF = "# what is never copied\nNEVER=chat/data\nNEVER=cast/likeness\n\nALSO=card-queue/usage.log\n"
NEVER = ("chat/data", "cast/likeness")


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(serverreadonly, "ROOT", tmp_path)
    (tmp_path / "etc").mkdir()
    (tmp_path / "data/work").mkdir(parents=True)
    return tmp_path


def put(root, path, text="x\n"):
    file = root / "data/work" / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


# the settings

def test_the_settings_name_what_is_never_copied_and_what_is_besides(root):
    (root / "etc/work-backup.conf").write_text(CONF, encoding="utf-8")
    assert workbackuplists.read_settings() == (NEVER, ("card-queue/usage.log",))


def test_no_settings_file_is_refused_with_what_it_is_for(root):
    with pytest.raises(Failed) as failed:
        workbackuplists.read_settings()
    assert str(failed.value) == ("there is no /etc/work-backup.conf: it names what is never copied (NEVER=model-manager-tools/openwebui-data, say) and what is copied "
                                 "besides the projects' lists (ALSO=card-queue/usage.log, say)")


@pytest.mark.parametrize("text, words", [
    ("ALSO=card-queue\n", "/etc/work-backup.conf has no NEVER line: name at least one thing that is never copied"),
    ("NEVER=a/b\nnonsense\n", "/etc/work-backup.conf: line 2: not KEY=value: 'nonsense'"),
    ("NEVER=a/b\nNEVR=c\n", "/etc/work-backup.conf: line 2: 'NEVR' is no setting: the settings are NEVER and ALSO"),
    ("NEVER=/data/work/a\n", "/etc/work-backup.conf: line 1: NEVER: '/data/work/a' is not a path from /data/work, such as NAME/results"),
    ("NEVER=a/../b\n", "/etc/work-backup.conf: line 1: NEVER: 'a/../b' is not a path from /data/work, such as NAME/results"),
    ("NEVER=\n", "/etc/work-backup.conf: line 1: NEVER: '' is not a path from /data/work, such as NAME/results"),
    ("NEVER=a/b\nALSO=a/b/c\n", "/etc/work-backup.conf: line 2: ALSO: a/b/c is never copied: NEVER=a/b"),
    ("ALSO=a/b/c\nNEVER=a/b\n", "/etc/work-backup.conf: line 1: ALSO: a/b/c is never copied: NEVER=a/b"),
])
def test_a_wrong_line_of_the_settings_is_named(root, text, words):
    (root / "etc/work-backup.conf").write_text(text, encoding="utf-8")
    with pytest.raises(Failed) as failed:
        workbackuplists.read_settings()
    assert str(failed.value) == words


# a project's list

def test_a_list_gives_its_paths_from_the_work_folder():
    text = "# kept takes\ntakes\n\njobs/it's done é\ntakes/best/\n"
    assert workbackuplists.read_list(text, "film", NEVER) == ["film/takes", "film/jobs/it's done é", "film/takes/best"]


def test_a_list_of_comments_alone_names_nothing():
    assert workbackuplists.read_list("# nothing worth keeping\n", "film", NEVER) == []


@pytest.mark.parametrize("line, words", [
    ("/data/work/film/takes", "line 2: '/data/work/film/takes' is not a path inside the project's own folder, such as results"),
    ("../cast/library", "line 2: '../cast/library' is not a path inside the project's own folder, such as results"),
    ("takes/../../cast", "line 2: 'takes/../../cast' is not a path inside the project's own folder, such as results"),
    (".", "line 2: '.' is not a path inside the project's own folder, such as results"),
    ("releases/abc", "line 2: releases/abc: releases is never copied (nor are current, cache, envs and models)"),
    ("models", "line 2: models: models is never copied (nor are releases, current, cache and envs)"),
])
def test_a_wrong_line_of_a_list_is_named(line, words):
    with pytest.raises(Failed) as failed:
        workbackuplists.read_list(f"takes\n{line}\n", "film", NEVER)
    assert str(failed.value) == words


@pytest.mark.parametrize("line", ["likeness", "likeness/ana", "likeness/"])
def test_a_list_cannot_name_what_is_never_copied(line):
    with pytest.raises(Failed) as failed:
        workbackuplists.read_list(f"{line}\n", "cast", NEVER)
    assert str(failed.value) == f"line 1: {line.rstrip('/')}: never copied, by /etc/work-backup.conf (NEVER=cast/likeness)"


def test_a_name_that_only_begins_like_one_never_copied_is_taken():
    assert workbackuplists.read_list("likeness-tests\n", "cast", NEVER) == ["cast/likeness-tests"]


# the work disk

def test_the_projects_are_the_folders_with_a_current_release_and_their_lists_are_read(root):
    put(root, "film/releases/abc/backup.list", "takes\n")
    os.symlink("releases/abc", root / "data/work/film/current")
    put(root, "cast/releases/def/README.md")
    os.symlink("releases/def", root / "data/work/cast/current")
    put(root, "hf/model.bin")
    work = workbackuplists.Work()
    assert (work.projects(), work.others()) == (["cast", "film"], ["hf"])
    assert (work.list_of("film"), work.list_of("cast")) == ("takes\n", None)


@pytest.mark.parametrize("target", ["/etc", "../other", "releases/../../other", "releases"])
def test_a_current_that_is_no_release_of_the_project_is_refused(root, target):
    put(root, "other/backup.list", "takes\n")
    put(root, "film/releases/abc/backup.list", "takes\n")
    os.symlink(target, root / "data/work/film/current")
    with pytest.raises(Failed) as failed:
        workbackuplists.Work().list_of("film")
    assert str(failed.value) == f"its current points to {target}, which is no release of its own"


def test_a_list_that_is_a_link_or_not_text_is_refused(root):
    put(root, "film/releases/abc/x")
    os.symlink("releases/abc", root / "data/work/film/current")
    os.symlink("/etc/passwd", root / "data/work/film/releases/abc/backup.list")
    with pytest.raises(Failed, match="^its backup.list cannot be read: "):
        workbackuplists.Work().list_of("film")
    (root / "data/work/film/releases/abc/backup.list").unlink()
    (root / "data/work/film/releases/abc/backup.list").write_bytes(b"\xff\xfe")
    with pytest.raises(Failed) as failed:
        workbackuplists.Work().list_of("film")
    assert str(failed.value) == "its backup.list cannot be read: it is not text"


def look(paths, never=NEVER):
    return workbackuplists.Work().look(paths, never)


def test_a_look_gives_every_file_once_in_order_with_its_size_time_and_mode(root):
    file = put(root, "film/takes/b.mp4", "bb\n")
    put(root, "film/takes/a/é it's.txt", "a\n")
    os.utime(file, ns=(1, 1_700_000_000_123_456_789))
    file.chmod(0o640)
    found = look(["film/takes", "film/takes/b.mp4"])
    assert [item.path for item in found.items] == ["film/takes/a/é it's.txt", "film/takes/b.mp4"]
    assert found.items[1] == ("film/takes/b.mp4", 3, file.stat().st_mtime_ns, 0o640)
    assert (found.missing, found.links, found.barred, found.elsewhere, found.unread, found.special) == ([], [], [], [], [], [])


def test_a_path_that_is_not_there_is_said(root):
    put(root, "film/takes/a")
    found = look(["film/takes", "film/results", "nobody/x"])
    assert (found.missing, len(found.items)) == (["film/results", "nobody/x"], 1)


def test_links_are_never_followed_wherever_they_are(root):
    put(root, "secret/letter.txt")
    put(root, "film/takes/a")
    os.symlink(root / "data/work/secret", root / "data/work/film/takes/way")
    os.symlink("a", root / "data/work/film/takes/b")
    os.symlink("../secret", root / "data/work/film/out")
    found = look(["film/takes", "film/out", "film/out/letter.txt"])
    assert [item.path for item in found.items] == ["film/takes/a"]
    assert found.links == ["film/out", "film/out/letter.txt", "film/takes/b", "film/takes/way"]


def test_what_is_never_copied_is_left_out_inside_a_folder_that_is(root):
    put(root, "chat/data/words.db")
    put(root, "chat/notes.txt")
    put(root, "chat/database/x")
    found = look(["chat"])
    assert [item.path for item in found.items] == ["chat/database/x", "chat/notes.txt"]
    assert found.barred == ["chat/data"]


def test_a_folder_of_another_disk_is_not_entered(root, monkeypatch):
    put(root, "film/takes/a")
    put(root, "film/takes/mounted/private.txt")
    there = (root / "data/work/film/takes/mounted").stat().st_ino
    monkeypatch.setattr(workbackuplists, "disk_of", lambda facts: 99 if facts.st_ino == there else 1)
    found = look(["film/takes", "film/takes/mounted/private.txt"])
    assert [item.path for item in found.items] == ["film/takes/a"]
    assert found.elsewhere == ["film/takes/mounted", "film/takes/mounted/private.txt"]


def test_a_special_file_is_left_out(root):
    put(root, "film/takes/a")
    os.mkfifo(root / "data/work/film/takes/pipe")
    found = look(["film/takes"])
    assert (len(found.items), found.special) == (1, ["film/takes/pipe"])


def test_a_folder_that_cannot_be_read_is_said_and_the_rest_is_looked_at(root):
    put(root, "film/takes/a")
    shut = put(root, "film/takes/shut/b").parent
    shut.chmod(0)
    try:
        found = look(["film/takes"])
    finally:
        shut.chmod(0o755)
    assert ([item.path for item in found.items], found.unread) == (["film/takes/a"], [("film/takes/shut", "Permission denied")])


def test_a_file_is_opened_from_the_first_opening_even_if_another_disk_is_mounted_over_it_later(root):
    put(root, "film/takes/a", "ordinary\n")
    work = workbackuplists.Work()
    (root / "data/work").rename(root / "data/below")            # as a mount over /data/work hides what was there
    put(root, "film/takes/a", "private\n")
    with os.fdopen(work.open("film/takes/a")) as file:
        assert file.read() == "ordinary\n"


def test_opening_a_file_never_goes_through_a_link(root):
    put(root, "secret/a")
    os.symlink("../secret", root / "data/work/way")
    (root / "data/work/film").mkdir()
    os.symlink("../secret/a", root / "data/work/film/a")
    work = workbackuplists.Work()
    for path in ("way/a", "film/a"):
        with pytest.raises(OSError):
            work.open(path)


def test_a_never_that_is_not_there_is_told(root):
    put(root, "cast/likeness/a")
    assert workbackuplists.Work().absent(NEVER) == ["chat/data"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_that_runs_as_its_owner_is_copied_without_that(root):
    """Finding 13 of the table of what runs as root: the copy is root's, so an account's own 4755 file would be root's 4755 on the drive, with the account's content, and root's again once somebody restored it as root."""
    for name, mode in (("film/user", 0o4755), ("film/group", 0o2755), ("film/sticky", 0o1644)):
        put(root, name).chmod(mode)
    assert {item.path: oct(item.mode) for item in look(["film"]).items} == {"film/user": "0o755", "film/group": "0o755", "film/sticky": "0o644"}
