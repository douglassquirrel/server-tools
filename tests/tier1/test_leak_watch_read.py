"""Tier 1: what leak-check watch reads out of strace's record (PLAN.md, "leak-check watch"). The lines are as strace 6.19 gave them on a throwaway Ubuntu 26.04 machine, 24 December 2026."""
import pytest

from servertools import leakwatch


def written(*lines, start=()):
    """What the lines say was written: (path, whether in a space of its own), in order, with how often. start: the folder that the command was started in."""
    record = leakwatch.Record(*start)
    for line in lines:
        record.take(line)
    return record.written()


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


@pytest.mark.parametrize("line", [
    '45490 openat(AT_FDCWD</>, "/usr/share/x", O_RDONLY|O_CLOEXEC) = 3</usr/share/x>',
    '45490 openat(AT_FDCWD</>, "/tmp", O_RDONLY|O_DIRECTORY) = 3</tmp>',
    '45495 openat(AT_FDCWD</tmp/d>, "/tmp/none/x", O_WRONLY|O_CREAT|O_TRUNC|O_CLOEXEC, 0666) = -1 ENOENT (No such file or directory)',
    '45490 mkdirat(AT_FDCWD</>, "/tmp/d", 0777) = -1 EEXIST (File exists)',
    "45489 +++ exited with 0 +++", "45489 --- SIGCHLD {si_signo=SIGCHLD} ---", "",
])
def test_what_wrote_nothing_is_passed_over(line):
    assert written(line) == []


def test_the_file_that_was_opened_counts_not_the_link_that_led_to_it():
    assert written('9 openat(AT_FDCWD</>, "/drive/link/x", O_WRONLY|O_CREAT, 0666) = 3</tmp/x>') == [("/tmp/x", False, 1)]


def test_a_call_that_was_cut_in_two_is_put_together_by_its_process():
    lines = ['19 openat(AT_FDCWD</>, "/tmp/par-1-1", O_WRONLY|O_CREAT|O_TRUNC, 0666 <unfinished ...>', '20 openat(AT_FDCWD</>, "/dev/null", O_RDONLY <unfinished ...>',
             "20 <... openat resumed>)             = 0</dev/null>", "19 <... openat resumed>)             = 3</tmp/par-1-1>",
             '21 mkdirat(AT_FDCWD</>, "/tmp/no", 0777 <unfinished ...>', "21 <... mkdirat resumed>) = -1 EEXIST (File exists)"]
    assert written(*lines) == [("/tmp/par-1-1", False, 1)]


def test_a_call_whose_end_never_came_is_taken_as_done():
    assert written('19 openat(AT_FDCWD</>, "/tmp/last", O_WRONLY|O_CREAT, 0666 <unfinished ...>', "19 +++ killed by SIGKILL +++") == [("/tmp/last", False, 1)]


def test_a_path_is_said_once_with_how_often_and_in_order():
    line = '{} openat(AT_FDCWD</>, "{}", O_WRONLY|O_CREAT, 0666) = 3<{}>'
    starts = ["1 vfork() = 2", "1 vfork() = 3"]
    assert written(*starts, *(line.format(pid, path, path) for pid, path in ((1, "/tmp/b"), (2, "/tmp/a"), (3, "/tmp/b")))) == [("/tmp/a", False, 1), ("/tmp/b", False, 2)]


INSIDE = '{} openat(AT_FDCWD</>, "/tmp/inside", O_WRONLY|O_CREAT, 0666) = 3</tmp/inside>'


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


# Names with no folder, as the C library gives them on amd64 (gardener's Request 25): they are taken from the process's own working folder

DRIVE = "/mnt/client/c07"

@pytest.mark.parametrize("call, name", [
    ('mkdir("clips", 0777) = 0', "clips"), ('rename("/tmp/a", "b") = 0', "b"), ('rename("a", "sub/b") = 0', "sub/b"), ('symlink("/etc/x", "way") = 0', "way"), ('link("a", "hard") = 0', "hard"),
    ('mknod("pipe", S_IFIFO|0644) = 0', "pipe"), ('truncate("short", 5) = 0', "short"),
])
@pytest.mark.parametrize("before", [
    [f'1 chdir("{DRIVE}") = 0', "1 vfork() = 2"], [f"1 fchdir(5<{DRIVE}>) = 0", "1 vfork() = 2"], ["1 vfork() = 2", f'2 chdir("{DRIVE}") = 0'],
    ['1 chdir("/mnt") = 0', "1 vfork() = 2", '2 chdir("client") = 0', '2 chdir("./c07") = 0'], ["1 vfork( <unfinished ...>", f'2 chdir("{DRIVE}") = 0'],
])
def test_a_name_with_no_folder_is_taken_from_where_the_process_is(before, call, name):
    end = ["1 <... vfork resumed>) = 2"] if "unfinished" in before[0] else []
    assert written(*before, f"2 {call}", *end) == [(f"{DRIVE}/{name}", False, 1)]


def test_a_command_begins_in_the_folder_it_was_started_in_and_a_chdir_that_failed_changes_nothing():
    lines = ['1 chdir("/nowhere") = -1 ENOENT (No such file or directory)', "1 fchdir(9) = -1 EBADF (Bad file descriptor)", '1 mkdir("clips", 0777) = 0', "1 vfork() = 2", '2 mkdir("more", 0777) = 0']
    assert written(*lines, start=[DRIVE]) == [(f"{DRIVE}/clips", False, 1), (f"{DRIVE}/more", False, 1)]


def test_a_name_that_repeats_the_drives_own_path_from_elsewhere_is_not_on_the_drive():
    assert written('1 chdir("/tmp") = 0', '1 mkdir("mnt/client/c07/x", 0777) = 0') == [("/tmp/mnt/client/c07/x", False, 1)]


def test_a_child_that_moves_does_not_move_its_parent_and_a_thread_does():
    child, thread = "1 clone(child_stack=NULL, flags=SIGCHLD) = 2", "1 clone3({flags=CLONE_VM|CLONE_FS|CLONE_FILES|CLONE_THREAD, exit_signal=0}, 88) = 2"
    lines = ['1 chdir("/data/work") = 0', "{}", '2 chdir("/tmp") = 0', '1 mkdir("x", 0777) = 0']
    assert written(*(line.format(child) for line in lines)) == [("/data/work/x", False, 1)]
    assert written(*(line.replace("{}", thread) for line in lines)) == [("/tmp/x", False, 1)]


def test_a_thread_that_took_a_folder_of_its_own_moves_alone():
    lines = ['1 chdir("/data/work") = 0', "1 clone3({flags=CLONE_VM|CLONE_FS|CLONE_THREAD, exit_signal=0}, 88) = 2", "2 unshare(CLONE_FS) = 0", '2 chdir("/tmp") = 0', '1 mkdir("x", 0777) = 0', '2 mkdir("y", 0777) = 0']
    assert written(*lines) == [("/data/work/x", False, 1), ("/tmp/y", False, 1)]


def test_where_the_folder_is_not_known_the_name_is_said_as_it_is_and_never_a_path_made_up():
    assert written('1 mkdir("clips", 0777) = 0') == [("clips", True, 1)]
    assert written("1 fchdir(5) = 0", '1 mkdir("clips", 0777) = 0', start=["/tmp"]) == [("clips", True, 1)]


def test_the_way_up_is_kept_as_it_was_named_since_it_may_lead_from_a_link_until_strace_names_the_folder():
    lines = ['1 chdir("way") = 0', '1 chdir("..") = 0', '1 mkdir("a", 0777) = 0', '1 openat(AT_FDCWD</data>, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3</etc/ld.so.cache>', '1 mkdir("b", 0777) = 0']
    assert written(*lines, start=[DRIVE]) == [("/data/b", False, 1), (f"{DRIVE}/way/../a", False, 1)]
    assert written('1 mkdir("../a/", 0777) = 0', start=[f"{DRIVE}/way"]) == [(f"{DRIVE}/way/../a", False, 1)]


@pytest.mark.parametrize("name, path", [
    ("link/../x", f"{DRIVE}/link/../x"), ("../link/../x/", f"{DRIVE}/../link/../x"), (f"{DRIVE}/link/../x", f"{DRIVE}/link/../x"), ("/../x", "/../x"),
])
def test_a_way_up_after_another_part_of_a_name_is_kept_though_strace_names_the_folder(name, path):
    assert written(f'1 mkdirat(AT_FDCWD<{DRIVE}>, "{name}", 0777) = 0') == [(path, False, 1)]
    assert written(f'1 renameat2(AT_FDCWD</>, "a", 5<{DRIVE}>, "{name}", RENAME_NOREPLACE) = 0') == [(path, False, 1)]


@pytest.mark.parametrize("name, path", [("../x", "/mnt/client/x"), ("../../x/y", "/mnt/x/y"), ("./../x", "/mnt/client/x"), ("..//x", "/mnt/client/x"), ("a..b/x", f"{DRIVE}/a..b/x")])
def test_a_way_up_at_the_front_of_a_name_is_taken_off_the_folder_that_strace_names(name, path):
    assert written(f'1 mkdirat(AT_FDCWD<{DRIVE}>, "{name}", 0777) = 0') == [(path, False, 1)]


# A sandbox with process numbers of its own: the lines are as strace 6.19 gave them on cr-box (aarch64), 25 December 2026

NUMBERS = ["36225 unshare(CLONE_NEWNS|CLONE_NEWUSER|CLONE_NEWPID) = 0", "36225 clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID|CLONE_CHILD_SETTID|SIGCHLD, child_tidptr=0xe7cc4ddfa070) = 36226"]


@pytest.mark.parametrize("result", ["2 /* 36227 in strace's PID NS */", "2"])
def test_a_sandboxs_grandchild_with_a_number_of_its_own_is_in_the_sandbox(result):
    start = f"36226 clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID|CLONE_CHILD_SETTID|SIGCHLD, child_tidptr=0xe17131d22070) = {result}"
    assert written(*NUMBERS, start, INSIDE.format(36227)) == [("/tmp/inside", True, 1)]


def test_a_process_whose_number_is_given_twice_has_its_parents_folder():
    lines = ["1 clone(child_stack=NULL, flags=CLONE_NEWPID|SIGCHLD) = 2", f'2 chdir("{DRIVE}") = 0', "2 vfork( <unfinished ...>", '3 mkdir("x", 0777) = 0', "2 <... vfork resumed>) = 2 /* 3 in strace's PID NS */"]
    assert written(*lines) == [(f"{DRIVE}/x", False, 1)]


def test_a_process_that_joined_other_folders_is_not_taken_to_be_where_it_was():
    assert written(f'5 chdir("{DRIVE}") = 0', "5 setns(3</proc/9/ns/mnt>, CLONE_NEWNS) = 0", '5 mkdir("x", 0777) = 0') == [("x", True, 1)]


@pytest.mark.parametrize("line, unseen", [
    ("9 io_uring_setup(8, {flags=0, sq_thread_cpu=0, sq_entries=8, features=IORING_FEAT_NODROP}) = 5<anon_inode:[io_uring]>", True),
    ("9 io_uring_setup(8, 0x7ffd) = -1 EPERM (Operation not permitted)", False),
])
def test_io_uring_is_noted_where_it_was_given(line, unseen):
    record = leakwatch.Record()
    record.take(line)
    assert (record.written(), record.unseen) == ([], unseen)


# model-manager-tools' wish (Settled 298 (1)): each ring with its size and flags, so that a reader can tell libuv's ring for its event list from one for files

RING_LINES = ["9 io_uring_setup(256, {flags=IORING_SETUP_NO_SQARRAY, sq_thread_cpu=0, sq_thread_idle=0, sq_entries=256}) = 7<anon_inode:[io_uring]>",
              "10 io_uring_setup(256, {flags=IORING_SETUP_NO_SQARRAY, sq_thread_cpu=0, sq_thread_idle=0, sq_entries=256}) = 8<anon_inode:[io_uring]>",
              "9 io_uring_setup(64, {flags=IORING_SETUP_SQPOLL|IORING_SETUP_SQ_AFF, sq_thread_cpu=1, sq_thread_idle=2000}) = 9<anon_inode:[io_uring]>",
              "9 io_uring_setup(8, {flags=0, sq_entries=8}) = 5<anon_inode:[io_uring]>"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_ring_is_kept_with_its_size_and_flags_and_how_often():
    record = leakwatch.Record()
    record.take("9 clone(child_stack=NULL, flags=CLONE_VM) = 10\n")
    for line in RING_LINES:
        record.take(line + "\n")
    assert record.rings == {(256, "IORING_SETUP_NO_SQARRAY"): 2, (64, "IORING_SETUP_SQPOLL|IORING_SETUP_SQ_AFF"): 1, (8, "0"): 1}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_ring_whose_flags_strace_did_not_show_is_kept_as_such():
    record = leakwatch.Record()
    record.take("9 io_uring_setup(8, 0x7ffd1234) = 5<anon_inode:[io_uring]>\n")
    assert (record.rings, record.unseen) == ({(8, None): 1}, True)
