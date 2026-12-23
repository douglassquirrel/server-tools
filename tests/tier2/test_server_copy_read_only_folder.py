"""Tier 2: server-copy put of a tree that holds a read-only folder (mode 555). Seen on a server on 23 December 2026:
the Mac's tar packs a folder, then other files beside it, then the folder's own files; the server's GNU tar, run by a user
who is not root, had by then set the folder's mode, and could write nothing in it (exit 156). GNU tar's
--delay-directory-restore sets the folders' modes last (PLAN.md, "One chooser and two mends")."""
import shlex

import pytest

from servertools import servercopy

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
UNPACK = "tar --delay-directory-restore -C {folder} -xf -"


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def tree(root):
    """A folder with a read-only folder in it, which has another in it, and files beside them."""
    top = root / "voice it's"
    inner = top / "fixed" / "deep"
    inner.mkdir(parents=True)
    for name in ("a", "z", "fixed/a", "fixed/z", "fixed/deep/a"):
        (top / name).write_text(name + "\n", encoding="utf-8")
    inner.chmod(0o555)
    inner.parent.chmod(0o555)
    return top


def test_put_has_the_server_set_the_folders_modes_last(site, tmp_path):
    there = site.server / "in $HOME"
    assert server_copy("put", tree(tmp_path), there) == 0
    folder = shlex.quote(str(there))
    unpacking = [call[-1] for call in site.ssh_calls() if " -xf -" in call[-1]]
    assert unpacking == [f"mkdir -p -- {folder} && " + UNPACK.format(folder=folder)]


def test_every_path_put_is_unpacked_so(site, tmp_path):
    top = tree(tmp_path)
    other = tmp_path / "b.txt"
    other.write_text("beta\n", encoding="utf-8")
    assert server_copy("put", top, other, site.server / "in") == 0
    unpacking = [call[-1] for call in site.ssh_calls() if " -xf -" in call[-1]]
    assert len(unpacking) == 2 and all(UNPACK.format(folder=site.server / "in") in command
                                       or UNPACK.format(folder=shlex.quote(str(site.server / "in"))) in command
                                       for command in unpacking)
