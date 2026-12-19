"""A release file: a project's committed tree as one checked file, to be carried on a stick (`server-card bundle` writes it, `card install-release` reads it). PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import hashlib
import posixpath
import re
import tarfile
from io import BytesIO

from servertools import servers

FORMAT = "1"
KEYS = ("format", "project", "id", "commit", "made", "size", "sha256")


class ReleaseError(Exception):
    """An error in a release file."""


def _check_name(value):
    """Check project name."""
    if not servers.NAME.fullmatch(value):
        raise ReleaseError(
            f"{value!r} is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit"
        )


def _check_id(value):
    """Check id format."""
    if not re.fullmatch(r"[0-9a-f]{12}", value):
        raise ReleaseError(f"{value!r} is not a release id: 12 hexadecimal digits")


def _check_commit(value):
    """Check commit format."""
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ReleaseError(f"{value!r} is not a commit: 40 hexadecimal digits")


def _check_time(value):
    """Check time format."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        raise ReleaseError(f"{value!r} is not a time such as 2026-12-19T10:40:00Z")


def _check_size(value):
    """Check size format."""
    if not re.fullmatch(r"\d+", value):
        raise ReleaseError(f"{value!r} is not a size")


def _check_header_values(values):
    """Check header values."""
    _check_name(values["project"])
    _check_id(values["id"])
    _check_commit(values["commit"])
    if values["id"] != values["commit"][:12]:
        raise ReleaseError(
            f"the id {values['id']} is not the first 12 digits of the commit {values['commit']}"
        )
    _check_time(values["made"])


def make_release(project, id_, commit, made, tar):
    """Make a release file."""
    values = {"project": project, "id": id_, "commit": commit, "made": made}
    _check_header_values(values)
    size = len(tar)
    sha256 = hashlib.sha256(tar).hexdigest()
    lines = [f"format: {FORMAT}", f"project: {project}", f"id: {id_}", f"commit: {commit}",
             f"made: {made}", f"size: {size}", f"sha256: {sha256}"]
    header = "\n".join(lines) + "\n\n"
    return header.encode("utf-8") + tar


def _parse_header(head_bytes):
    """Parse header bytes."""
    try:
        head_text = head_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise ReleaseError(
            "not a release file: the header must hold format, project, id, commit, made, size and sha256, in that order"
        )
    lines = head_text.split("\n")
    if len(lines) != len(KEYS):
        raise ReleaseError(
            "not a release file: the header must hold format, project, id, commit, made, size and sha256, in that order"
        )
    values = {}
    for key, line in zip(KEYS, lines):
        prefix = key + ": "
        if not line.startswith(prefix):
            raise ReleaseError(
                "not a release file: the header must hold format, project, id, commit, made, size and sha256, in that order"
            )
        values[key] = line[len(prefix):]
    return values


def _check_format(values):
    """Check format."""
    if values["format"] != FORMAT:
        raise ReleaseError(
            f"this release is of format {values['format']}; this program reads format {FORMAT}: use a newer server-tools on the box"
        )


def _check_tar_size(size_str, tar):
    """Check tar size."""
    size = int(size_str)
    if len(tar) != size:
        raise ReleaseError(
            f"the file holds {len(tar)} bytes after its header, the header says {size}: it is cut short or damaged"
        )
    return size


def _check_sha256(sha_str, tar):
    """Check sha256."""
    actual = hashlib.sha256(tar).hexdigest()
    if actual != sha_str:
        raise ReleaseError("the checksum of the release does not match its header: the file is damaged")


def _open_tar(tar):
    """Open tar bytes."""
    try:
        tf = tarfile.open(fileobj=BytesIO(tar))  # noqa: SIM115 (an in-memory tar: nothing to close)
    except tarfile.TarError:
        raise ReleaseError("the release holds no tar that can be read: the file is damaged")
    return tf


def _check_member(member):
    """Check a single tar member."""
    name = member.name
    if name.startswith("/"):
        raise ReleaseError(f"'{name}' in the release is an absolute path")
    if ".." in name.split("/"):
        raise ReleaseError(f"'{name}' in the release is outside the release (..)")
    if member.issym():
        link = member.linkname
        if link.startswith("/"):
            raise ReleaseError(f"'{name}' in the release is a link to a place outside the release")
        base_dir = posixpath.dirname(name)
        joined = posixpath.normpath(posixpath.join(base_dir, link))
        if joined.startswith("..") or posixpath.isabs(joined):
            raise ReleaseError(f"'{name}' in the release is a link to a place outside the release")
    elif not (member.isfile() or member.isdir()):
        raise ReleaseError(f"'{name}' in the release is a kind of member a release does not hold")


def _check_members(tf):
    """Check all tar members."""
    for member in tf.getmembers():
        _check_member(member)


def read_release(data):
    """Read a release file."""
    sep = data.find(b"\n\n")
    if sep == -1:
        raise ReleaseError("not a release file: the header is not followed by a blank line")
    head_bytes = data[:sep]
    tar = data[sep + 2:]
    values = _parse_header(head_bytes)
    _check_format(values)
    _check_header_values(values)
    _check_size(values["size"])
    size = _check_tar_size(values["size"], tar)
    _check_sha256(values["sha256"], tar)
    tf = _open_tar(tar)
    _check_members(tf)
    return {
        "format": values["format"],
        "project": values["project"],
        "id": values["id"],
        "commit": values["commit"],
        "made": values["made"],
        "size": size,
        "sha256": values["sha256"],
        "tar": tar,
    }
