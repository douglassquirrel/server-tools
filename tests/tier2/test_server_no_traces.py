"""Tier 2: server-setup no-traces (PLAN.md, Settled 178): nothing in memory reaches the disk by itself: no swap, no sleep, no core dumps, no shell history, /tmp and /var/tmp
in memory. The machine is the invented one of the read-only tests, with stand-ins for GRUB's programs (tests/stubs/readonly)."""
import os

import pytest
from test_server_read_only import LAYER, PLAIN, REAL, Machine

from servertools import serverbox, servernotraces, serverreadonly, serversetup, typed

GRUB = "etc/default/grub.d/80-server-tools-no-traces.cfg"
SLEEP = "etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf"
SYSCTL = "etc/sysctl.d/90-server-tools-no-traces.conf"
APPORT = "etc/systemd/system/apport.service.d/90-server-tools-no-traces.conf"
KDUMP = "etc/systemd/system/kdump-tools.service.d/90-server-tools-no-traces.conf"
SWITCH = "etc/default/apport"
MOUNT = "etc/systemd/system/var-tmp.mount"
LINK = "etc/systemd/system/local-fs.target.wants/var-tmp.mount"
BASHRC = "etc/bash.bashrc"
WHOLE = {GRUB: "swap stays off, whatever /etc/fstab says", SLEEP: "no sleep and no hibernation", SYSCTL: "core dumps are thrown away",
         APPORT: "Ubuntu's crash reports (apport) are not started", KDUMP: "the kernel's own crash dump (kdump-tools) is not started", MOUNT: "/var/tmp is in memory",
         LINK: "and so from every start on"}
BLOCKS = {SWITCH: "no crash reports of Python programs", BASHRC: "bash keeps no history, and hands a mistyped word to no program"}
BEGIN = "# server-tools' server-setup no-traces: begin (no-traces off takes these lines out)\n"
END = "# server-tools' server-setup no-traces: end\n"
CONFIG = "boot/grub/grub.cfg"
IN_MEMORY = "tmpfs /tmp tmpfs rw,nosuid,nodev 0 0\ntmpfs /var/tmp tmpfs rw,nosuid,nodev 0 0\n"
RESTART = f"restart now: sudo reboot; then: {typed.line('server-setup', 'no-traces', 'status', '--here')}"
ON = [*(f"{{0}} /{path}: {what}" for path, what in list(WHOLE.items())[:5]), f"{{1}} /{SWITCH}: {BLOCKS[SWITCH]}", *(f"{{0}} /{path}: {WHOLE[path]}" for path in (MOUNT, LINK)),
      f"{{1}} /{BASHRC}: {BLOCKS[BASHRC]}"]


@pytest.fixture
def machine(tmp_path, monkeypatch):
    found = Machine(tmp_path, monkeypatch)
    monkeypatch.setattr(serverreadonly, "ROOT", found.root)
    found.write(BASHRC, "# System-wide .bashrc\nshopt -s checkwinsize\n")
    found.write(SWITCH, "enabled=1\n")
    found.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n")
    found.write("proc/sys/kernel/core_pattern", "|/usr/share/apport/apport -p%p -- %E\n")
    found.write("sys/kernel/kexec_crash_loaded", "0\n")
    yield found
    for folder in found.root.rglob("grub.d"):
        folder.chmod(0o755)


def no_traces(*args):
    return serversetup.main(["no-traces", *args, "--here"])


def said(*lines, verb):
    return "".join(f"server-setup: here: no-traces {verb}: {line}\n" for line in lines)


def everything(machine):
    """Every file and link of the machine with what it holds."""
    return {str(path.relative_to(machine.root)): os.readlink(path) if path.is_symlink() else path.read_text(encoding="utf-8")
            for path in sorted(machine.root.rglob("*")) if path.is_symlink() or path.is_file()}


def started(machine):
    """The machine once it has started with the settings on."""
    machine.mounts(PLAIN + IN_MEMORY)
    machine.write("proc/sys/kernel/core_pattern", "|/bin/false\n")


# On

def test_on_writes_every_setting_and_says_what_each_is_for(machine, capfd):
    assert no_traces("on") == 0
    assert capfd.readouterr() == (said(*(line.format("wrote", "added to") for line in ON), "made GRUB's settings anew", RESTART, verb="on"), "")
    assert machine.calls() == ["update-grub "]
    assert "systemd.swap=0" in machine.read(CONFIG)


def settings_of(machine, path):
    """The lines of a file that are not comments."""
    return [line for line in machine.read(path).splitlines() if line and not line.startswith("#")]


def test_what_each_file_holds(machine):
    no_traces("on")
    assert settings_of(machine, GRUB) == ['GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT systemd.swap=0"']
    assert settings_of(machine, SLEEP) == ["[Sleep]", "AllowSuspend=no", "AllowHibernation=no", "AllowSuspendThenHibernate=no", "AllowHybridSleep=no"]
    assert settings_of(machine, SYSCTL) == ["kernel.core_pattern = |/bin/false", "fs.suid_dumpable = 0"]
    assert settings_of(machine, APPORT) == settings_of(machine, KDUMP) == ["[Unit]", f"ConditionPathExists=!/{SYSCTL}"]
    assert settings_of(machine, MOUNT) == ["[Unit]", "Description=/var/tmp in memory", "DefaultDependencies=no", "Conflicts=umount.target", "Before=local-fs.target umount.target",
                                           "After=swap.target", "[Mount]", "What=tmpfs", "Where=/var/tmp", "Type=tmpfs",
                                           "Options=mode=1777,strictatime,nosuid,nodev,size=50%%,nr_inodes=1m"]
    assert os.readlink(machine.root / LINK) == "../var-tmp.mount"
    for path in (GRUB, SLEEP, SYSCTL, APPORT, KDUMP, MOUNT):
        assert machine.read(path).startswith("# server-tools' server-setup no-traces on: ")


def test_the_files_of_others_keep_what_they_hold_and_get_our_lines_at_the_end(machine):
    no_traces("on")
    assert machine.read(BASHRC) == f"# System-wide .bashrc\nshopt -s checkwinsize\n{BEGIN}unset HISTFILE\nunset -f command_not_found_handle\n{END}"
    assert machine.read(SWITCH) == f"enabled=1\n{BEGIN}enabled=0\n{END}"


def test_a_file_without_a_last_newline_gets_one_first(machine):
    machine.write(BASHRC, "shopt -s checkwinsize")
    no_traces("on")
    assert machine.read(BASHRC) == f"shopt -s checkwinsize\n{BEGIN}unset HISTFILE\nunset -f command_not_found_handle\n{END}"


def test_a_file_of_others_that_is_a_link_keeps_what_it_holds(machine):
    machine.write("etc/shared/bashrc", "shopt -s checkwinsize\n")
    (machine.root / BASHRC).unlink()
    os.symlink("shared/bashrc", machine.root / BASHRC)
    assert no_traces("on") == 0
    assert machine.read("etc/shared/bashrc") == f"shopt -s checkwinsize\n{BEGIN}unset HISTFILE\nunset -f command_not_found_handle\n{END}"
    assert no_traces("off") == 0
    assert machine.read("etc/shared/bashrc") == "shopt -s checkwinsize\n" and (machine.root / BASHRC).is_symlink()


def test_on_twice_changes_nothing_the_second_time(machine, capfd):
    no_traces("on")
    before = everything(machine)
    capfd.readouterr()
    assert no_traces("on") == 0
    assert capfd.readouterr() == (said("nothing to do: it is all set already", verb="on"), "")
    assert everything(machine) == before


def test_on_again_sets_only_what_is_missing(machine, capfd):
    no_traces("on")
    (machine.root / SLEEP).unlink()
    capfd.readouterr()
    assert no_traces("on") == 0
    assert capfd.readouterr().out == said(f"wrote /{SLEEP}: {WHOLE[SLEEP]}", RESTART, verb="on")


def test_our_own_file_with_other_words_is_written_anew(machine, capfd):
    no_traces("on")
    right = machine.read(SLEEP)
    machine.write(SLEEP, right.replace("AllowSuspend=no", "AllowSuspend=yes"))
    capfd.readouterr()
    assert no_traces("on") == 0
    assert capfd.readouterr().out == said(f"wrote /{SLEEP}: {WHOLE[SLEEP]}", RESTART, verb="on")
    assert machine.read(SLEEP) == right


def test_our_lines_with_other_words_are_put_right(machine):
    no_traces("on")
    right = machine.read(BASHRC)
    machine.write(BASHRC, right.replace("unset HISTFILE", "true"))
    assert no_traces("on") == 0
    assert machine.read(BASHRC) == right


def test_a_machine_without_apport_has_no_switch_to_turn(machine, capfd):
    (machine.root / SWITCH).unlink()
    assert no_traces("on") == 0
    out = capfd.readouterr().out
    assert f"/{SWITCH}" not in out and f"added to /{BASHRC}" in out
    assert not (machine.root / SWITCH).exists()
    assert no_traces("on") == 0
    assert capfd.readouterr().out == said("nothing to do: it is all set already", verb="on")


def test_dry_run_says_it_all_and_changes_nothing(machine, capfd):
    before = everything(machine)
    assert no_traces("on", "--dry-run") == 0
    assert capfd.readouterr() == (said(*(line.format("would write", "would add to") for line in ON), "would make GRUB's settings anew", "--dry-run: nothing was changed",
                                       verb="on"), "")
    assert everything(machine) == before and machine.calls() == []


def refused(machine, capfd, verb, why, *flags):
    before = everything(machine)
    assert no_traces(verb, *flags) == 252
    assert capfd.readouterr() == ("", f"server-setup: here: no-traces {verb}: {why}; nothing was changed\n")
    assert everything(machine) == before and machine.calls() == []


@pytest.mark.parametrize("verb", ["on", "off"])
def test_not_root_is_refused(machine, capfd, monkeypatch, verb):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    refused(machine, capfd, verb, "it needs root: run it with sudo in front")


@pytest.mark.parametrize("verb", ["on", "off"])
@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_under_the_read_only_system_disk_it_is_refused(machine, capfd, verb, flags):
    no_traces("on")
    (machine.folder / "calls").unlink()
    (machine.root / SLEEP).unlink()
    machine.mounts(LAYER)
    capfd.readouterr()
    refused(machine, capfd, verb, f"the system disk is read-only, so this would be gone at the next start: run {typed.line('server-setup', 'read-only', 'off', '--here')} and restart first", *flags)


@pytest.mark.parametrize("path", [GRUB, SLEEP, SYSCTL, APPORT, KDUMP, MOUNT, LINK])
def test_a_file_of_the_same_name_that_is_not_ours_is_refused(machine, capfd, path):
    machine.write(path, "[Mount]\nWhat=/dev/sdb1\n")
    refused(machine, capfd, "on", f"/{path} is there, and is not ours: move it away first")


def test_a_link_to_somewhere_else_is_refused(machine, capfd):
    (machine.root / MOUNT).parent.mkdir(parents=True)
    os.symlink("/dev/null", machine.root / MOUNT)
    refused(machine, capfd, "on", f"/{MOUNT} is there, and is not ours: move it away first")


def test_mounts_that_cannot_be_read_are_refused(machine, capfd):
    (machine.root / "proc/mounts").unlink()
    refused(machine, capfd, "on", "/proc/mounts cannot be read: No such file or directory")


def test_no_bash_settings_to_add_to_is_refused(machine, capfd):
    (machine.root / BASHRC).unlink()
    refused(machine, capfd, "on", f"/{BASHRC} cannot be read: No such file or directory")


def test_grub_that_fails_is_said_and_the_next_run_goes_on_from_there(machine, capfd):
    machine.fails("update-grub", "update-grub: no room on /boot")
    assert no_traces("on") == 253
    heard = capfd.readouterr()
    assert heard.out == said(*(line.format("wrote", "added to") for line in ON), verb="on")
    assert heard.err == "server-setup: here: no-traces on: update-grub: no room on /boot; what was done before it is kept: run it again\n"
    (machine.folder / "update-grub.code").unlink()
    assert no_traces("on") == 0
    assert capfd.readouterr().out == said("made GRUB's settings anew", RESTART, verb="on")


def test_grub_that_does_not_take_it_is_said(machine, capfd):
    (machine.folder / "no-take").write_text("", encoding="utf-8")
    assert no_traces("on") == 253
    assert capfd.readouterr().err == ("server-setup: here: no-traces on: GRUB's settings do not have systemd.swap=0 after update-grub; what was done before it is kept: run it "
                                      "again\n")


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_file_that_cannot_be_written_is_said(machine, capfd):
    (machine.root / "etc/sysctl.d").mkdir()
    (machine.root / "etc/sysctl.d").chmod(0o555)
    assert no_traces("on") == 253
    (machine.root / "etc/sysctl.d").chmod(0o755)
    heard = capfd.readouterr()
    assert heard.out == said(*(line.format("wrote", "") for line in ON[:2]), verb="on")
    assert heard.err == f"server-setup: here: no-traces on: /{SYSCTL} cannot be written: Permission denied; what was done before it is kept: run it again\n"


# Off

def test_off_takes_away_all_that_on_did_and_nothing_else(machine, capfd):
    before = everything(machine)
    no_traces("on")
    capfd.readouterr()
    assert no_traces("off") == 0
    took = [line.partition(": ")[0].format("took away", "took our lines out of") for line in ON]
    assert capfd.readouterr() == (said(*took, "made GRUB's settings anew", "restart now: sudo reboot", verb="off"), "")
    after = everything(machine)
    for made in (after, before):
        made.pop(CONFIG)
    assert after == before
    assert "systemd.swap=0" not in machine.read(CONFIG)


def test_off_dry_run_changes_nothing(machine, capfd):
    no_traces("on")
    before = everything(machine)
    capfd.readouterr()
    assert no_traces("off", "--dry-run") == 0
    would = [line.partition(": ")[0].format("would take away", "would take our lines out of") for line in ON]
    assert capfd.readouterr().out == said(*would, "would make GRUB's settings anew", "--dry-run: nothing was changed", verb="off")
    assert everything(machine) == before


def test_off_where_nothing_is_set(machine, capfd):
    machine.write(MOUNT, "[Mount]\nWhat=/dev/sdb1\n")
    before = everything(machine)
    assert no_traces("off") == 0
    assert capfd.readouterr().out == said("nothing to do: none of it is set", verb="off")
    assert everything(machine) == before and machine.calls() == []


def test_off_when_grub_fails_is_run_again(machine, capfd):
    no_traces("on")
    machine.fails("update-grub", "update-grub: no room on /boot")
    capfd.readouterr()
    assert no_traces("off") == 253
    assert capfd.readouterr().err == "server-setup: here: no-traces off: update-grub: no room on /boot; what was done before it is kept: run it again\n"
    (machine.folder / "update-grub.code").unlink()
    assert no_traces("off") == 0
    assert capfd.readouterr().out == said("made GRUB's settings anew", "restart now: sudo reboot", verb="off")


# Status

WELL = ["ok: swap: none (expected none)", "ok: sleep and hibernation: refused (expected refused)", "ok: core dumps: thrown away (expected thrown away)",
        "ok: the kernel's own crash dump: not loaded (expected not loaded)", "ok: bash history: not kept (expected not kept)", "ok: /tmp: in memory (expected in memory)",
        "ok: /var/tmp: in memory (expected in memory)", "ok: the next start: all of it set (expected all of it set)"]


def status_with(machine, capfd, at, line):
    """Status says this line in place of the one there, and is not passed."""
    capfd.readouterr()
    assert no_traces("status") == 254
    lines = [*WELL]
    lines[at] = line
    assert capfd.readouterr() == (said(*lines, "no-traces status NOT passed: 1 not ok, 7 ok, 0 to note", verb="status"), "")


def test_status_when_all_is_well(machine, capfd):
    no_traces("on")
    started(machine)
    capfd.readouterr()
    assert no_traces("status") == 0
    assert capfd.readouterr() == (said(*WELL, "no-traces status passed: 8 ok, 0 to note", verb="status"), "")


def test_status_under_the_read_only_system_disk_looks_at_the_real_one(machine, capfd):
    no_traces("on")
    started(machine)
    for path, text in everything(machine).items():
        if path.startswith("etc/") and path != LINK:
            machine.write(f"{REAL}/{path}", text)
    (machine.root / REAL / LINK).parent.mkdir(parents=True)
    os.symlink("../var-tmp.mount", machine.root / REAL / LINK)
    (machine.root / SYSCTL).unlink()
    machine.mounts(LAYER + IN_MEMORY)
    capfd.readouterr()
    assert no_traces("status") == 0
    (machine.root / REAL / SYSCTL).unlink()
    status_with(machine, capfd, 7, f"NOT OK: the next start: not set: /{SYSCTL} (expected all of it set)")


def test_status_before_the_restart(machine, capfd):
    no_traces("on")
    machine.mounts(PLAIN)
    capfd.readouterr()
    assert no_traces("status") == 254
    out = capfd.readouterr().out
    assert "NOT OK: core dumps: go to |/usr/share/apport/apport -p%p -- %E (expected thrown away)" in out
    assert "NOT OK: /var/tmp: on the disk (expected in memory)" in out
    assert WELL[7] in out


def test_status_on_a_machine_with_none_of_it(machine, capfd):
    assert no_traces("status") == 254
    out = capfd.readouterr().out
    assert "NOT OK: sleep and hibernation: not refused (expected refused)" in out
    assert "NOT OK: bash history: kept (expected not kept)" in out
    assert (f"NOT OK: the next start: not set: {', '.join('/' + path for path in (GRUB, SLEEP, SYSCTL, APPORT, KDUMP, SWITCH, MOUNT, LINK, BASHRC))}, GRUB's settings "
            "(expected all of it set)") in out


def test_status_with_swap_in_use(machine, capfd):
    no_traces("on")
    started(machine)
    machine.write("proc/swaps", "Filename\tType\tSize\tUsed\tPriority\n/swap.img file 4194300 0 -2\n/dev/nvme0n1p3 partition 8388604 12 -3\n")
    status_with(machine, capfd, 0, "NOT OK: swap: /swap.img, /dev/nvme0n1p3 (expected none)")


def test_status_with_the_kernels_crash_dump_loaded(machine, capfd):
    no_traces("on")
    started(machine)
    machine.write("sys/kernel/kexec_crash_loaded", "1\n")
    status_with(machine, capfd, 3, "NOT OK: the kernel's own crash dump: loaded: it writes memory to /var/crash when the kernel fails (expected not loaded)")


def test_status_on_a_kernel_with_no_crash_dump_at_all(machine):
    no_traces("on")
    started(machine)
    (machine.root / "sys/kernel/kexec_crash_loaded").unlink()
    assert no_traces("status") == 0


def test_status_when_a_disk_is_mounted_over_tmp(machine, capfd):
    no_traces("on")
    started(machine)
    machine.mounts(PLAIN + IN_MEMORY + "/dev/nvme1n1p1 /tmp ext4 rw 0 0\n")
    status_with(machine, capfd, 5, "NOT OK: /tmp: on the disk (expected in memory)")


def test_status_when_grub_has_not_taken_it(machine, capfd):
    no_traces("on")
    started(machine)
    machine.write(CONFIG, "linux /vmlinuz root=UUID=1 ro quiet\n")
    status_with(machine, capfd, 7, "NOT OK: the next start: not set: GRUB's settings (expected all of it set)")


@pytest.mark.parametrize("path", ["proc/swaps", "proc/sys/kernel/core_pattern", "proc/mounts"])
def test_status_that_cannot_read_says_so(machine, capfd, path):
    no_traces("on")
    started(machine)
    (machine.root / path).unlink()
    capfd.readouterr()
    assert no_traces("status") == 254
    assert capfd.readouterr() == ("", f"server-setup: here: no-traces status: /{path} cannot be read: No such file or directory\n")


def test_status_not_root_is_refused(machine, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert no_traces("status") == 254
    assert capfd.readouterr() == ("", "server-setup: here: no-traces status: it needs root: run it with sudo in front; nothing was changed\n")


# The flags

@pytest.fixture
def calls(site, monkeypatch):
    found = []
    for name in ("turn_on", "status", "turn_off"):
        monkeypatch.setattr(servernotraces, name, lambda *args, name=name: found.append((name, *args)) or 253, raising=False)
    site.settings.unlink()
    return found


def test_each_verb_is_handed_over_and_its_exit_code_comes_back(calls):
    assert [no_traces("on"), no_traces("on", "--dry-run"), no_traces("status"), no_traces("off"), no_traces("off", "--dry-run")] == [253] * 5
    assert calls == [("turn_on", False), ("turn_on", True), ("status",), ("turn_off", False), ("turn_off", True)]


@pytest.mark.parametrize("args, why", [
    (["no-traces", "on"], "no-traces runs at the machine itself: add --here there"),
    (["no-traces", "status", "--here", "--dry-run"], "--dry-run is for no-traces on and off"),
    (["--server", "gex", "no-traces", "on", "--here"], "--here is this machine: it takes no --server and no --settings"),
    (["--settings", "x.conf", "no-traces", "on", "--here"], "--here is this machine: it takes no --server and no --settings"),
])
def test_what_does_not_go_together_is_refused(calls, capfd, args, why):
    assert serversetup.main(args) == 2
    assert capfd.readouterr() == ("", f"server-setup: {why}\n")
    assert calls == []


def test_a_shortened_flag_is_refused(calls, capfd):
    assert no_traces("on", "--dry") == 2
    assert "unrecognized arguments: --dry" in capfd.readouterr().err
    assert calls == []


def test_the_help_says_the_verb_and_its_exit_codes():
    assert "server-setup no-traces on|off --here [--dry-run]\nserver-setup no-traces status --here" in serverbox.USAGE
    assert ("  252  no-traces on or off: refused: nothing was changed\n"
            "  253  no-traces on or off: it went part way, as it says: run it again\n"
            "  254  no-traces status: something could still reach the disk, now or after the next start, or the read failed") in serverbox.EXIT_CODES
