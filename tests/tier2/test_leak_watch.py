"""Tier 2: leak-check watch (PLAN.md, "leak-check watch"): a command run under a stand-in strace on an invented machine, and what is said of where it wrote, though it took it away again."""
import os
import subprocess

import pytest
from test_leak_check import LAYER, OTHERS, ROOT, machine  # noqa: F401

from servertools import leakcheck

DRIVE = "80 49 252:9 / /mnt/client/c07 rw shared:95 - ext4 /dev/mapper/c07 rw\n"
WROTE = '9 openat(AT_FDCWD</>, "{0}", O_WRONLY|O_CREAT, 0666) = 3<{0}>\n'


@pytest.fixture
def watched(machine):  # noqa: F811
    """The machine with a private drive open, and nothing written yet."""
    machine.mounts(ROOT + OTHERS + DRIVE)
    (machine.root / "mnt/client/c07").mkdir(parents=True)
    machine.trace = lambda *paths, more="": (machine.folder / "trace").write_text("".join(WROTE.format(path) for path in paths) + more, encoding="utf-8")
    machine.trace()
    return machine


def watch(*command, only=("/mnt/client/c07",)):
    places = [word for place in only for word in ("--only-in", place)]
    return leakcheck.main(["watch", *places, "--", *(command or ("true",))])


def said(capfd):
    out, err = capfd.readouterr()
    return out.splitlines(), err.splitlines()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_wrote_only_on_the_drive_passes(watched, capfd):
    watched.trace("/mnt/client/c07/a.txt", "/mnt/client/c07/b/c.txt", "/dev/null")
    assert watch() == 0
    assert said(capfd) == (["leak-check: watch passed: all 2 paths that the command wrote are in /mnt/client/c07"], [])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_written_elsewhere_and_deleted_is_named_with_where_it_lay(watched, capfd):
    watched.trace("/tmp/words.txt", "/tmp/words.txt", "/data/work/x", "/mnt/client/c07/a.txt")
    assert watch() == 1
    assert said(capfd)[0] == ["leak-check: NOT OK: /data/work/x: on a disk", "leak-check: NOT OK: /tmp/words.txt: in memory, 2 times",
                              "leak-check: watch NOT passed: the command wrote 2 paths that are not in /mnt/client/c07"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_only_begins_like_the_drive_is_not_the_drive(watched, capfd):
    watched.trace("/mnt/client/c07-other/x")
    assert watch() == 1
    assert "leak-check: NOT OK: /mnt/client/c07-other/x: on a disk" in said(capfd)[0]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_more_than_one_folder_may_be_given(watched, capfd):
    watched.trace("/mnt/client/c07/a", "/data/work/b")
    assert watch(only=("/mnt/client/c07", "/data/work")) == 0
    assert said(capfd)[0] == ["leak-check: watch passed: all 2 paths that the command wrote are in /mnt/client/c07 or /data/work"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_layer_over_the_system_disk_is_a_disk_and_what_the_kernel_shows_is_none(watched, capfd):
    watched.mounts(LAYER + OTHERS + DRIVE)
    watched.trace("/etc/x", "/proc/self/oom_score_adj", "/dev/pts/0", "/sys/kernel/y", "/dev/nvidia0", "/dev/shm/z")
    assert watch() == 1
    assert said(capfd)[0][:2] == ["leak-check: NOT OK: /dev/shm/z: in memory", "leak-check: NOT OK: /etc/x: on a disk or in the layer over it"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_wrote_nothing_passes(watched, capfd):
    assert watch() == 0
    assert said(capfd)[0] == ["leak-check: watch passed: the command wrote no file"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_made_through_a_link_counts_where_it_really_is(watched, capfd):
    os.symlink(watched.root / "tmp", watched.root / "mnt/client/c07/way")
    watched.trace(more='9 mkdirat(AT_FDCWD</>, "/mnt/client/c07/way/d", 0777) = 0\n')
    assert watch() == 1
    assert said(capfd)[0][0] == "leak-check: NOT OK: /tmp/d: in memory"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_a_sandbox_wrote_is_not_known_to_be_on_the_drive(watched, capfd):
    watched.trace("/mnt/client/c07/a", more="9 unshare(CLONE_NEWNS) = 0\n" + WROTE.format("/work/b") + WROTE.format("/mnt/client/c07/c"))
    assert watch() == 3
    assert said(capfd)[0] == ["leak-check: NOT KNOWN: /work/b: written in a sandbox, whose folders are its own",
                              "leak-check: watch NOT complete: 1 path of a sandbox may lie anywhere on this machine; the others are in /mnt/client/c07"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_command_has_its_own_output_and_its_words_are_passed_as_they_are(watched, capfd):
    assert watch("printf", "%s\n", "it's $HOME \"q\"\né", "-o", "--") == 0
    assert said(capfd)[0][:5] == ["it's $HOME \"q\"", "é", "-o", "--", "leak-check: watch passed: the command wrote no file"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_fails_is_said_and_the_watch_is_not_complete(watched, capfd):
    assert watch("sh", "-c", "exit 7") == 3
    assert said(capfd)[0] == ["leak-check: watch NOT complete: the command ended with 7, so it may not have done all its work; it wrote no file elsewhere"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_that_fails_and_wrote_elsewhere_is_1(watched, capfd):
    watched.trace("/tmp/x")
    assert watch("false") == 1
    assert said(capfd)[0] == ["leak-check: NOT OK: /tmp/x: in memory", "leak-check: to note: the command ended with 1",
                              "leak-check: watch NOT passed: the command wrote 1 path that is not in /mnt/client/c07"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_record_is_never_kept(watched, capfd):
    watched.trace("/tmp/x")
    watch()
    assert watched.left() == [] and list((watched.root / "run").iterdir()) == []
    args = (watched.folder / "strace.args").read_text(encoding="utf-8").splitlines()
    assert args[:3] == ["-f", "-y", "-qq"] and args[-2:] == ["--", "true"]
    assert args[args.index("-o") + 1].startswith(str(watched.root / "run/leak-check-"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_long_record_does_not_block(watched, capfd):
    watched.trace(*(f"/mnt/client/c07/{number:06}" for number in range(20000)))
    assert watch() == 0
    assert "all 20000 paths" in said(capfd)[0][0]


# refused, with nothing run

def refused(capfd, code, words):
    out, err = said(capfd)
    assert (code, out, err) == (4, [], [f"leak-check: {words}; nothing was looked at"])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_strace_is_refused(watched, capfd, monkeypatch):
    monkeypatch.setenv("PATH", str(watched.folder / "empty"))
    refused(capfd, watch(), "strace is not on this machine: it is in Ubuntu's package strace")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_strace_that_could_not_begin_is_not_taken_for_a_pass(watched, capfd):
    (watched.folder / "strace.err").write_text("strace: ptrace(PTRACE_TRACEME): Operation not permitted\n", encoding="utf-8")
    assert watch() == 3
    assert said(capfd)[0] == ["leak-check: watch NOT complete: strace gave no record, so nothing is known of what the command wrote"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("only, words", [(("mnt",), "--only-in: 'mnt' is not a whole path"), (("/nowhere",), "--only-in: /nowhere is not there"), (("/",), "--only-in: / is the whole machine")])
def test_a_folder_that_is_none_is_refused(watched, capfd, only, words):
    refused(capfd, watch(only=only), words)


@pytest.mark.parametrize("args", [["watch"], ["watch", "--only-in", "/tmp"], ["watch", "--only-in", "/tmp", "--"], ["watch", "--", "true"], ["watch", "--only", "/tmp", "--", "true"]])
def test_wrong_arguments_are_2(watched, args):
    assert leakcheck.main(args) == 2


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_user_who_is_not_root_is_refused(watched, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    refused(capfd, watch(), "it needs root: run it with sudo in front")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_help_names_it(capfd):
    assert leakcheck.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert "leak-check watch --only-in FOLDER [--only-in FOLDER]... -- COMMAND" in out and "watch: the command wrote elsewhere" in out


def test_the_stand_in_is_a_file_that_runs(watched):
    done = subprocess.run(["strace", "-o", str(watched.folder / "out"), "--", "echo", "hi"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout) == (0, "hi\n")
