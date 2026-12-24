"""Tier 1: what leak-check watch reads out of strace's record (PLAN.md, "leak-check watch"). The lines are as strace 6.19 gave them on a throwaway Ubuntu 26.04 machine, 24 December 2026."""
import pytest

from servertools import leakwatch


def written(*lines):
    """What the lines say was written: (path, whether in a space of its own), in order, with how often."""
    record = leakwatch.Record()
    for line in lines:
        record.take(line)
    return record.written()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("line, path", [
    ('45489 openat(AT_FDCWD</>, "/tmp/one", O_WRONLY|O_CREAT|O_TRUNC, 0666) = 3</tmp/one>', "/tmp/one"),
    ('45489 openat(AT_FDCWD</tmp/d>, "rel", O_WRONLY|O_CREAT|O_TRUNC, 0666) = 3</tmp/d/rel>', "/tmp/d/rel"),
    ('45490 mkdirat(AT_FDCWD</>, "/tmp/d", 0777) = 0', "/tmp/d"),
    ('45490 mkdirat(AT_FDCWD</tmp/d>, "../e/", 0777) = 0', "/tmp/e"),
    ('45490 mkdirat(7</data/work>, "f", 0777) = 0', "/data/work/f"),
    ('45490 mkdir("/tmp/old", 0777)         = 0', "/tmp/old"),
    ('45492 renameat2(AT_FDCWD</>, "/tmp/one", AT_FDCWD</>, "/tmp/d/two", RENAME_NOREPLACE) = 0', "/tmp/d/two"),
    ('45492 rename("/a/one", "/b/two") = 0', "/b/two"),
    ('45493 symlinkat("x", AT_FDCWD</>, "/tmp/d/link") = 0', "/tmp/d/link"),
    ('45493 symlink("x", "/tmp/d/link") = 0', "/tmp/d/link"),
    ('30226 linkat(AT_FDCWD</>, "/tmp/unshared", AT_FDCWD</>, "/tmp/hard", 0) = 0', "/tmp/hard"),
    ('30227 mknodat(AT_FDCWD</>, "/tmp/ff", S_IFIFO|0644) = 0', "/tmp/ff"),
    ('30227 truncate("/tmp/short", 5) = 0', "/tmp/short"),
    ('30227 creat("/tmp/made", 0644) = 4</tmp/made>', "/tmp/made"),
    ('45495 openat(AT_FDCWD</tmp/d>, "/var/tmp", O_RDWR|O_EXCL|O_NOFOLLOW|O_CLOEXEC|O_TMPFILE, 0600) = 3</var/tmp/#14>(deleted)', "/var/tmp/#14"),
    ('45495 openat2(AT_FDCWD</>, "/tmp/o2", {flags=O_WRONLY|O_CREAT, mode=0600, resolve=0}, 24) = 3</tmp/o2>', "/tmp/o2"),
    ('45494 openat(AT_FDCWD</>, "/tmp/d/it is \\303\\251", O_WRONLY|O_CREAT|O_EXCL, 0644) = 4</tmp/d/it is \\303\\251>', "/tmp/d/it is é"),
    ('45494 openat(AT_FDCWD</>, "/tmp/a\\"b\\\\c\\nd", O_WRONLY|O_CREAT, 0644) = 4</tmp/a\\"b\\\\c\\nd>', '/tmp/a"b\\c\nd'),
    ('45494 openat(AT_FDCWD</>, "/tmp/a\\76, b", O_WRONLY|O_CREAT, 0644) = 4</tmp/a\\76, b>', "/tmp/a>, b"),
])
def test_every_way_to_write_a_path(line, path):
    assert written(line) == [(path, False, 1)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("line", [
    '45490 openat(AT_FDCWD</>, "/usr/share/x", O_RDONLY|O_CLOEXEC) = 3</usr/share/x>',
    '45490 openat(AT_FDCWD</>, "/tmp", O_RDONLY|O_DIRECTORY) = 3</tmp>',
    '45495 openat(AT_FDCWD</tmp/d>, "/tmp/none/x", O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC, 0666) = -1 ENOENT (No such file or directory)',
    '45490 mkdirat(AT_FDCWD</>, "/tmp/d", 0777) = -1 EEXIST (File exists)',
    "45489 +++ exited with 0 +++", "45489 --- SIGCHLD {si_signo=SIGCHLD} ---", "",
])
def test_what_wrote_nothing_is_passed_over(line):
    assert written(line) == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_file_that_was_opened_counts_not_the_link_that_led_to_it():
    assert written('9 openat(AT_FDCWD</>, "/drive/link/x", O_WRONLY|O_CREAT, 0666) = 3</tmp/x>') == [("/tmp/x", False, 1)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_call_that_was_cut_in_two_is_put_together_by_its_process():
    lines = ['19 openat(AT_FDCWD</>, "/tmp/par-1-1", O_WRONLY|O_CREAT|O_TRUNC, 0666 <unfinished ...>', '20 openat(AT_FDCWD</>, "/dev/null", O_RDONLY <unfinished ...>',
             "20 <... openat resumed>)             = 0</dev/null>", "19 <... openat resumed>)             = 3</tmp/par-1-1>",
             '21 mkdirat(AT_FDCWD</>, "/tmp/no", 0777 <unfinished ...>', "21 <... mkdirat resumed>) = -1 EEXIST (File exists)"]
    assert written(*lines) == [("/tmp/par-1-1", False, 1)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_call_whose_end_never_came_is_taken_as_done():
    assert written('19 openat(AT_FDCWD</>, "/tmp/last", O_WRONLY|O_CREAT, 0666 <unfinished ...>', "19 +++ killed by SIGKILL +++") == [("/tmp/last", False, 1)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_path_is_said_once_with_how_often_and_in_order():
    line = '{} openat(AT_FDCWD</>, "{}", O_WRONLY|O_CREAT, 0666) = 3<{}>'
    assert written(*(line.format(pid, path, path) for pid, path in ((1, "/tmp/b"), (2, "/tmp/a"), (3, "/tmp/b")))) == [("/tmp/a", False, 1), ("/tmp/b", False, 2)]


INSIDE = '{} openat(AT_FDCWD</>, "/tmp/inside", O_WRONLY|O_CREAT, 0666) = 3</tmp/inside>'


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("lines, own", [
    (["30216 clone(child_stack=NULL, flags=CLONE_NEWNS|SIGCHLD) = 30217", INSIDE.format(30217)], True),
    (["30216 clone(child_stack=NULL, flags=CLONE_NEWNS|SIGCHLD) = 30217", INSIDE.format(30216)], False),
    (["30216 clone(child_stack=NULL, flags=CLONE_NEWNS|SIGCHLD <unfinished ...>", INSIDE.format(30217), "30216 <... clone resumed>) = 30217"], True),
    (["1 clone(flags=CLONE_NEWNS|SIGCHLD) = 2", "2 clone(child_stack=NULL, flags=SIGCHLD) = 3", "3 vfork() = 4", INSIDE.format(4)], True),
    (["1 clone3({flags=CLONE_NEWUSER|CLONE_NEWNS, exit_signal=SIGCHLD}, 88) = 2", INSIDE.format(2)], True),
    (["30218 unshare(CLONE_NEWNS)              = 0", INSIDE.format(30218)], True),
    ([INSIDE.format(30218), "30218 unshare(CLONE_NEWNS)              = 0"], False),
    (["5 clone(flags=SIGCHLD) = 6", "5 unshare(CLONE_NEWNS) = 0", INSIDE.format(6)], False),
    (["5 unshare(CLONE_NEWNS) = 0", "5 clone(flags=SIGCHLD) = 6", INSIDE.format(6)], True),
    (["5 unshare(CLONE_NEWNS) = -1 EPERM (Operation not permitted)", INSIDE.format(5)], False),
    (["5 unshare(CLONE_NEWNET) = 0", INSIDE.format(5)], False),
    (["5 setns(3</proc/9/ns/mnt>, CLONE_NEWNS) = 0", INSIDE.format(5)], True),
])
def test_a_sandbox_with_folders_of_its_own_is_told_apart(lines, own):
    assert written(*lines) == [("/tmp/inside", own, 1)]
