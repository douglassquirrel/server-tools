"""server-setup no-traces: nothing that is in memory reaches the disk by itself: no swap, no sleep or hibernation, no core dumps, no shell history, and /var/tmp in memory as
/tmp is. Each is a file of ours, or our lines in a file of Ubuntu's, and takes hold at the next start. PLAN.md, Settled 178."""
import os
import re
from collections import namedtuple

from servertools import serverreadonly, serverreport, serverunwhole, typed
from servertools.serverplace import Place
from servertools.serverreadonly import NEEDS_ROOT, Failed, Machine
from servertools.serverreport import Check

SWAP_OFF = "systemd.swap=0"
NO_DUMP = "|/bin/false"
HEAD = "# server-tools' server-setup no-traces on: "
BEGIN = "# server-tools' server-setup no-traces: begin (no-traces off takes these lines out)\n"
END = "# server-tools' server-setup no-traces: end\n"
OUR_LINES = re.compile(re.escape(BEGIN) + ".*?" + re.escape(END), re.DOTALL)
GO_ON = "what was done before it is kept: run it again"
LAYERED = f"the system disk is read-only, so this would be gone at the next start: run {typed.line('server-setup', 'read-only', 'off', '--here')} and restart first; nothing was changed"
GRUB = "GRUB's settings"

# One setting: its file; what it holds; what it is for; and its kind: a file of ours ("file"), a link ("link"), or lines at the end of a file of Ubuntu's ("lines"), which
# is left out where that file is missing ("lines, if there").
Setting = namedtuple("Setting", "path text what kind")

SYSCTL = "etc/sysctl.d/90-server-tools-no-traces.conf"
# Both programs set the kernel's crash settings as they start; they are not started while our file is there.
NOT_STARTED = f"[Unit]\nConditionPathExists=!/{SYSCTL}\n"
VAR_TMP = """[Unit]
Description=/var/tmp in memory
DefaultDependencies=no
Conflicts=umount.target
Before=local-fs.target umount.target
After=swap.target

[Mount]
What=tmpfs
Where=/var/tmp
Type=tmpfs
Options=mode=1777,strictatime,nosuid,nodev,size=50%%,nr_inodes=1m
"""
SLEEP = Setting("etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf",
                "[Sleep]\nAllowSuspend=no\nAllowHibernation=no\nAllowSuspendThenHibernate=no\nAllowHybridSleep=no\n", "no sleep and no hibernation", "file")
# Ubuntu's bash hands a word that is no command to a program, whose words the command log keeps: a passphrase typed at the shell by mistake would lie there.
HISTORY = Setting("etc/bash.bashrc", "unset HISTFILE\nunset -f command_not_found_handle\n", "bash keeps no history, and hands a mistyped word to no program", "lines")
SETTINGS = (
    Setting("etc/default/grub.d/80-server-tools-no-traces.cfg", f'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT {SWAP_OFF}"\n',
            "swap stays off, whatever /etc/fstab says", "file"),
    SLEEP,
    Setting(SYSCTL, f"kernel.core_pattern = {NO_DUMP}\nfs.suid_dumpable = 0\n", "core dumps are thrown away", "file"),
    Setting("etc/systemd/system/apport.service.d/90-server-tools-no-traces.conf", NOT_STARTED, "Ubuntu's crash reports (apport) are not started", "file"),
    Setting("etc/systemd/system/kdump-tools.service.d/90-server-tools-no-traces.conf", NOT_STARTED, "the kernel's own crash dump (kdump-tools) is not started", "file"),
    Setting("etc/default/apport", "enabled=0\n", "no crash reports of Python programs", "lines, if there"),
    Setting("etc/systemd/system/var-tmp.mount", VAR_TMP, "/var/tmp is in memory", "file"),
    Setting("etc/systemd/system/local-fs.target.wants/var-tmp.mount", "../var-tmp.mount", "and so from every start on", "link"),
    HISTORY,
)
# For a kind of setting, the words for setting it and for taking it away, and the same for a dry run.
WORDS = {"file": ("wrote", "took away", "would write", "would take away"), "lines": ("added to", "took our lines out of", "would add to", "would take our lines out of")}


class _Voice:
    """What one of the verbs says."""

    def __init__(self, verb):
        self.verb = verb

    def say(self, *lines):
        for line in lines:
            Place("here").say(f"no-traces {self.verb}: {line}")
        return 0

    def fail(self, words, code):
        return Place("here").fail(f"no-traces {self.verb}: {words}", code)


class _Disk:
    """The settings on the system disk as it is at the next start: the real one, where a layer in memory is over it."""

    def __init__(self):
        self.machine = Machine()
        self.top = serverreadonly.ROOT / serverreadonly.REAL if self.machine.layered else serverreadonly.ROOT

    def held(self, setting):
        """What the setting's file holds, or where its link leads; None if nothing is there."""
        path = self.top / setting.path
        if path.is_symlink() and not _in_lines(setting):
            return os.readlink(path) if setting.kind == "link" else ""
        if setting.kind == "link":
            return "" if path.exists() else None
        try:
            return path.read_text(encoding="utf-8", errors="surrogateescape")
        except FileNotFoundError:
            return None
        except OSError as error:
            raise Failed(f"/{setting.path} cannot be read: {error.strerror}") from None

    def is_set(self, setting):
        """Whether the setting is there, as we would write it."""
        held = self.held(setting)
        if held is None:
            return setting.kind == "lines, if there"
        if _in_lines(setting):
            return OUR_LINES.findall(held) == [_whole(setting)]
        return held == _whole(setting)

    def is_ours(self, setting):
        """Whether something of ours is there, as we would write it or not."""
        held = self.held(setting)
        if held is None:
            return False
        if setting.kind == "link":
            return held == setting.text
        return bool(OUR_LINES.search(held)) if _in_lines(setting) else held.startswith(HEAD)

    def why_not_on(self, settings):
        """What keeps these settings from being written, in words; None if nothing does."""
        for setting in settings:
            held = self.held(setting)
            if _in_lines(setting):
                if held is None:
                    return f"/{setting.path} cannot be read: No such file or directory"
            elif held is not None and not self.is_ours(setting):
                return f"/{setting.path} is there, and is not ours: move it away first"
        return None

    def put(self, setting):
        """Set it; a Failed if it cannot be."""
        path = self.top / setting.path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if setting.kind == "link":
                path.symlink_to(setting.text)
            elif _in_lines(setting):
                others = OUR_LINES.sub("", self.held(setting))
                end = "" if others.endswith("\n") or not others else "\n"
                self.write(path, others + end + _whole(setting))
            else:
                self.write(path, _whole(setting))
        except OSError as error:
            raise Failed(f"/{setting.path} cannot be written: {error.strerror}") from None

    def take(self, setting):
        """Take ours away, and leave what is others'; a Failed if it cannot be."""
        path = self.top / setting.path
        try:
            if _in_lines(setting):
                self.write(path, OUR_LINES.sub("", self.held(setting)))
            else:
                path.unlink()
        except OSError as error:
            raise Failed(f"/{setting.path} cannot be written: {error.strerror}") from None

    @staticmethod
    def write(path, text):
        path.write_text(text, encoding="utf-8", errors="surrogateescape")


def _why(failed):
    """Why, without the words on what was changed, which each verb says itself."""
    return str(failed).partition("; nothing was changed")[0]


def _in_lines(setting):
    return setting.kind.startswith("lines")


def _whole(setting):
    """All that we write for a setting."""
    if setting.kind == "link":
        return setting.text
    return BEGIN + setting.text + END if _in_lines(setting) else f"{HEAD}{setting.what}; take it away with no-traces off.\n{setting.text}"


def _words(setting, which):
    """What is said of a setting: which is 0 set, 1 taken away, 2 and 3 the same for a dry run."""
    return f"{WORDS['lines' if _in_lines(setting) else 'file'][which]} /{setting.path}"


def _make_grub(machine, wanted):
    """Have GRUB make its settings anew, with the word for no swap in them or without it; a Failed if they are not so then."""
    serverreadonly.run("update-grub")
    if machine.is_set(SWAP_OFF) != wanted:
        raise Failed(f"{GRUB} {'do not' if wanted else 'still'} have {SWAP_OFF} after update-grub")


def _change(voice, dry_run, which, change, left, disk, grub):
    """Make the change to each setting left, then GRUB's if it needs it, and say each as it is done; the exit code."""
    done = [(setting, _words(setting, which + (2 if dry_run else 0)) + (f": {setting.what}" if which == 0 else "")) for setting in left]
    try:
        for setting, words in done:
            if not dry_run:
                change(setting)
            voice.say(words)
        if grub:
            if not dry_run:
                _make_grub(disk.machine, which == 0)
            voice.say(f"{'would make' if dry_run else 'made'} {GRUB} anew")
    except Failed as failed:
        return voice.fail(f"{failed}; {GO_ON}", 253)
    return 0


def turn_on(dry_run):
    """Have all the settings from the next start on; the exit code."""
    voice = _Voice("on")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 252)
    try:
        disk = _Disk()
        left = [setting for setting in SETTINGS if not disk.is_set(setting)]
        grub = not disk.machine.is_set(SWAP_OFF)
        if not left and not grub:
            return voice.say("nothing to do: it is all set already")
        if disk.machine.layered:
            return voice.fail(LAYERED, 252)
        why = disk.why_not_on(left)
    except Failed as failed:
        why = _why(failed)
    if why:
        return voice.fail(f"{why}; nothing was changed", 252)
    return _change(voice, dry_run, 0, disk.put, left, disk, grub) or voice.say(
        "--dry-run: nothing was changed" if dry_run else serverunwhole.restart_line(Place("here"), f"restart now: sudo reboot; then: {typed.line('server-setup', 'no-traces', 'status', '--here')}"))


def turn_off(dry_run):
    """Have none of our settings from the next start on; the exit code."""
    voice = _Voice("off")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 252)
    try:
        disk = _Disk()
        left = [setting for setting in SETTINGS if disk.is_ours(setting)]
    except Failed as failed:
        return voice.fail(f"{_why(failed)}; nothing was changed", 252)
    grub = disk.machine.is_set(SWAP_OFF)
    if not left and not grub:
        return voice.say("nothing to do: none of it is set")
    if disk.machine.layered:
        return voice.fail(LAYERED, 252)
    return _change(voice, dry_run, 1, disk.take, left, disk, grub) or voice.say("--dry-run: nothing was changed" if dry_run else serverunwhole.restart_line(Place("here"), "restart now: sudo reboot"))


def _read(path, missing=None):
    """What a file of the kernel's says; the words for a missing one, if it may be missing."""
    try:
        return (serverreadonly.ROOT / path).read_text(encoding="utf-8").strip()
    except OSError as error:
        if missing is not None and isinstance(error, FileNotFoundError):
            return missing
        raise Failed(f"/{path} cannot be read: {error.strerror}") from None


def _check(looked, expected, found):
    return Check(looked, expected, found, "ok" if found == expected else "not ok")


def _where(machine, folder):
    """Where a folder is: in memory or on the disk, by the last thing mounted there."""
    kinds = [kind for _, place, kind, _ in machine.mounts if place == folder]
    return "in memory" if kinds and kinds[-1] == "tmpfs" else "on the disk"


def _checks(disk):
    """What status looks at: what is so now, then the next start."""
    swaps = [line.split()[0] for line in _read("proc/swaps").splitlines()[1:] if line.strip()]
    pattern = _read("proc/sys/kernel/core_pattern")
    loaded = _read("sys/kernel/kexec_crash_loaded", "0") != "0"
    missing = [f"/{setting.path}" for setting in SETTINGS if not disk.is_set(setting)] + ([] if disk.machine.is_set(SWAP_OFF) else [GRUB])
    return [_check("swap", "none", ", ".join(swaps) or "none"),
            _check("sleep and hibernation", "refused", "refused" if disk.is_set(SLEEP) else "not refused"),
            _check("core dumps", "thrown away", "thrown away" if pattern == NO_DUMP else f"go to {pattern}"),
            _check("the kernel's own crash dump", "not loaded", "loaded: it writes memory to /var/crash when the kernel fails" if loaded else "not loaded"),
            _check("bash history", "not kept", "not kept" if disk.is_set(HISTORY) else "kept"),
            *(_check(folder, "in memory", _where(disk.machine, folder)) for folder in ("/tmp", "/var/tmp")),
            _check("the next start", "all of it set", f"not set: {', '.join(missing)}" if missing else "all of it set")]


def look():
    """The checks of status, for another command; a Failed if something cannot be read."""
    return _checks(_Disk())



def status():
    """Say whether anything in memory could still reach the disk by itself, now or after the next start; the exit code."""
    voice = _Voice("status")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 254)
    try:
        checks = look()
    except Failed as failed:
        return voice.fail(_why(failed), 254)
    words, well = serverreport.total("no-traces status", checks)
    voice.say(*map(serverreport.line, checks), words)
    return 0 if well else 254
