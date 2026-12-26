"""Tier 2: server-copy says how far a copy has got, on stderr, at most once a second (PLAN.md, "server-copy,
temporary", progress). The clock is given to main; the stand-in ssh runs the server's side here, with the real tar.
"""
import pytest  # noqa: I001  (commit-green: for the marks)
import re

from servertools import servercopy

PROGRESS = re.compile(r"\Aserver-copy: (\d+) files?, (\d+) bytes so far\Z")
BIG = 300_000


class SteppingClock:
    """A clock that moves on by `step` seconds each time it is read."""

    def __init__(self, step):
        self.step = step
        self.time = 1000.0

    def __call__(self):
        self.time += self.step
        return self.time


def server_copy(clock, *args):
    return servercopy.main([str(arg) for arg in args], clock=clock)


def progress_of(err):
    """The (files, bytes) of each progress line; fails on any other line."""
    found = []
    for line in err.splitlines():
        match = PROGRESS.match(line)
        assert match, f"not a progress line: {line!r}"
        found.append((int(match.group(1)), int(match.group(2))))
    return found


def big_things(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "clip one.mov").write_bytes(b"a" * BIG)
    (folder / "clip two.mov").write_bytes(b"b" * BIG)
    return folder / "clip one.mov", folder / "clip two.mov"


def test_a_put_says_files_and_bytes_so_far_and_keeps_stdout_to_its_one_line(site, capfd, tmp_path):
    one, two = big_things(tmp_path / "here")
    there = site.server / "incoming"
    assert server_copy(SteppingClock(10.0), "put", one, two, there) == 0
    captured = capfd.readouterr()
    assert captured.out == f"server-copy: copied 2 files, {2 * BIG} bytes to {there} on gex\n"
    seen = progress_of(captured.err)
    assert len(seen) >= 2, captured.err
    assert seen == sorted(seen), "the counts only go up"
    assert all(files <= 2 and size <= 2 * BIG for files, size in seen)
    assert max(size for _, size in seen) > BIG, "counted across both paths of the one copy"
    assert (there / "clip two.mov").read_bytes() == b"b" * BIG


def test_a_get_says_files_and_bytes_so_far(site, capfd, tmp_path):
    big_things(site.server / "renders")
    home = tmp_path / "home"
    assert server_copy(SteppingClock(10.0), "get", site.server / "renders", home) == 0
    captured = capfd.readouterr()
    assert captured.out == f"server-copy: copied 2 files, {2 * BIG} bytes from gex to {home}\n"
    seen = progress_of(captured.err)
    assert seen and seen == sorted(seen), captured.err
    assert all(files <= 2 and size <= 2 * BIG for files, size in seen)


def test_nothing_is_said_within_the_first_second(site, capfd, tmp_path):
    one, two = big_things(tmp_path / "here")
    assert server_copy(SteppingClock(0.001), "put", one, two, site.server / "incoming") == 0
    assert capfd.readouterr().err == ""


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unpacking_tar_that_ends_early_is_reported_as_before_with_no_traceback(site, capfd, tmp_path):
    clip = tmp_path / "clip.mov"
    clip.write_bytes(b"c" * 2_000_000)
    not_a_folder = site.server / "a file"
    not_a_folder.write_text("in the way\n", encoding="utf-8")
    assert server_copy(SteppingClock(10.0), "put", clip, not_a_folder) == 156
    err = capfd.readouterr().err
    assert err.endswith(f"server-copy: {not_a_folder} cannot be made: File exists; nothing was unpacked\nserver-copy: gex refused {clip}, as said above: nothing of it was copied\n")
    assert "Traceback" not in err
