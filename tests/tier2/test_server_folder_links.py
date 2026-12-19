"""Tier 2: server-setup folder-links (open question 109; Squirrel, 19 December 2026): the folders /data/hf and /data/card-queue, and any others, as links to folders on /data/work, which is the disk kept
under the read-only root. The machine is an invented /proc and /data under a folder; nothing but Python's own file calls is used."""
import os

import pytest

from servertools import serverfolderlinks

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

PLAIN = "/dev/vda1 / ext4 rw,relatime 0 0\n"
WORK_DISK = "/dev/nvme1n1p1 /data/work ext4 rw,relatime 0 0\n"
HF, QUEUE = "/data/hf=/data/work/hf", "/data/card-queue=/data/work/card-queue"
NOTHING = "; nothing was changed"
NOT_A_DISK = ("/data/work is not a disk of its own: what is written there is in the memory layer, and gone at the next start; mount its disk first "
              "(to go on all the same: --work-on-the-system-disk)")


class Machine:
    def __init__(self, folder, monkeypatch):
        self.root = folder / "root"
        (self.root / "proc").mkdir(parents=True)
        (self.root / "data/work").mkdir(parents=True)
        self.mounts(PLAIN + WORK_DISK)
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(serverfolderlinks, "ROOT", self.root)

    def mounts(self, text):
        (self.root / "proc/mounts").write_text(text, encoding="utf-8")

    def path(self, name):
        return self.root / name.lstrip("/")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def run(*pairs, dry_run=False, work_on_system=False):
    return serverfolderlinks.folder_links(list(pairs), dry_run, work_on_system)


def said(*lines):
    return "".join(f"server-setup: here: folder-links: {line}\n" for line in lines)


def test_the_folders_and_the_links_are_made(machine, capfd):
    assert run(HF, QUEUE) == 0
    assert capfd.readouterr() == (said("/data/hf: made, a link to /data/work/hf (the folder is made too)",
                                       "/data/card-queue: made, a link to /data/work/card-queue (the folder is made too)", "2 made"), "")
    assert (os.readlink(machine.path("/data/hf")), os.readlink(machine.path("/data/card-queue"))) == ("/data/work/hf", "/data/work/card-queue")
    assert machine.path("/data/work/hf").is_dir() and machine.path("/data/work/card-queue").is_dir()


def test_run_again_it_changes_nothing_and_makes_no_link_inside_a_folder(machine, capfd):
    run(HF, QUEUE)
    capfd.readouterr()
    assert run(HF, QUEUE) == 0
    assert capfd.readouterr() == (said("/data/hf: a link to /data/work/hf already", "/data/card-queue: a link to /data/work/card-queue already",
                                       "nothing to do: every link is there already"), "")
    assert sorted(path.name for path in machine.path("/data/work/hf").iterdir()) == []


def test_a_folder_that_is_there_keeps_what_it_holds(machine, capfd):
    machine.path("/data/work/hf").mkdir()
    machine.path("/data/work/hf/model").write_text("kept", encoding="utf-8")
    assert run(HF, QUEUE) == 0
    assert capfd.readouterr().out == said("/data/hf: made, a link to /data/work/hf", "/data/card-queue: made, a link to /data/work/card-queue (the folder is made too)",
                                          "2 made")
    assert machine.path("/data/hf/model").read_text(encoding="utf-8") == "kept"


def test_one_made_and_one_there_already(machine, capfd):
    run(HF)
    capfd.readouterr()
    assert run(HF, QUEUE) == 0
    assert capfd.readouterr().out == said("/data/hf: a link to /data/work/hf already", "/data/card-queue: made, a link to /data/work/card-queue (the folder is made too)",
                                          "1 made, 1 there already")


def test_dry_run_says_what_would_be_made_and_makes_nothing(machine, capfd):
    assert run(HF, QUEUE, dry_run=True) == 0
    assert capfd.readouterr() == (said("/data/hf: would make, a link to /data/work/hf (and the folder)",
                                       "/data/card-queue: would make, a link to /data/work/card-queue (and the folder)", "--dry-run: nothing was changed"), "")
    assert not machine.path("/data/hf").exists() and not machine.path("/data/work/hf").exists()


def test_dry_run_where_all_is_there(machine, capfd):
    run(HF)
    capfd.readouterr()
    assert run(HF, dry_run=True) == 0
    assert capfd.readouterr().out == said("/data/hf: a link to /data/work/hf already", "nothing to do: every link is there already")


def test_the_disk_of_work_may_be_the_system_disk_if_told(machine, capfd):
    machine.mounts(PLAIN)
    assert run(HF, work_on_system=True) == 0
    assert os.readlink(machine.path("/data/hf")) == "/data/work/hf"


def refused(machine, capfd, why, *pairs, **flags):
    assert run(*pairs, **flags) == 247
    assert capfd.readouterr() == ("", f"server-setup: here: folder-links: {why}{NOTHING}\n")
    assert not machine.path("/data/hf").is_symlink() and not machine.path("/data/work/hf").exists()


def test_not_root_is_refused(machine, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    refused(machine, capfd, "it needs root: run it with sudo in front", HF)


@pytest.mark.parametrize("pair", ["/data/hf", "hf=/data/work/hf", "/data/hf=data/work/hf", "/data/hf=/data/work/../hf", "/data/hf=", "=/data/work/hf",
                                  "/data/hf=/data/work/hf/", "/data//hf=/data/work/hf", "/data/hf=/data/work/h\nf"])
def test_a_pair_that_is_not_two_whole_paths_is_refused(machine, capfd, pair):
    refused(machine, capfd, f"{pair!r} is not FROM=TO with two whole paths, such as /data/hf=/data/work/hf", pair)


@pytest.mark.parametrize("target", ["/srv/hf", "/data/work", "/data/workshop/hf"])
def test_a_folder_not_under_work_is_refused(machine, capfd, target):
    refused(machine, capfd, f"{target} is not under /data/work: a folder anywhere else is gone at the next start too", f"/data/hf={target}")


def test_a_link_from_inside_work_is_refused(machine, capfd):
    refused(machine, capfd, "/data/work/x is inside /data/work already, which is kept: no link is needed", "/data/work/x=/data/work/y")


def test_a_place_given_twice_is_refused(machine, capfd):
    refused(machine, capfd, "/data/hf is given twice", HF, "/data/hf=/data/work/other")


def test_work_that_is_not_a_disk_of_its_own_is_refused(machine, capfd):
    machine.mounts(PLAIN)
    refused(machine, capfd, NOT_A_DISK, HF)


def test_work_as_a_mount_that_is_no_disk_is_refused(machine, capfd):
    machine.mounts(PLAIN + "tmpfs /data/work tmpfs rw 0 0\n")
    refused(machine, capfd, NOT_A_DISK, HF)


def test_mounts_that_cannot_be_read_are_refused(machine, capfd):
    machine.path("/proc/mounts").unlink()
    refused(machine, capfd, "/proc/mounts cannot be read: No such file or directory", HF)


@pytest.mark.parametrize("make", [lambda path: path.mkdir(), lambda path: path.write_text("x", encoding="utf-8")])
def test_a_real_folder_or_file_in_the_place_of_a_link_is_refused(machine, capfd, make):
    make(machine.path("/data/hf"))
    assert run(HF) == 247
    assert capfd.readouterr() == ("", f"server-setup: here: folder-links: /data/hf is there, and is a real folder or file: move what it holds to /data/work/hf first{NOTHING}\n")
    assert not machine.path("/data/hf").is_symlink() and not machine.path("/data/work/hf").exists()


def test_a_link_to_somewhere_else_is_refused(machine, capfd):
    os.symlink("/data/elsewhere", machine.path("/data/hf"))
    assert run(HF) == 247
    assert capfd.readouterr() == ("", f"server-setup: here: folder-links: /data/hf is a link to /data/elsewhere, not to /data/work/hf: take it away first{NOTHING}\n")
    assert os.readlink(machine.path("/data/hf")) == "/data/elsewhere"


def test_a_file_in_the_place_of_the_folder_is_refused(machine, capfd):
    machine.path("/data/work/hf").write_text("x", encoding="utf-8")
    assert run(HF) == 247
    assert capfd.readouterr() == ("", f"server-setup: here: folder-links: /data/work/hf is a file, not a folder{NOTHING}\n")
    assert not machine.path("/data/hf").is_symlink()


def test_one_pair_wrong_makes_none(machine, capfd):
    machine.path("/data/card-queue").mkdir()
    assert run(HF, QUEUE) == 247
    assert not machine.path("/data/hf").is_symlink() and not machine.path("/data/work/hf").exists()
    assert "real folder or file" in capfd.readouterr().err


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_folder_that_cannot_be_made_says_so(machine, capfd):
    machine.path("/data/work").chmod(0o555)
    assert run(HF) == 248
    machine.path("/data/work").chmod(0o755)
    assert capfd.readouterr() == ("", "server-setup: here: folder-links: /data/work/hf cannot be made: Permission denied; what was made before is kept\n")


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_link_that_cannot_be_made_says_so_and_keeps_what_was_made(machine, capfd):
    machine.path("/data/card-queue").symlink_to("/data/work/card-queue")
    machine.path("/data/work/card-queue").mkdir()
    machine.path("/data").chmod(0o555)
    assert run(QUEUE, HF) == 248
    machine.path("/data").chmod(0o755)
    assert capfd.readouterr() == (said("/data/card-queue: a link to /data/work/card-queue already"),
                                  "server-setup: here: folder-links: /data/hf cannot be made: Permission denied; what was made before is kept\n")
    assert machine.path("/data/work/hf").is_dir()
