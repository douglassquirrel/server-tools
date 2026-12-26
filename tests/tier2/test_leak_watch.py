"""Tier 2: leak-check watch (PLAN.md, "leak-check watch"): a command run under a stand-in strace on an invented machine, and what is said of where it wrote, though it took it away again."""
import os
import select
import subprocess
from types import SimpleNamespace

import pytest
from test_leak_check import LAYER, OTHERS, ROOT, machine  # noqa: F401

from servertools import leakcheck, leakwatch

DRIVE = "80 49 252:9 / /mnt/client/c07 rw shared:95 - ext4 /dev/mapper/c07 rw\n44 42 0:29 / /dev/pts rw shared:4 - devpts devpts rw\n"
READ = '9 openat(AT_FDCWD</>, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3</etc/ld.so.cache>\n'        # how every real record begins
WROTE = '9 openat(AT_FDCWD</>, "{0}", O_WRONLY|O_CREAT, 0666) = 3<{0}>\n'


@pytest.fixture
def watched(machine, monkeypatch):  # noqa: F811
    """The machine with a private drive open, and nothing written yet."""
    # On a Mac a look at a pipe that nobody has opened yet lasts its whole time: short looks here, so that no test waits for one.
    monkeypatch.setattr(leakwatch, "select", SimpleNamespace(select=lambda reading, writing, broken, most: select.select(reading, writing, broken, min(most, 0.01))))
    machine.mounts(ROOT + OTHERS + DRIVE)
    (machine.root / "mnt/client/c07").mkdir(parents=True)
    for device in ("null", "nvidia0"):
        os.symlink("/dev/null", machine.root / "dev" / device)          # a character device, as /dev has them
    machine.trace = lambda *paths, more="": (machine.folder / "trace").write_text(READ + "".join(WROTE.format(path) for path in paths) + more, encoding="utf-8")
    machine.trace()
    return machine


def watch(*command, only=("/mnt/client/c07",)):
    places = [word for place in only for word in ("--only-in", place)]
    return leakcheck.main(["watch", *places, "--", *(command or ("true",))])


def said(capfd):
    out, err = capfd.readouterr()
    return out.splitlines(), err.splitlines()


def test_a_command_that_wrote_only_on_the_drive_passes(watched, capfd):
    watched.trace("/mnt/client/c07/a.txt", "/mnt/client/c07/b/c.txt", "/dev/null")
    assert watch() == 0
    assert said(capfd) == (["leak-check: watch passed: all 2 paths that the command wrote are in /mnt/client/c07"], [])


def test_a_file_written_elsewhere_and_deleted_is_named_with_where_it_lay(watched, capfd):
    watched.trace("/tmp/words.txt", "/tmp/words.txt", "/data/work/x", "/mnt/client/c07/a.txt")
    assert watch() == 1
    assert said(capfd)[0] == ["leak-check: NOT OK: /data/work/x: on a disk", "leak-check: NOT OK: /tmp/words.txt: in memory, 2 times",
                              "leak-check: watch NOT passed: the command wrote 2 paths that are not in /mnt/client/c07"]


def test_a_folder_that_only_begins_like_the_drive_is_not_the_drive(watched, capfd):
    watched.trace("/mnt/client/c07-other/x")
    assert watch() == 1
    assert "leak-check: NOT OK: /mnt/client/c07-other/x: on a disk" in said(capfd)[0]


def test_more_than_one_folder_may_be_given(watched, capfd):
    watched.trace("/mnt/client/c07/a", "/data/work/b")
    assert watch(only=("/mnt/client/c07", "/data/work")) == 0
    assert said(capfd)[0] == ["leak-check: watch passed: all 2 paths that the command wrote are in /mnt/client/c07 or /data/work"]


def test_a_layer_over_the_system_disk_is_a_disk_and_what_the_kernel_shows_is_none(watched, capfd):
    watched.mounts(LAYER + OTHERS + DRIVE)
    watched.trace("/etc/x", "/proc/self/oom_score_adj", "/dev/pts/0", "/sys/kernel/y", "/dev/nvidia0", "/dev/shm/z")
    assert watch() == 1
    assert said(capfd)[0][:2] == ["leak-check: NOT OK: /dev/shm/z: in memory", "leak-check: NOT OK: /etc/x: on a disk or in the layer over it"]


def test_a_command_that_wrote_nothing_passes(watched, capfd):
    assert watch() == 0
    assert said(capfd)[0] == ["leak-check: watch passed: the command wrote no file"]


def test_a_folder_made_through_a_link_counts_where_it_really_is(watched, capfd):
    os.symlink(watched.root / "tmp", watched.root / "mnt/client/c07/way")
    watched.trace(more='9 mkdirat(AT_FDCWD</>, "/mnt/client/c07/way/d", 0777) = 0\n')
    assert watch() == 1
    assert said(capfd)[0][0] == "leak-check: NOT OK: /tmp/d: in memory"


def test_what_a_sandbox_wrote_is_not_known_to_be_on_the_drive(watched, capfd):
    watched.trace("/mnt/client/c07/a", more="9 unshare(CLONE_NEWNS) = 0\n" + WROTE.format("/work/b") + WROTE.format("/mnt/client/c07/c"))
    assert watch() == 3
    assert said(capfd)[0] == ["leak-check: NOT KNOWN: /work/b: written in a sandbox, whose folders are its own",
                              "leak-check: watch NOT complete: 1 path may lie anywhere on this machine; the others are in /mnt/client/c07"]


def test_the_command_has_its_own_output_and_its_words_are_passed_as_they_are(watched, capfd):
    assert watch("printf", "%s\n", "it's $HOME \"q\"\né", "-o", "--") == 0
    assert said(capfd)[0][:5] == ["it's $HOME \"q\"", "é", "-o", "--", "leak-check: watch passed: the command wrote no file"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_fails_is_said_and_the_watch_is_not_complete(watched, capfd):
    assert watch("sh", "-c", "exit 7") == 3
    assert said(capfd)[0] == ["leak-check: watch NOT complete: the command ended with 7, so it may not have done all its work; strace saw it write no file elsewhere"]


def test_a_command_that_fails_and_wrote_elsewhere_is_1(watched, capfd):
    watched.trace("/tmp/x")
    assert watch("false") == 1
    assert said(capfd)[0] == ["leak-check: NOT OK: /tmp/x: in memory", "leak-check: to note: the command ended with 1",
                              "leak-check: watch NOT passed: the command wrote 1 path that is not in /mnt/client/c07"]


def test_the_record_is_never_kept(watched, capfd):
    watched.trace("/tmp/x")
    watch()
    assert watched.left() == [] and list((watched.root / "run").iterdir()) == []
    args = (watched.folder / "strace.args").read_text(encoding="utf-8").splitlines()
    assert args[:3] == ["-f", "-y", "-qq"] and args[-2:] == ["--", "true"]
    assert args[args.index("-o") + 1].startswith(str(watched.root / "run/leak-check-"))


def test_a_long_record_does_not_block(watched, capfd):
    watched.trace(*(f"/mnt/client/c07/{number:06}" for number in range(20000)))
    assert watch() == 0
    assert "all 20000 paths" in said(capfd)[0][0]


# refused, with nothing run

def refused(capfd, code, words):
    out, err = said(capfd)
    assert (code, out, err) == (4, [], [f"leak-check: {words}; nothing was looked at"])


def test_no_strace_is_refused(watched, capfd, monkeypatch):
    monkeypatch.setenv("PATH", str(watched.folder / "empty"))
    refused(capfd, watch(), "strace is not on this machine: it is in Ubuntu's package strace")


def test_a_strace_that_could_not_begin_is_not_taken_for_a_pass(watched, capfd):
    (watched.folder / "strace.err").write_text("strace: ptrace(PTRACE_TRACEME): Operation not permitted\n", encoding="utf-8")
    assert watch() == 3
    assert said(capfd)[0] == ["leak-check: watch NOT complete: strace gave no record, so nothing is known of what the command wrote"]


@pytest.mark.parametrize("only, words", [(("mnt",), "--only-in: 'mnt' is not a whole path"), (("/nowhere",), "--only-in: /nowhere is not there"), (("/",), "--only-in: / is the whole machine")])
def test_a_folder_that_is_none_is_refused(watched, capfd, only, words):
    refused(capfd, watch(only=only), words)


@pytest.mark.parametrize("args", [["watch"], ["watch", "--only-in", "/tmp"], ["watch", "--only-in", "/tmp", "--"], ["watch", "--", "true"], ["watch", "--only", "/tmp", "--", "true"]])
def test_wrong_arguments_are_2(watched, args):
    assert leakcheck.main(args) == 2


def test_a_user_who_is_not_root_is_refused(watched, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    refused(capfd, watch(), "it needs root: run it with sudo in front")


def test_the_help_names_it(capfd):
    assert leakcheck.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "leak-check watch --only-in FOLDER [--only-in FOLDER]... -- COMMAND" in out and "watch: the command wrote elsewhere" in out


# Gardener's Request 25

URING = "used io_uring, through which it can write files that strace does not see"


def test_a_name_with_no_folder_is_on_the_drive_when_the_command_was_started_there(watched, capfd, monkeypatch):
    monkeypatch.chdir(watched.root / "mnt/client/c07")
    (watched.folder / "trace").write_text('9 mkdir("clips", 0777) = 0\n9 rename("clips", "films") = 0\n', encoding="utf-8")
    assert watch() == 0
    assert said(capfd)[0] == ["leak-check: watch passed: all 2 paths that the command wrote are in /mnt/client/c07"]


def test_a_name_with_no_folder_is_elsewhere_when_the_command_was_started_elsewhere(watched, capfd, monkeypatch):
    monkeypatch.chdir(watched.root / "tmp")
    (watched.folder / "trace").write_text('9 mkdir("mnt/client/c07/clips", 0777) = 0\n', encoding="utf-8")
    assert watch() == 1
    assert said(capfd)[0][0] == "leak-check: NOT OK: /tmp/mnt/client/c07/clips: in memory"


@pytest.mark.parametrize("calls", ['9 chdir("/mnt/client/c07/way") = 0\n9 mkdir("../x", 0777) = 0\n', '9 chdir("/mnt/client/c07/way/..") = 0\n9 mkdir("x", 0777) = 0\n', '9 mkdir("/mnt/client/c07/way/../x", 0777) = 0\n'])
def test_the_way_up_from_a_link_on_the_drive_is_where_it_really_leads(watched, capfd, calls):
    (watched.root / "data/work/deep").mkdir()
    os.symlink(watched.root / "data/work/deep", watched.root / "mnt/client/c07/way")
    watched.trace(more=calls)
    assert watch() == 1
    assert said(capfd)[0][0] == "leak-check: NOT OK: /data/work/x: on a disk"


@pytest.mark.parametrize("name", ["way/../x", "/mnt/client/c07/way/../x"])
@pytest.mark.parametrize("call", ['mkdirat(AT_FDCWD</mnt/client/c07>, "{}", 0777) = 0', 'renameat2(AT_FDCWD</mnt/client/c07>, "a", AT_FDCWD</mnt/client/c07>, "{}", RENAME_NOREPLACE) = 0'])
def test_a_link_in_the_middle_of_a_name_is_followed_though_strace_names_the_folder(watched, capfd, call, name):
    (watched.root / "data/work/deep").mkdir()
    os.symlink(watched.root / "data/work/deep", watched.root / "mnt/client/c07/way")
    watched.trace(more=f"9 {call.format(name)}\n")
    assert watch() == 1
    assert said(capfd)[0][0] == "leak-check: NOT OK: /data/work/x: on a disk"


def test_a_real_folder_in_the_middle_of_a_name_stays_on_the_drive(watched, capfd):
    (watched.root / "mnt/client/c07/sub").mkdir()
    watched.trace(more='9 mkdirat(AT_FDCWD</mnt/client/c07>, "sub/../x", 0777) = 0\n')
    assert watch() == 0
    assert said(capfd)[0] == ["leak-check: watch passed: all 1 paths that the command wrote are in /mnt/client/c07"]


def test_the_way_up_in_a_sandbox_is_not_taken_for_the_drive(watched, capfd):
    watched.trace(more='9 unshare(CLONE_NEWNS) = 0\n9 mkdir("/mnt/client/c07/../x", 0777) = 0\n')
    assert watch() == 3
    assert said(capfd)[0][0] == "leak-check: NOT KNOWN: /mnt/client/x: written in a sandbox, whose folders are its own"


def test_a_name_whose_folder_is_not_known_is_never_a_pass(watched, capfd):
    watched.trace(more='9 fchdir(5) = 0\n9 mkdir("clips", 0777) = 0\n')
    assert watch() == 3
    assert said(capfd)[0] == ["leak-check: NOT KNOWN: clips: written in a folder that is not known",
                              "leak-check: watch NOT complete: 1 path may lie anywhere on this machine; the others are in /mnt/client/c07"]


def test_a_folder_that_is_gone_is_refused_to_start_in(watched, capfd, monkeypatch):
    def gone():
        raise FileNotFoundError(2, "No such file or directory")
    monkeypatch.setattr(os, "getcwd", gone)
    refused(capfd, watch(), "the folder you are in is not there any more: go to another one")


def test_strace_is_asked_for_the_numbers_as_it_sees_them_itself(watched, capfd):
    watch()
    args = (watched.folder / "strace.args").read_text(encoding="utf-8").splitlines()
    followed = next(arg for arg in args if arg.startswith("trace=")).partition("=")[2].split(",")
    assert "--pidns-translation" in args[:args.index("--")] and {"chdir", "fchdir", "io_uring_setup"} <= set(followed)


def test_a_command_that_used_io_uring_is_never_a_pass(watched, capfd):
    ring = "9 io_uring_setup(8, {flags=0, sq_entries=8}) = 5<anon_inode:[io_uring]>\n"
    watched.trace("/mnt/client/c07/a", more=ring)
    assert watch() == 3
    assert said(capfd)[0] == [f"leak-check: watch NOT complete: the command {URING}: a ring of 8 entries, no flags"]
    watched.trace("/tmp/x", more=ring)
    assert watch() == 1
    assert said(capfd)[0][:2] == ["leak-check: NOT OK: /tmp/x: in memory", f"leak-check: to note: the command {URING}: a ring of 8 entries, no flags"]


@pytest.mark.parametrize("path, where", [("/dev/words", "in memory"), ("/dev/gone", "in memory"), ("/dev/sda", "the disk itself")])
def test_what_is_written_in_dev_and_is_no_character_device_is_named(watched, capfd, monkeypatch, path, where):
    watched.write("dev/words", "x")
    monkeypatch.setattr(leakcheck, "is_disk", lambda path: path == "/dev/sda")
    watched.trace(path, "/dev/null")
    assert watch() == 1
    assert said(capfd)[0] == [f"leak-check: NOT OK: {path}: {where}", "leak-check: watch NOT passed: the command wrote 1 path that is not in /mnt/client/c07"]


def test_the_stand_in_is_a_file_that_runs(watched):
    done = subprocess.run(["strace", "-o", str(watched.folder / "out"), "--", "echo", "hi"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout) == (0, "hi\n")


# model-manager-tools' wish (Settled 298 (1)): the size and flags of each ring are said; it stays not complete

TWO_KINDS = ("9 io_uring_setup(256, {flags=IORING_SETUP_NO_SQARRAY, sq_entries=256}) = 7<anon_inode:[io_uring]>\n"
             "9 io_uring_setup(256, {flags=IORING_SETUP_NO_SQARRAY, sq_entries=256}) = 8<anon_inode:[io_uring]>\n"
             "9 io_uring_setup(64, {flags=IORING_SETUP_SQPOLL, sq_entries=64}) = 9<anon_inode:[io_uring]>\n"
             "9 io_uring_setup(8, {flags=0, sq_entries=8}) = 10<anon_inode:[io_uring]>\n"
             "9 io_uring_setup(4, 0x7ffd1234) = 11<anon_inode:[io_uring]>\n")
RINGS = ("2 rings of 256 entries, flags IORING_SETUP_NO_SQARRAY; a ring of 64 entries, flags IORING_SETUP_SQPOLL; a ring of 8 entries, no flags; "
         "a ring of 4 entries, flags not shown")


def test_the_rings_are_said_with_their_size_and_flags_and_it_stays_not_complete(watched, capfd):
    watched.trace("/mnt/client/c07/a", more=TWO_KINDS)
    assert watch() == 3
    assert said(capfd)[0] == [f"leak-check: watch NOT complete: the command {URING}: {RINGS}"]


def test_so_are_they_where_it_wrote_elsewhere(watched, capfd):
    watched.trace("/tmp/x", more=TWO_KINDS)
    assert watch() == 1
    assert said(capfd)[0][1] == f"leak-check: to note: the command {URING}: {RINGS}"


# gardener's reading of ef28ea7, its 6: a command that fails after it set up a ring

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_fails_after_setting_up_a_ring_has_the_ring_named(watched, capfd):
    watched.trace("/mnt/client/c07/a", more="9 io_uring_setup(8, {flags=0, sq_entries=8}) = 5<anon_inode:[io_uring]>\n")
    assert watch("sh", "-c", "exit 7") == 3
    assert said(capfd)[0] == [f"leak-check: to note: the command {URING}: a ring of 8 entries, no flags",
                              "leak-check: watch NOT complete: the command ended with 7, so it may not have done all its work; strace saw it write no file elsewhere"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_fails_after_a_path_not_known_does_not_say_that_it_wrote_nothing_elsewhere(watched, capfd):
    watched.trace(more='9 fchdir(5) = 0\n9 mkdir("clips", 0777) = 0\n')
    assert watch("sh", "-c", "exit 7") == 3
    assert said(capfd)[0] == ["leak-check: NOT KNOWN: clips: written in a folder that is not known",
                              "leak-check: watch NOT complete: the command ended with 7, so it may not have done all its work; 1 path may lie anywhere on this machine"]
