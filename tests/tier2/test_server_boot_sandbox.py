"""Tier 2: server-boot add --sandbox SET (model-manager's Request 49, item 2; PLAN.md, "server-boot mount, server-boot add --sandbox, card's
SANDBOX= and run --no-output", and open question 119): the unit of a program gets systemd's sandbox, and its output goes to the memory disk.

The set is read by servertools/sandboxset.py from `/etc/card-sandbox/SET.conf` (tests/tier1/test_sandbox_set.py), here in a place of the
invented machine's own (sandboxset.SET_FOLDER). The memory disk is a server-boot mount (a unit file the first line of which says so; the
stand-in systemctl says it is active unless a test says otherwise). The properties are the fixed lines of sandboxset.properties. The machine,
its stand-in systemctl and the helpers are those of test_server_boot.py. `Program` gains a last field, `sandbox`, None by default."""
import os

import pytest
from conftest import STUBS
from test_server_boot import (
    AGAIN,
    ENDED,
    LAYER,
    LOG,
    PAGE,
    PROGRAM,
    RUNNING,
    SINCE,
    STOPPED,
    UNITS,
    Machine,
    page,
)

from servertools import (
    serverboot,
    serverbootbase,
    serverbootlog,
    servernetworkoff,
    typed,
)

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


SET = "MEMORY=/run/casual\nALLOW=/data/work/model-manager-tools/cache\nALLOW=/data/card-queue\nALLOW=/data/hf/modules\n"
MOUNT_UNIT = '# server-boot mount {"path": "/run/casual", "size": "4G", "mode": "0700", "owner": "root"}\n[Mount]\nWhere=/run/casual\n'
MEMORY_LOG = "run/casual/in-house-tools-page.log"
WHY = typed.line("server-boot", "--here", "mount", "status", "--path", "/run/casual")
SANDBOX_LINES = """\
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
PrivateDevices=no
ReadWritePaths=/run/casual /data/work/model-manager-tools/cache /data/card-queue /data/hf/modules
"""
UNIT = r"""# server-boot {"who": "in-house-tools", "name": "page", "user": "nobody", "folder": "/data/work/in-house-tools", "program": ["/opt/in-house-tools/current/page", "--port", "8190"], "sandbox": "casual", "memory": "/run/casual"}
# Written by server-tools' server-boot add: take it away with server-boot remove.
[Unit]
Description=server-boot: in-house-tools/page
RequiresMountsFor=/data/work /run/casual
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
User=nobody
WorkingDirectory=/data/work/in-house-tools
Environment="SERVER_BOOT_LOG=/run/casual/in-house-tools-page.log"
ExecStart="/bin/sh" "-c" "log=$$SERVER_BOOT_LOG; unset SERVER_BOOT_LOG; if [ -n \"$$log\" ]; then exec >> \"$$log\" 2>&1 || exit 1; fi; exec \"$$@\"" "sh" "/opt/in-house-tools/current/page" "--port" "8190"
Restart=always
RestartSec=5
TimeoutStopSec=30
""" + SANDBOX_LINES + """\
StandardOutput=journal
StandardError=inherit

[Install]
WantedBy=multi-user.target
"""


def said(verb, *lines, name="in-house-tools/page"):
    return "".join(f"server-boot: {verb}: {name}: {line}\n" for line in lines)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    from servertools import sandboxset
    found = Machine(tmp_path)
    for path in ("etc/card-sandbox", "data/work/model-manager-tools/cache", "data/card-queue", "data/hf/modules"):
        (found.root / path).mkdir(parents=True)
    found.write("etc/card-sandbox/casual.conf", SET).chmod(0o644)
    found.write(f"{UNITS}/run-casual.mount", MOUNT_UNIT)
    monkeypatch.setattr(sandboxset, "SET_FOLDER", found.root / "etc/card-sandbox")
    monkeypatch.setenv("BOOT_TEST_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{STUBS / 'boot'}:/usr/bin:/bin")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverbootbase, "ROOT", found.root)
    monkeypatch.setattr(servernetworkoff, "ROOT", found.root)
    monkeypatch.setattr(os, "fchown", found.give)
    monkeypatch.setattr(serverbootlog, "facts_of", found.facts, raising=False)
    monkeypatch.setattr(serverboot, "sleep", found.slept.append, raising=False)
    return found


def sandboxed(**changed):
    return page(sandbox="casual", **changed)


@pytest.fixture
def added(machine, capfd):
    """The machine with in-house-tools/page added in the sandbox and running, and nothing said or called yet."""
    assert serverboot.add(sandboxed(), False) == 0
    capfd.readouterr()
    machine.calls()
    machine.slept.clear()
    return machine


# add

def test_add_writes_a_unit_with_the_sandbox_and_the_output_in_memory(machine, capfd):
    assert serverboot.add(sandboxed(), False) == 0
    assert capfd.readouterr() == (said(
        "add", f"wrote /{UNITS}/{PAGE}: it starts with the machine, as nobody, in /data/work/in-house-tools, "
        f"sandboxed by casual (it may write only in /run/casual and where its set allows): {PROGRAM} --port 8190",
        "its output goes to /run/casual/in-house-tools-page.log (memory: gone when the machine stops)", SINCE), "")
    assert machine.unit().read_text(encoding="utf-8") == UNIT
    assert machine.calls() == ["daemon-reload", f"enable --now {PAGE}"]


def test_nothing_is_made_on_the_work_disk_for_the_output(machine):
    assert serverboot.add(sandboxed(), False) == 0
    assert not (machine.root / "data/work/in-house-tools/boot").exists()


def test_a_sandboxed_program_needs_no_folder_of_its_own_on_the_work_disk(machine):
    assert serverboot.add(sandboxed(who="newproject", folder="/data/work/in-house-tools"), False) == 0
    assert (machine.root / UNITS / "server-boot-newproject.page.service").exists()
    assert not (machine.root / "data/work/newproject").exists()


def test_without_a_sandbox_the_unit_is_as_it_was(machine):
    assert serverboot.add(page(), False) == 0
    text = machine.unit().read_text(encoding="utf-8")
    assert "ProtectSystem" not in text and "/run/casual" not in text
    assert 'Environment="SERVER_BOOT_LOG=/data/work/in-house-tools/boot/page.log"' in text
    assert (machine.root / "data/work/in-house-tools/boot").is_dir()


def test_dry_run_shows_the_unit_and_changes_nothing(machine, capfd):
    assert serverboot.add(sandboxed(), True) == 0
    assert capfd.readouterr() == (said("add", f"would write /{UNITS}/{PAGE}:") + UNIT + said("add", "--dry-run: nothing was changed"), "")
    assert not machine.unit().exists()
    assert machine.calls() == []


def test_the_set_is_read_afresh_at_each_add(machine):
    machine.write("etc/card-sandbox/casual.conf", "MEMORY=/run/casual\n").chmod(0o644)
    assert serverboot.add(sandboxed(), False) == 0
    assert "ReadWritePaths=/run/casual\n" in machine.unit().read_text(encoding="utf-8")


# add: what it refuses

def refused(capfd, words):
    assert capfd.readouterr() == ("", said("add", f"{words}; nothing was changed"))


def test_a_set_with_no_file_is_refused(machine, capfd):
    (machine.root / "etc/card-sandbox/casual.conf").unlink()
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, f"sandbox set casual: there is no file {machine.root}/etc/card-sandbox/casual.conf: write one, with MEMORY=/run/NAME "
                   "and an ALLOW=PATH line for each path that may be written besides")
    assert not machine.unit().exists()
    assert machine.calls() == []


def test_a_set_that_is_wrong_is_refused_naming_its_line(machine, capfd):
    machine.write("etc/card-sandbox/casual.conf", "MEMORY=/run/casual\nCOLOUR=red\n").chmod(0o644)
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, "sandbox set casual: casual.conf line 2: unknown setting 'COLOUR': a set has MEMORY and ALLOW")
    assert not machine.unit().exists()


def test_a_set_file_others_can_write_is_refused(machine, capfd):
    (machine.root / "etc/card-sandbox/casual.conf").chmod(0o666)
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, "sandbox set casual: casual.conf can be written by others than the user running this: no set is read from it")


@WAITING
def test_a_memory_disk_that_server_boot_did_not_add_is_refused(machine, capfd):
    (machine.root / UNITS / "run-casual.mount").unlink()
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, f"/run/casual is not a memory disk added by server-boot: add it first ({typed.line('server-boot', '--here', 'mount', 'add', '--help')} says how)")
    assert not machine.unit().exists()


@WAITING
def test_a_mount_unit_that_is_not_ours_is_not_a_memory_disk(machine, capfd):
    machine.write(f"{UNITS}/run-casual.mount", "[Mount]\nWhere=/run/casual\n")
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, f"/run/casual is not a memory disk added by server-boot: add it first ({typed.line('server-boot', '--here', 'mount', 'add', '--help')} says how)")


@WAITING
def test_a_memory_disk_that_is_not_mounted_is_refused(machine, capfd):
    machine.shows("ActiveState=inactive\nSubState=dead\n", "run-casual.mount")
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, f"/run/casual is not mounted (systemd says inactive): {WHY} says why")
    assert not machine.unit().exists()
    assert machine.calls() == []


def test_an_allowed_path_that_is_not_there_is_refused(machine, capfd):
    (machine.root / "data/card-queue").rmdir()
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, "casual's ALLOW /data/card-queue is not there on this machine: make it, or take it out of casual.conf")
    assert not machine.unit().exists()


def test_an_allowed_path_that_is_a_file_is_refused(machine, capfd):
    (machine.root / "data/card-queue").rmdir()
    machine.write("data/card-queue", "x")
    assert serverboot.add(sandboxed(), False) == 247
    refused(capfd, "casual's ALLOW /data/card-queue is not there on this machine: make it, or take it out of casual.conf")


def test_dry_run_refuses_what_a_real_run_would(machine, capfd):
    (machine.root / "etc/card-sandbox/casual.conf").unlink()
    assert serverboot.add(sandboxed(), True) == 247
    assert capfd.readouterr().out == ""


def test_under_a_layer_in_memory_it_is_refused_as_before(machine, capfd):
    machine.write("proc/mounts", LAYER)
    assert serverboot.add(sandboxed(), False) == 247
    assert "read-only under a layer in memory" in capfd.readouterr().err


# status, log, start, restart, remove

def test_status_says_the_sandbox_and_where_the_output_is(added, capfd):
    assert serverboot.status("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said(
        "status", SINCE, f"starts with the machine, as nobody, in /data/work/in-house-tools: {PROGRAM} --port 8190",
        "sandboxed by casual: it may write only in the memory disk /run/casual and where its set allows",
        "its output goes to /run/casual/in-house-tools-page.log (memory: gone when the machine stops)"), "")


def test_status_of_a_program_that_is_not_sandboxed_is_as_before(machine, capfd):
    assert serverboot.add(page(), False) == 0
    machine.calls()
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    assert "sandboxed" not in capfd.readouterr().out


@WAITING
def test_status_of_a_stopped_program_whose_memory_disk_is_not_mounted_says_so(added, capfd):
    added.shows(STOPPED, PAGE)
    added.shows("ActiveState=failed\nSubState=failed\n", "run-casual.mount")
    assert serverboot.status("in-house-tools", "page") == 250
    assert capfd.readouterr().out.splitlines()[0] == (
        "server-boot: status: in-house-tools/page: not running: /run/casual is not mounted, so this was not started: "
        f"{WHY} says why, then {AGAIN}")


def test_log_gives_the_end_of_the_output_in_memory(added, capfd):
    added.write(MEMORY_LOG, "one\ntwo\nthree\n")
    assert serverboot.log("in-house-tools", "page", 2) == 0
    assert capfd.readouterr() == ("two\nthree\n", "")
    assert not (added.root / LOG).exists()


def test_log_before_anything_was_written_says_so(added, capfd):
    assert serverboot.log("in-house-tools", "page", 20) == 0
    assert capfd.readouterr() == ("", said("log", "it has written nothing yet"))


@WAITING
def test_a_start_that_fails_with_the_memory_disk_gone_says_what_to_do(added, capfd):
    added.shows(STOPPED, PAGE)
    added.fails("start", "Failed to start: dependency failed")
    added.shows("ActiveState=failed\nSubState=failed\n", "run-casual.mount")
    assert serverboot.start("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said(
        "start", f"/run/casual is not mounted, so this was not started: {WHY} says why, "
        f"then {AGAIN}"))


@WAITING
def test_a_restart_that_fails_with_the_memory_disk_gone_says_what_to_do(added, capfd):
    added.fails("restart", "Failed to restart: dependency failed")
    added.shows("ActiveState=failed\nSubState=failed\n", "run-casual.mount")
    assert serverboot.restart("in-house-tools", "page") == 248
    assert capfd.readouterr().err == said(
        "restart", f"/run/casual is not mounted, so this was not started: {WHY} says why, "
        f"then {AGAIN}")


def test_a_program_that_ends_at_once_points_to_its_output_in_memory(machine, capfd):
    machine.starts_as(ENDED)
    assert serverboot.add(sandboxed(), False) == 250
    err = capfd.readouterr().err
    assert err.endswith("; its output: /run/casual/in-house-tools-page.log\n")


def test_remove_keeps_the_output_in_memory_until_the_machine_stops(added, capfd):
    added.write(MEMORY_LOG, "kept\n")
    assert serverboot.remove("in-house-tools", "page", False) == 0
    assert capfd.readouterr() == (said(
        "remove", f"took away /{UNITS}/{PAGE}: it is stopped, and starts with the machine no more",
        "its output is kept until the machine's next stop: /run/casual/in-house-tools-page.log"), "")
    assert (added.root / MEMORY_LOG).read_text(encoding="utf-8") == "kept\n"
    assert not added.unit().exists()


def test_a_unit_of_an_older_server_boot_has_no_sandbox_and_is_read_as_before(machine, capfd):
    machine.write(f"{UNITS}/{PAGE}", '# server-boot {"who": "in-house-tools", "name": "page", "user": "nobody", "folder": "/data/work/in-house-tools", '
                  '"program": ["/opt/in-house-tools/current/page"]}\n[Service]\n')
    machine.shows(RUNNING, PAGE)
    assert serverboot.status("in-house-tools", "page") == 0
    out = capfd.readouterr().out
    assert "sandboxed" not in out
    assert f"its output goes to /{LOG}" in out
