"""Tier 1: the release file (qiang's Request 14, Settled 160; PLAN.md, "The design for the build"): a text header, a blank line, then a
tar. make_release writes it, read_release checks it whole and gives back the header and the tar, and refuses, in plain words, a file
that is damaged, cut short, of another format, or holds a tar that could write outside its own folder. Tars are made here, in memory."""
import hashlib
import io
import os
import tarfile

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverrelease

COMMIT = "0123456789abcdef0123456789abcdef01234567"
ID = COMMIT[:12]
MADE = "2026-12-19T10:40:00Z"
TREE = [("card", "file", b"#!/bin/sh\necho card\n"), ("servertools", "dir", None),
        ("servertools/card.py", "file", b"X = 1\n")]


def make_tar(members):
    """members: (name, kind, payload); kind 'file', 'dir', 'symlink' (payload the target) or 'hardlink'."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, kind, payload in members:
            info = tarfile.TarInfo(name)
            info.mode = 0o755 if kind == "dir" else 0o644
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif kind in ("symlink", "hardlink"):
                info.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                info.linkname = payload
                tar.addfile(info)
            else:
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
    return out.getvalue()


def release(members=TREE, **changes):
    """A release file for a tar of members, with any header value changed."""
    values = {"project": "server-tools", "id": ID, "commit": COMMIT, "made": MADE}
    values.update(changes)
    return serverrelease.make_release(values["project"], values["id"], values["commit"], values["made"], make_tar(members))


def refused(data):
    with pytest.raises(serverrelease.ReleaseError) as caught:
        serverrelease.read_release(data)
    return str(caught.value)


def with_header(data, line, new):
    """The file with the header line that begins `line` written as `new` (the tar is left as it is)."""
    head, tar = data.split(b"\n\n", 1)
    lines = [new if row.startswith(line) else row for row in head.decode("utf-8").split("\n")]
    return "\n".join(lines).encode("utf-8") + b"\n\n" + tar


def test_a_release_has_the_header_a_blank_line_and_the_tar():
    tar = make_tar(TREE)
    data = serverrelease.make_release("server-tools", ID, COMMIT, MADE, tar)
    header = (f"format: 1\nproject: server-tools\nid: {ID}\ncommit: {COMMIT}\nmade: {MADE}\nsize: {len(tar)}\n"
              f"sha256: {hashlib.sha256(tar).hexdigest()}\n\n")
    assert data == header.encode("utf-8") + tar


def test_a_release_read_gives_back_its_header_and_its_tar():
    tar = make_tar(TREE)
    got = serverrelease.read_release(serverrelease.make_release("film-director-tools", ID, COMMIT, MADE, tar))
    assert got == {"format": "1", "project": "film-director-tools", "id": ID, "commit": COMMIT, "made": MADE,
                   "size": len(tar), "sha256": hashlib.sha256(tar).hexdigest(), "tar": tar}


def test_a_tar_that_holds_a_link_inside_its_own_folder_is_allowed():
    members = TREE + [("servertools/alias.py", "symlink", "card.py"), ("current-docs", "symlink", "servertools")]
    assert serverrelease.read_release(release(members))["project"] == "server-tools"


def test_a_file_that_is_cut_short_is_refused_with_both_sizes():
    data = release()
    size = serverrelease.read_release(data)["size"]
    assert refused(data[:-10]) == (f"the file holds {size - 10} bytes after its header, the header says {size}: "
                                   "it is cut short or damaged")


def test_a_file_with_bytes_added_is_refused_the_same_way():
    data = release()
    size = serverrelease.read_release(data)["size"]
    assert refused(data + b"\0\0\0") == (f"the file holds {size + 3} bytes after its header, the header says {size}: "
                                         "it is cut short or damaged")


def test_a_changed_byte_is_refused_by_the_checksum():
    data = bytearray(release())
    data[-600] ^= 1
    assert refused(bytes(data)) == "the checksum of the release does not match its header: the file is damaged"


def test_a_file_with_no_blank_line_is_not_a_release():
    assert refused(b"format: 1\nproject: server-tools\n") == "not a release file: the header is not followed by a blank line"


def test_an_empty_file_is_not_a_release():
    assert refused(b"") == "not a release file: the header is not followed by a blank line"


def test_a_header_with_other_lines_or_another_order_is_not_a_release():
    expected = "not a release file: the header must hold format, project, id, commit, made, size and sha256, in that order"
    data = release()
    assert refused(with_header(data, b"made:", b"made: " + MADE.encode() + b"\nextra: 1")) == expected
    head, tar = data.split(b"\n\n", 1)
    lines = head.split(b"\n")
    lines[1], lines[2] = lines[2], lines[1]
    assert refused(b"\n".join(lines) + b"\n\n" + tar) == expected
    assert refused(with_header(data, b"size:", b"size 5")) == expected


def test_another_format_is_refused_with_what_to_do():
    assert refused(with_header(release(), b"format:", b"format: 2")) == (
        "this release is of format 2; this program reads format 1: use a newer server-tools on the box")


@pytest.mark.parametrize("name", ["", "-bad", ".hidden", "a b", "a/b", "../x", "a\nb"])
def test_a_bad_project_name_is_refused_when_made(name):
    words = f"{name!r} is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit"
    with pytest.raises(serverrelease.ReleaseError) as caught:
        serverrelease.make_release(name, ID, COMMIT, MADE, make_tar(TREE))
    assert str(caught.value) == words


def test_a_bad_project_name_in_a_file_is_refused_when_read():
    assert refused(with_header(release(), b"project:", b"project: ../x")) == (
        "'../x' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit")


def test_an_id_that_is_not_twelve_hexadecimal_digits_is_refused():
    assert refused(with_header(release(), b"id:", b"id: 0123")) == "'0123' is not a release id: 12 hexadecimal digits"


def test_a_commit_that_is_not_forty_hexadecimal_digits_is_refused():
    data = with_header(release(), b"commit:", b"commit: xyz")
    assert refused(data) == "'xyz' is not a commit: 40 hexadecimal digits"


def test_an_id_that_is_not_the_start_of_the_commit_is_refused():
    other = "f" * 12
    assert refused(with_header(release(), b"id:", f"id: {other}".encode())) == (
        f"the id {other} is not the first 12 digits of the commit {COMMIT}")


def test_a_time_that_is_not_a_time_is_refused():
    assert refused(with_header(release(), b"made:", b"made: yesterday")) == (
        "'yesterday' is not a time such as 2026-12-19T10:40:00Z")


def test_a_size_that_is_not_a_number_is_refused():
    assert refused(with_header(release(), b"size:", b"size: big")) == "'big' is not a size"


@pytest.mark.parametrize("member, why", [
    (("/etc/passwd", "file", b"x"), "an absolute path"),
    (("../escape", "file", b"x"), "outside the release (..)"),
    (("servertools/../../escape", "file", b"x"), "outside the release (..)"),
    (("servertools/evil", "symlink", "/etc"), "a link to a place outside the release"),
    (("servertools/evil", "symlink", "../../etc"), "a link to a place outside the release"),
    (("evil", "hardlink", "card"), "a kind of member a release does not hold"),
])
def test_a_tar_that_could_write_outside_its_folder_is_refused(member, why):
    assert refused(release(TREE + [member])) == f"'{member[0]}' in the release is {why}"


def test_a_tar_that_cannot_be_read_is_refused():
    junk = b"this is not a tar"
    data = serverrelease.make_release("server-tools", ID, COMMIT, MADE, junk)
    assert refused(data) == "the release holds no tar that can be read: the file is damaged"
