"""Tier 1: the pure pieces of a delta install (Miao task 88a; Request 23 from film-director-tools; PLAN.md, "server-card
install: send only the files that changed"): reading the manifest of the release now live, cutting the commit's archive
down to what changed, and the manifest's own script. Archives are made here, in memory, with tarfile."""
import hashlib
import io
import json
import os
import subprocess
import tarfile

import pytest

from servertools import servercarddelta

NAME = ".server-card-unchanged"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_tar(members):
    """members: (name, kind, data-or-target, mode); kind 'file', 'dir' or 'symlink'."""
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


def names(tar_bytes):
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        return [member.name for member in tar.getmembers()]


def content(tar_bytes, name):
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        return tar.extractfile(name).read()


BIG = b"B" * 1000
ARCHIVE = make_tar([
    ("card", "file", b"#!/bin/sh\necho card\n", 0o755),
    ("big.bin", "file", BIG, 0o644),
    ("servertools", "dir", None, 0o755),
    ("servertools/card.py", "file", b"VERSION = 2\n", 0o644),
    ("link", "symlink", "card", 0o777)])
SAME = {"card": [sha(b"#!/bin/sh\necho card\n"), 0o755], "big.bin": [sha(BIG), 0o644]}


# ---- parse_manifest

def manifest_text(current="releases/abc", project="server-tools", files=None):
    return json.dumps({"current": current, "project": project, "files": files if files is not None else SAME})


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_parse_manifest_reads_the_current_release_the_project_and_each_file():
    manifest = servercarddelta.parse_manifest(manifest_text())
    assert manifest == {"current": "releases/abc", "project": "server-tools",
                        "files": {"card": (sha(b"#!/bin/sh\necho card\n"), 0o755), "big.bin": (sha(BIG), 0o644)}}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_parse_manifest_of_a_server_with_no_release_has_no_current():
    manifest = servercarddelta.parse_manifest(manifest_text(current=None, project=None, files={}))
    assert manifest == {"current": None, "project": None, "files": {}}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("text", [
    "", "garbage", "[]", "{}", '{"current": 3, "project": null, "files": {}}',
    '{"current": null, "project": null}', '{"current": "x", "project": "p", "files": []}',
    '{"current": "x", "project": "p", "files": {"a": "no"}}',
    '{"current": "x", "project": "p", "files": {"a": ["abc", "644"]}}',
    '{"current": "x", "project": "p", "files": {"a": [1, 420]}}'])
def test_parse_manifest_is_none_for_text_that_is_not_a_manifest(text):
    assert servercarddelta.parse_manifest(text) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_parse_manifest_keeps_file_names_with_quotes_newlines_and_unicode():
    files = {"it's \"a\" $x `y`\nz.txt": [sha(b"1"), 0o644], "é ü.txt": [sha(b"2"), 0o755]}
    manifest = servercarddelta.parse_manifest(manifest_text(files=files))
    assert manifest["files"] == {"it's \"a\" $x `y`\nz.txt": (sha(b"1"), 0o644), "é ü.txt": (sha(b"2"), 0o755)}


# ---- plan_delta

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_leaves_out_the_files_that_are_the_same_and_sends_the_rest():
    delta = servercarddelta.plan_delta(ARCHIVE, {name: tuple(value) for name, value in SAME.items()})
    assert delta["unchanged"] == ["card", "big.bin"]
    assert delta["tar"] != ARCHIVE
    assert names(delta["tar"]) == ["servertools", "servertools/card.py", "link", NAME]
    assert content(delta["tar"], "servertools/card.py") == b"VERSION = 2\n"
    assert content(delta["tar"], NAME) == b"card\0big.bin\0"
    assert (delta["total_files"], delta["sent_files"]) == (3, 1)
    assert (delta["total_bytes"], delta["sent_bytes"]) == (len(b"#!/bin/sh\necho card\n") + 1000 + 12, 12)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_keeps_the_symlink_and_the_directory_as_they_were():
    delta = servercarddelta.plan_delta(ARCHIVE, {name: tuple(value) for name, value in SAME.items()})
    with tarfile.open(fileobj=io.BytesIO(delta["tar"])) as tar:
        link = tar.getmember("link")
        directory = tar.getmember("servertools")
        script = tar.getmember("servertools/card.py")
    assert (link.issym(), link.linkname, link.mode) == (True, "card", 0o777)
    assert (directory.isdir(), directory.mode) == (True, 0o755)
    assert script.mode == 0o644


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_sends_a_file_whose_mode_differs():
    files = {"card": (sha(b"#!/bin/sh\necho card\n"), 0o700), "big.bin": (sha(BIG), 0o644)}
    delta = servercarddelta.plan_delta(ARCHIVE, files)
    assert delta["unchanged"] == ["big.bin"]
    assert content(delta["tar"], "card") == b"#!/bin/sh\necho card\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_sends_a_file_whose_bytes_differ_and_one_the_server_has_not():
    files = {"card": (sha(b"something else"), 0o755)}
    delta = servercarddelta.plan_delta(ARCHIVE, files)
    assert delta["unchanged"] == []
    assert (delta["sent_files"], delta["total_files"]) == (3, 3)
    assert names(delta["tar"]) == ["card", "big.bin", "servertools", "servertools/card.py", "link", NAME]
    assert content(delta["tar"], NAME) == b""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_says_nothing_of_a_file_only_the_server_has():
    files = {**{name: tuple(value) for name, value in SAME.items()}, "gone.txt": (sha(b"x"), 0o644)}
    delta = servercarddelta.plan_delta(ARCHIVE, files)
    assert delta["unchanged"] == ["card", "big.bin"]
    assert "gone.txt" not in names(delta["tar"])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_of_everything_the_same_sends_no_file():
    files = {"card": (sha(b"#!/bin/sh\necho card\n"), 0o755), "big.bin": (sha(BIG), 0o644),
             "servertools/card.py": (sha(b"VERSION = 2\n"), 0o644)}
    delta = servercarddelta.plan_delta(ARCHIVE, files)
    assert (delta["sent_files"], delta["sent_bytes"]) == (0, 0)
    assert delta["unchanged"] == ["card", "big.bin", "servertools/card.py"]
    assert names(delta["tar"]) == ["servertools", "link", NAME]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_names_with_quotes_newlines_and_unicode_go_into_the_list_whole():
    odd = ["it's \"a\" $x `y`\nz.txt", "é ü.txt", "é x.txt", "-rf", "up.txt"]
    archive = make_tar([(name, "file", name.encode("utf-8"), 0o644) for name in odd])
    files = {name: (sha(name.encode("utf-8")), 0o644) for name in odd}
    delta = servercarddelta.plan_delta(archive, files)
    assert content(delta["tar"], NAME).decode("utf-8").split("\0")[:-1] == odd
    assert delta["sent_files"] == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_is_none_for_bytes_that_are_no_tar():
    assert servercarddelta.plan_delta(b"not a tar at all\n", dict(SAME)) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_plan_delta_is_none_when_the_archive_already_holds_the_list_name():
    archive = make_tar([(NAME, "file", b"x", 0o644), ("card", "file", b"c", 0o644)])
    assert servercarddelta.plan_delta(archive, {}) is None


# ---- the manifest's script, run here with the real python3 on an invented release

def release(tmp_path, project="server-tools", with_installed=True):
    base = tmp_path / "base it's $x"
    one = base / "releases" / "aaa"
    (one / "servertools").mkdir(parents=True)
    (one / "card").write_text("#!/bin/sh\n", encoding="utf-8")
    os.chmod(one / "card", 0o755)
    (one / "servertools" / "é ü.py").write_text("X = 1\n", encoding="utf-8")
    os.chmod(one / "servertools" / "é ü.py", 0o644)
    (one / "it's \"a\".txt").write_text("quote\n", encoding="utf-8")
    os.chmod(one / "it's \"a\".txt", 0o644)
    os.symlink("card", one / "link")
    if with_installed:
        (one / "INSTALLED").write_text(f"{project} aaa\n2026-12-15T10:00:00Z\n", encoding="utf-8")
    os.symlink("releases/aaa", base / "current")
    return base


def run_script(base):
    script = servercarddelta.manifest_script(str(base))
    return subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_manifest_script_lists_each_regular_file_of_the_current_release(tmp_path):
    base = release(tmp_path)
    done = run_script(base)
    assert (done.returncode, done.stderr) == (0, "")
    manifest = servercarddelta.parse_manifest(done.stdout)
    assert manifest["current"] == "releases/aaa"
    assert manifest["project"] == "server-tools"
    assert manifest["files"] == {
        "card": (sha(b"#!/bin/sh\n"), 0o755), "servertools/é ü.py": (sha(b"X = 1\n"), 0o644),
        "it's \"a\".txt": (sha(b"quote\n"), 0o644)}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_manifest_script_of_a_server_with_no_current_says_so(tmp_path):
    base = tmp_path / "empty base"
    base.mkdir()
    done = run_script(base)
    assert done.returncode == 0
    assert servercarddelta.parse_manifest(done.stdout) == {"current": None, "project": None, "files": {}}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_manifest_script_of_a_release_with_no_installed_file_names_no_project(tmp_path):
    base = release(tmp_path, with_installed=False)
    manifest = servercarddelta.parse_manifest(run_script(base).stdout)
    assert (manifest["current"], manifest["project"]) == ("releases/aaa", None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_manifest_script_names_the_project_another_claw_installed(tmp_path):
    base = release(tmp_path, project="bench-tools")
    assert servercarddelta.parse_manifest(run_script(base).stdout)["project"] == "bench-tools"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_manifest_script_holds_the_base_as_data_not_as_code(tmp_path):
    base = release(tmp_path)
    assert servercarddelta.parse_manifest(run_script(base).stdout)["current"] == "releases/aaa"


# ---- the delta install script, run here with the real sh, tar and python3 on an invented server folder

WHEN = "2026-12-15T11:00:00Z"


def server_with_release(tmp_path):
    base = tmp_path / "base it's $x"
    one = base / "releases" / "aaa"
    (one / "servertools").mkdir(parents=True)
    (one / "card").write_text("#!/bin/sh\n", encoding="utf-8")
    (one / "servertools" / "big.bin").write_bytes(BIG)
    (one / "INSTALLED").write_text("server-tools aaa\n2026-12-14T10:00:00Z\n", encoding="utf-8")
    os.symlink("releases/aaa", base / "current")
    return base


def run_install(base, tar_bytes, current="releases/aaa", id_="bbb"):
    script = servercarddelta.delta_install_script(str(base), id_, WHEN, "server-tools", current)
    return subprocess.run(["sh", "-c", script], input=tar_bytes, capture_output=True, check=False)


def delta_tar(listed, extra=()):
    members = [("servertools", "dir", None, 0o755), *extra,
               (NAME, "file", "".join(name + "\0" for name in listed).encode("utf-8"), 0o644)]
    return make_tar(members)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_delta_script_unpacks_the_new_files_links_the_listed_ones_and_switches_current(tmp_path):
    base = server_with_release(tmp_path)
    tar_bytes = delta_tar(["card", "servertools/big.bin"], [("servertools/card.py", "file", b"VERSION = 2\n", 0o644)])
    done = run_install(base, tar_bytes)
    assert (done.returncode, done.stdout.decode().strip()) == (0, "releases/aaa")
    old, new = base / "releases" / "aaa", base / "releases" / "bbb"
    assert (new / "servertools" / "card.py").read_bytes() == b"VERSION = 2\n"
    for name in ("card", "servertools/big.bin"):
        assert os.stat(new / name).st_ino == os.stat(old / name).st_ino
        assert os.stat(new / name).st_nlink == 2
    assert not (new / NAME).exists()
    assert (new / "INSTALLED").read_text(encoding="utf-8") == f"server-tools bbb\n{WHEN}\n"
    assert os.readlink(base / "current") == "releases/bbb"
    assert not (base / "releases" / "bbb.partial").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_delta_script_refuses_when_current_is_not_the_release_the_manifest_came_from(tmp_path):
    base = server_with_release(tmp_path)
    done = run_install(base, delta_tar(["card"]), current="releases/zzz")
    assert done.returncode == 3
    assert b"current changed" in done.stderr
    assert not (base / "releases" / "bbb").exists()
    assert not (base / "releases" / "bbb.partial").exists()
    assert os.readlink(base / "current") == "releases/aaa"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_delta_script_with_a_listed_file_the_release_does_not_hold_fails_and_changes_nothing(tmp_path):
    base = server_with_release(tmp_path)
    done = run_install(base, delta_tar(["card", "no such file"]))
    assert done.returncode != 0
    assert not (base / "releases" / "bbb").exists()
    assert not (base / "releases" / "bbb.partial").exists()
    assert os.readlink(base / "current") == "releases/aaa"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_delta_script_of_a_release_already_there_switches_to_it_and_unpacks_nothing(tmp_path):
    base = server_with_release(tmp_path)
    (base / "releases" / "bbb").mkdir()
    (base / "releases" / "bbb" / "left as it was").write_text("", encoding="utf-8")
    done = run_install(base, delta_tar(["card"]))
    assert (done.returncode, done.stdout.decode().strip()) == (0, "releases/aaa")
    assert os.readlink(base / "current") == "releases/bbb"
    assert (base / "releases" / "bbb" / "left as it was").exists()
    assert not (base / "releases" / "bbb" / "card").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_delta_script_links_names_with_quotes_newlines_and_accents_whole(tmp_path):
    base = server_with_release(tmp_path)
    odd = ["servertools/it's \"q\" $HOME `x`.txt", "servertools/é ü.txt", "servertools/line\nbreak.txt"]
    for name in odd:
        (base / "releases" / "aaa" / name).write_text(f"content of {name}\n", encoding="utf-8")
    done = run_install(base, delta_tar(odd))
    assert done.returncode == 0
    for name in odd:
        assert (base / "releases" / "bbb" / name).read_text(encoding="utf-8") == f"content of {name}\n"
