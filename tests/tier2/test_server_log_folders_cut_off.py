"""Tier 2: `log-folders` never leaves auditd stopped, whatever fails or stops it, says whether auditd runs, and can be run again (gardener's Request 117, point 6; PLAN.md, Settled 364). A failure between the stop and the start left no command log until somebody
started auditd, and what was moved by then had the next run refused, for ever, as "there already". The invented machine is that of the log-folders tests."""
import errno
import os
import shutil
import signal

import pytest
from test_server_log_folders import (  # noqa: F401
    AUDIT_AFTER,
    AUDIT_BEFORE,
    last,
    machine,
    run,
)

from servertools import serverlogfolders

START, ACTIVE = ("systemctl", "start", "auditd"), ("systemctl", "is-active", "--quiet", "auditd")
RUNS, NOT = "; auditd runs", "; auditd does NOT run, so no command is written down: sudo systemctl start auditd"
AUDIT, JOURNAL = "/data/work/log/audit", "/data/work/log/journal"
STOPPED = "a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended"
FLUSH = ("journalctl", "--flush")
IN_MEMORY = "; the journal, with the terminal recordings, is written in memory only and is lost at a restart: before one, run this again until it says done"


def full(monkeypatch, name, after=0):
    """The disk is full when this file is copied: what is written of it by then is there."""
    real, seen = shutil.copy2, []

    def copy(source, target, **more):
        if os.path.basename(source) == name:
            seen.append(source)
            if len(seen) > after:
                with open(target, "w", encoding="utf-8") as half:
                    half.write("type=EX")
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), os.fspath(target))
        return real(source, target, **more)
    monkeypatch.setattr(serverlogfolders.shutil, "copy2", copy)


@pytest.fixture(autouse=True)
def two_disks(monkeypatch):
    """The logs' old place and their new one are on two disks: nothing is renamed from one to the other."""
    real = os.rename

    def rename(source, target):
        if ("/var/log/" in os.fspath(source)) != ("/var/log/" in os.fspath(target)):
            raise OSError(errno.EXDEV, os.strerror(errno.EXDEV), os.fspath(source))
        return real(source, target)
    monkeypatch.setattr(os, "rename", rename)


def lines_kept(machine, folder=AUDIT):  # noqa: F811
    """Every line of the command log that is kept anywhere, once."""
    return sorted({line for place in (folder, "/var/log/audit") if machine.path(place).is_dir() for path in machine.path(place).iterdir() for line in path.read_text(encoding="utf-8").splitlines()})


def test_a_full_disk_half_way_leaves_auditd_running_and_the_logs_whole(machine, monkeypatch, capfd):  # noqa: F811
    full(monkeypatch, "audit.log.1")
    assert run() == 250
    assert capfd.readouterr().err == f"server-setup: here: log-folders: {AUDIT}/audit.log.1 cannot be written: No space left on device; what was done before it is kept: run it again{RUNS}\n"
    assert machine.calls[-2:] == [list(START), list(ACTIVE)]
    assert lines_kept(machine) == ["type=EXECVE old", "type=EXECVE one"]


def test_and_run_again_it_goes_to_its_end_and_nothing_of_the_log_is_lost(machine, monkeypatch, capfd):  # noqa: F811
    """Meanwhile auditd has written on, in a new file at the old place."""
    with monkeypatch.context() as patched:
        full(patched, "audit.log.1")
        assert run() == 250
    machine.path("/var/log/audit/audit.log").write_text("type=EXECVE two\n", encoding="utf-8")
    capfd.readouterr()
    assert run() == 0
    assert last(capfd) == "server-setup: here: log-folders: done: the log is kept on /data/work"
    assert lines_kept(machine) == ["type=EXECVE old", "type=EXECVE one", "type=EXECVE two"] and list(machine.path("/var/log/audit").iterdir()) == []
    assert all(name.startswith("audit.log") for name in os.listdir(machine.path(AUDIT))) and os.listdir(machine.path("/data/work/log")) != [] and not any(name.startswith(".") for name in os.listdir(machine.path("/data/work/log")))
    machine.calls.clear()
    assert run() == 0 and machine.calls == []


def test_a_power_cut_in_the_midst_of_a_file_is_known_for_ours_and_done_again(machine, monkeypatch):  # noqa: F811
    class PowerCut(BaseException):
        pass

    def cut(_source, target, **_more):
        with open(target, "w", encoding="utf-8") as half:
            half.write("type=EX")
        raise PowerCut
    with monkeypatch.context() as patched:
        patched.setattr(serverlogfolders.shutil, "copy2", cut)
        patched.setattr(serverlogfolders, "_logs_again", lambda: "")          # nothing of the run comes after it
        with pytest.raises(PowerCut):
            run()
    assert run() == 0
    assert lines_kept(machine) == ["type=EXECVE old", "type=EXECVE one"] and sorted(os.listdir(machine.path(AUDIT))) == ["audit.log", "audit.log.1"]


def test_what_is_there_from_somebody_else_is_refused_as_ever(machine, capfd):  # noqa: F811
    """(No run of ours was begun.)"""
    machine.path(AUDIT).mkdir(parents=True)
    machine.path(f"{AUDIT}/audit.log").write_text("another machine's\n", encoding="utf-8")
    assert run() == 249
    assert "audit.log is there already: nothing is written over a file; nothing was changed" in capfd.readouterr().err
    assert machine.calls == [] and not machine.path("/data/work/log/.log-folders-begun").exists()
    machine.path(f"{AUDIT}/audit.log").unlink()
    assert run() == 0 and not machine.path("/data/work/log/.log-folders-begun").exists()
    assert ["journalctl", "--flush"] in machine.calls


def test_the_settings_of_auditd_are_written_whole(machine, monkeypatch, capfd):  # noqa: F811
    real = serverlogfolders.Path.write_text

    def write(path, text, **more):
        if path.parent.name == "audit" and "auditd.conf" in path.name:
            real(path, "", **more)
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), os.fspath(path))
        return real(path, text, **more)
    monkeypatch.setattr(serverlogfolders.Path, "write_text", write)
    assert run() == 250
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_BEFORE and capfd.readouterr().err.endswith(f"{RUNS}\n")


def test_where_auditd_does_not_come_up_again_it_is_said(machine, monkeypatch, capfd):  # noqa: F811
    full(monkeypatch, "audit.log")
    machine.fail[ACTIVE] = 3
    assert run() == 250
    assert capfd.readouterr().err.endswith(f"{NOT}\n")


def test_a_journal_that_changes_under_the_move_does_not_stop_it(machine):  # noqa: F811
    """journald is first told to let go of its files: it writes in memory until its restart, and brings that along."""
    assert run() == 0
    order = [" ".join(call) for call in machine.calls]
    assert order == ["systemctl stop auditd", "systemctl daemon-reload", "systemctl start auditd", "journalctl --relinquish-var", "systemctl restart systemd-journald", "journalctl --flush", "systemctl is-active --quiet auditd"]
    assert machine.text("/etc/audit/auditd.conf") == AUDIT_AFTER and machine.text(f"{JOURNAL}/abc123/system.journal") == "journal bytes\n"


def test_a_journal_half_moved_is_brought_together(machine, monkeypatch):  # noqa: F811
    with monkeypatch.context() as patched:
        machine.path("/var/log/journal/abc123/user-1000.journal").write_text("more\n", encoding="utf-8")
        full(patched, "user-1000.journal")
        assert run() == 250
    machine.path("/var/log/journal/abc123").mkdir(exist_ok=True)
    machine.path("/var/log/journal/abc123/system.journal").write_text("written since\n", encoding="utf-8")
    assert run() == 0
    kept = {path.read_text(encoding="utf-8") for path in machine.path(f"{JOURNAL}/abc123").iterdir()}
    assert kept == {"journal bytes\n", "more\n", "written since\n"} and all(path.name.endswith(".journal") for path in machine.path(f"{JOURNAL}/abc123").iterdir())


# After `journalctl --relinquish-var` journald writes in memory until it is told to go back (gardener, 29 December 2026, 08:39Z)

def journal_that_does_not_move(machine, monkeypatch):  # noqa: F811
    """The disk is full when the journal's file is copied, and journald writes in memory from its "let go" on; what `--flush` does then is the test's."""
    full(monkeypatch, "system.journal")
    real = machine.run_command

    def call(argv):
        if argv[1:] == ["--relinquish-var"]:
            machine.path("/run/log/journal/abc123").mkdir(parents=True)
            machine.path("/run/log/journal/abc123/system.journal").write_text("in memory\n", encoding="utf-8")
        return real(argv)
    monkeypatch.setattr(serverlogfolders, "run_command", call)
    return call


def test_after_a_failed_move_of_the_journal_it_is_written_on_the_disk_again(machine, monkeypatch, capfd):  # noqa: F811
    call = journal_that_does_not_move(machine, monkeypatch)

    def and_back(argv):
        if tuple(argv) == FLUSH:
            shutil.rmtree(machine.path("/run/log/journal/abc123"))
        return call(argv)
    monkeypatch.setattr(serverlogfolders, "run_command", and_back)
    assert run() == 250
    assert machine.calls[-4:] == [["journalctl", "--relinquish-var"], list(FLUSH), list(START), list(ACTIVE)]
    assert capfd.readouterr().err.endswith(f"No space left on device; what was done before it is kept: run it again{RUNS}\n")
    assert machine.text("/var/log/journal/abc123/system.journal") == "journal bytes\n"


@pytest.mark.parametrize("code", [1, 0], ids=["the flush fails", "it says nothing, and the journal stays in memory"])
def test_where_the_journal_stays_in_memory_it_is_said(machine, monkeypatch, capfd, code):  # noqa: F811
    journal_that_does_not_move(machine, monkeypatch)
    machine.fail[FLUSH] = code
    assert run() == 250
    assert capfd.readouterr().err.endswith(f"run it again{IN_MEMORY}{RUNS}\n")


def test_done_is_not_said_while_the_journal_is_in_memory(machine, monkeypatch, capfd):  # noqa: F811
    """journald's restart and its flush both ended well, and it writes in memory all the same."""
    machine.path("/run/log/journal/abc123").mkdir(parents=True)
    machine.path("/run/log/journal/abc123/system.journal").write_text("in memory\n", encoding="utf-8")
    assert run() == 250
    said = capfd.readouterr()
    assert said.err == f"server-setup: here: log-folders: the log folders are on /data/work{IN_MEMORY}{RUNS}\n" and "done" not in said.out
    shutil.rmtree(machine.path("/run/log/journal/abc123"))
    assert run() == 0 and last(capfd).endswith("done: the log is kept on /data/work")


def test_the_journal_of_a_namespace_in_memory_is_no_fault(machine):  # noqa: F811
    """A service with a journal of its own keeps it beside ours, under the machine's number and its name."""
    machine.path("/run/log/journal/abc123.other").mkdir(parents=True)
    machine.path("/run/log/journal/abc123.other/system.journal").write_text("another's\n", encoding="utf-8")
    assert run() == 0


def test_a_file_is_taken_from_its_old_place_only_once_its_new_name_is_on_the_disk(machine, monkeypatch):  # noqa: F811
    """After a power cut the old disk may have the taking away, and the new one not the name, unless the folder was flushed between the two."""
    done, sync, replace, unlink = [], os.fsync, os.replace, serverlogfolders.Path.unlink

    def note(kind, real, about):
        def call(*args, **more):
            done.extend(kind for wanted in ("audit.log",) if about(args[0]) == wanted)
            return real(*args, **more)
        return call
    monkeypatch.setattr(os, "fsync", lambda number: (done.append("the folder on the disk" if os.path.isdir(f"/dev/fd/{number}") else "the file on the disk"), sync(number))[1])
    monkeypatch.setattr(os, "replace", note("its name", replace, lambda path: os.path.basename(path).replace(serverlogfolders.HALF, "")))
    monkeypatch.setattr(serverlogfolders.Path, "unlink", note("the old one gone", unlink, lambda path: path.name))
    assert run() == 0
    assert done[:4] == ["the file on the disk", "its name", "the folder on the disk", "the old one gone"]


def test_a_file_that_is_being_copied_can_be_read_by_nobody_else(machine, monkeypatch):  # noqa: F811
    """The journal's folder may be entered by every account; the file gets its own mode when it is whole."""
    source, seen, real = machine.path("/var/log/journal/abc123/system.journal"), [], shutil.copystat
    source.chmod(0o640)

    def copystat(source, target, **more):
        if serverlogfolders.HALF in os.fspath(target):
            seen.append(oct(os.stat(target).st_mode & 0o777))
        return real(source, target, **more)
    monkeypatch.setattr(shutil, "copystat", copystat)
    assert run() == 0
    assert set(seen) == {"0o600"} and machine.path(f"{JOURNAL}/abc123/system.journal").stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGHUP], ids=["Ctrl-C", "the window closed"])
def test_no_stop_cuts_it_off(machine, monkeypatch, capfd, number):  # noqa: F811
    real, old = machine.run_command, signal.signal(number, signal.default_int_handler)

    def then_a_stop(argv):
        answer = real(argv)
        signal.raise_signal(number)
        return answer
    monkeypatch.setattr(serverlogfolders, "run_command", then_a_stop)
    try:
        assert run() == 0
    except KeyboardInterrupt:
        pytest.fail("it was cut off")
    finally:
        signal.signal(number, old)
    assert capfd.readouterr().err == f"server-setup: here: log-folders: {STOPPED}\n"
