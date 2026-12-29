"""server-setup read-only: the system disk read-only at every start, with a layer in memory over it, so that nothing written there outlives a restart; whether it
is so; and the way back. By dracut's own rd.overlay, one word on the kernel's command line. PLAN.md, Settled 153 and 154."""
import os
import shutil
import subprocess
from contextlib import contextmanager, suppress
from pathlib import Path
from time import sleep

from servertools import servernetwork, serverreport, serverunwhole, stops, typed
from servertools.serverplace import Place, last_line
from servertools.serverreport import Check

ROOT = Path("/")
REAL = "run/rootfsbase"      # where dracut puts the real system disk under the layer
OURS = "etc/default/grub.d/90-server-tools-read-only.cfg"
OURS_TEXT = ("# server-tools' server-setup read-only on: the system disk read-only under a layer in memory; take it away with read-only off.\n"
             "GRUB_FORCE_PARTUUID=\n"
             'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT rd.overlay"\n')
CONFIG = "boot/grub/grub.cfg"


LAYERED = "read-only, under a layer in memory"
# The real disk under the layer, where it is not known to be read-only: by whether it is known to be writable
BELOW = {True: "the real disk below it can be written", False: "whether the real disk below it is read-only cannot be told"}
NOT_ON = {True: "the real system disk can be written under the layer", False: "whether the real system disk is read-only under the layer cannot be told"}
STILL = {True: "the real system disk is still open under the layer", False: "whether the real system disk is read-only again under the layer cannot be told"}
INITRDLESS = "attempting initrdless boot"
MIB = 1024 * 1024
TRIES = 10                   # seconds in all for which a busy place is tried again when the real disk is closed
FULL = 80                    # per cent of the layer used, from which it is not ok
NEEDS_ROOT = "it needs root: run it with sudo in front; nothing was changed"
NOT_READ = "it cannot be read"


class _Voice:
    """What one of the verbs says."""

    def __init__(self, verb):
        self.verb = verb

    def say(self, *lines):
        """Say each line; gives 0, the exit code of all that went well."""
        for line in lines:
            Place("here").say(f"read-only {self.verb}: {line}")
        return 0

    def fail(self, words, code):
        """Say a failure; gives its exit code back."""
        return Place("here").fail(f"read-only {self.verb}: {words}", code)


class Failed(Exception):
    """A step that could not be done: why, in words. said: all that the program said, where one was run."""

    def __init__(self, words, said=""):
        super().__init__(words)
        self.said = said


class Machine:
    """What /proc/mounts and GRUB's settings say of this machine."""

    def __init__(self):
        try:
            text = (ROOT / "proc/mounts").read_text(encoding="utf-8", errors="surrogateescape")      # the kernel gives a name's bytes as they are
        except OSError as error:
            raise Failed(f"/proc/mounts cannot be read: {error.strerror}; nothing was changed") from None
        rows = [line.split() for line in text.splitlines()]
        self.mounts = [(row[0], row[1].replace("\\040", " "), row[2], row[3].split(",")) for row in rows if len(row) >= 4]
        self.layered = any(place == "/" and kind == "overlay" for _, place, kind, _ in self.mounts)
        self.real = next((options for _, place, _, options in reversed(self.mounts) if place == f"/{REAL}"), [])          # how the real system disk is mounted under the layer
        self.writable = sorted(place for device, place, _, options in self.mounts
                               if device.startswith("/dev/") and "rw" in options and place not in ("/", f"/{REAL}"))
        self.boots = sorted(place for _, place, _, _ in self.mounts if place == "/boot" or place.startswith("/boot/"))
        self.ours = ROOT / REAL / OURS if self.layered else ROOT / OURS
        self.config = ROOT / REAL / CONFIG if self.layered and "/boot" not in self.boots else ROOT / CONFIG
        self.work_disk = any(place == "/data/work" and device.startswith("/dev/") for device, place, _, _ in self.mounts)

    def is_set(self, word="rd.overlay"):
        """Whether the next start has this word on the kernel's command line: the one for the layer, if none is named."""
        try:
            text = self.config.read_text(encoding="utf-8")
        except OSError:
            return False
        return any(words and words[0].startswith("linux") and word in words for words in map(str.split, text.splitlines()))

    def is_closed(self):
        """Whether the real system disk is known to be read-only under the layer."""
        return "ro" in self.real

    def is_open(self):
        """Whether it is known to be writable there: what is neither cannot be told."""
        return "rw" in self.real

    def found(self):
        """The system disk under its layer, in words: LAYERED, or what is wrong with the real one below it. `off` opens that one for writing, and may not have closed it again."""
        return LAYERED if self.is_closed() else f"{LAYERED}, but {BELOW[self.is_open()]}: restart the machine first (sudo reboot)"

    def starts_without_initramfs(self):
        try:
            text = self.config.read_text(encoding="utf-8")
        except OSError:
            return False
        return INITRDLESS in text


def usage(path):
    """The room of the disk a folder is on."""
    return shutil.disk_usage(path)


def run(*argv, name=None, apart=False):
    """Run a program; a Failed with what it said if it fails. apart: in a session of its own, which the terminal's Ctrl-C does not reach (stops.to_its_end)."""
    name = name or argv[0]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, start_new_session=apart)
    except OSError as error:
        raise Failed(f"{name}: {error.strerror}") from None
    if done.returncode != 0:
        why = last_line(done.stderr)
        raise Failed(why if why.startswith(f"{name}:") else f"{name}: {why}", done.stderr)


def _open_step(*argv):
    """One step of opening the real disk."""
    try:
        run(*argv, apart=True)
    except Failed as failed:
        raise Failed(f"{failed}; nothing was changed") from None


def _close_step(step, tries, left_open):
    """One step of closing the real disk, tried again each second while it is busy, as long as there are tries left for all the steps together."""
    while True:
        try:
            return run(*step, apart=True)
        except Failed as failed:
            if "busy" not in failed.said or not tries[0]:
                return left_open.append(str(failed))
        tries[0] -= 1
        sleep(1)


def _take_off_what_was_left(machine):
    """Unmount what an off that was killed outright left on the real disk, the last first. Mounted there a second time, /run would land on /run itself too (they share their mounts), and hide all that is in it until the restart."""
    for place in reversed([place for _, place, _, _ in machine.mounts if place.startswith(f"/{REAL}/")]):
        try:
            run("umount", str(ROOT / place.lstrip("/")), apart=True)
        except Failed as failed:
            raise Failed(f"a read-only off before this one was cut off, and what it left mounted cannot be taken off ({failed}): restart (sudo reboot), then run it again; nothing was changed") from None


@contextmanager
def _opened(machine, left_open):
    """The real system disk open for writing while it lasts, ready for a chroot; left_open, a list, holds at the end what could not be closed again, and how the disk is then."""
    bound = []
    if not machine.layered:
        yield
        return
    real = str(ROOT / REAL)
    _take_off_what_was_left(machine)
    _open_step("mount", "-o", "remount,rw", real)
    try:
        for place in ("/dev", "/proc", "/sys", "/run", *machine.boots):
            _open_step("mount", "--bind", "--make-private", str(ROOT / place.lstrip("/")), real + place)          # private: what is mounted in /run meanwhile, by a login prompt say, would come up in this one too, and keep it busy
            bound.append(real + place)
        yield
    finally:
        tries = [TRIES]
        for step in (*(("umount", place) for place in reversed(bound)), ("mount", "-o", "remount,ro", real)):
            _close_step(step, tries, left_open)
        left_open.extend(_how_it_stands(left_open))


def _how_it_stands(not_done):
    """What is to be said of the real disk once its closing was tried: nothing where all is as it was. It is looked at: a folder that stays mounted on it keeps nobody from making it read-only."""
    try:
        machine = Machine()
    except Failed as failed:
        return [f"{STILL[False]} ({failed}): restart now"]
    if not machine.is_closed():
        return [f"{STILL[machine.is_open()]}: restart now"]
    return ["the real system disk is read-only again, but what was mounted on it for this is not all off: restart now"] if not_done else []


def _why_not_on(even_open, work_on_system=False):
    """What keeps the layer from being put on, in words; None if nothing does."""
    if not any((ROOT / "usr/lib/dracut/modules.d").glob("*overlayfs")):
        return "this machine's boot image is not made by a dracut that has the module overlayfs (Ubuntu 26.04 has it); nothing was changed"
    if not work_on_system and not Machine().work_disk:
        return ("/data/work is not a disk of its own: what is written there is in the memory layer, and gone at the next start; mount its disk first "
                "(to go on all the same: --work-on-the-system-disk); nothing was changed")
    wrong = "" if even_open else what_is_open()
    if wrong:
        return (f"the network is not closed ({wrong}): run {typed.line('server-setup', 'network', 'off', '--here')} first, again if it was run before: what it writes after this would be gone at the next start "
                "(to go on all the same: --network-open); nothing was changed")
    return None


def what_is_open():
    """What `network off` did not close, now and for the next start, in words; "" if all is closed. One of its files alone says little: it writes them before the boot image is made."""
    code, out, _ = Place("here").ask(servernetwork.READ, [str(ROOT).rstrip("/")])
    facts = servernetwork.read_facts(out) if code == 0 else None
    if facts is None:
        return NOT_READ
    return "; ".join(f"{check.looked}: {check.found}" for check in servernetwork.closed_checks(facts) if check.verdict == "not ok")


def _on_lines(machine, dry_run):
    """What on did, or would do."""
    wrote, made = ("would write", "make") if dry_run else ("wrote", "made")
    return [f"{wrote} /{OURS}, and {made} GRUB's settings anew: the system disk is read-only from the next start on",
            f"stays writable, and is kept: {', '.join(machine.writable) or 'nothing'}",
            "all else that is written goes to memory, and is gone at the next start",
            "--dry-run: nothing was changed" if dry_run else f"restart now: sudo reboot; then: {typed.line('server-setup', 'read-only', 'status', '--here')}"]


def _off_lines(machine, dry_run):
    """What off did, or would do."""
    took, made = ("would take away", "make") if dry_run else ("took away", "made")
    disk = "is writable from the next start on" if machine.layered else "stays writable"
    last = "--dry-run: nothing was changed" if dry_run else ""
    if machine.layered and not dry_run:
        place = Place("here")
        place.apart = True
        last = serverunwhole.restart_line_under_layer(place, "restart now: sudo reboot")
    return [f"{took} /{OURS}, and {made} GRUB's settings anew: the system disk {disk}, until read-only on",
            *([last] if dry_run or machine.layered else [])]


def turn_on(even_open, dry_run, work_on_system=False):
    """Have the layer from the next start on; the exit code."""
    voice = _Voice("on")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 244)
    try:
        machine = Machine()
    except Failed as failed:
        return voice.fail(str(failed), 244)
    ours_is_gone = not machine.ours.exists()          # by an off that was cut off before GRUB's settings were made
    if machine.layered and machine.is_set():
        if ours_is_gone:
            return voice.fail("read-only off was begun and cut off: run it again, and restart, before this; nothing was changed", 244)
        if not machine.is_closed():
            return voice.fail(f"{NOT_ON[machine.is_open()]}: restart first (sudo reboot); nothing was changed", 244)
        if not machine.starts_without_initramfs():
            return voice.say("nothing to do: the system disk is read-only already")
    elif machine.is_set():
        if not ours_is_gone and not machine.starts_without_initramfs():
            why = serverunwhole.why_not_restart(Place("here"))
            return voice.say(f"it is set already; do NOT restart yet: {why}, then sudo reboot" if why else "nothing to do: it is set already, and takes hold at the next start: sudo reboot")
    else:
        if machine.layered:
            return voice.fail("read-only off was run since the last start: restart first (sudo reboot); nothing was changed", 244)
        why = _why_not_on(even_open, work_on_system)
        if why:
            return voice.fail(why, 244)
    why = serverunwhole.why_not_restart(Place("here"))          # after it nothing can be mended but by read-only off and a restart, and it takes hold with one
    if why:
        return voice.fail(f"{why}, then run read-only on again, and do not restart this machine before that; nothing was changed", 244)
    return voice.say(*_on_lines(machine, dry_run)) if dry_run else stops.unbroken(lambda: _on(voice, machine), voice.fail)


def _on(voice, machine):
    """The change that on makes, and what is said of it; the exit code."""
    try:
        _put_on(machine)
    except Failed as failed:
        return voice.fail(str(failed), 245)
    return voice.say(*_on_lines(machine, dry_run=False))


def _put_on(machine):
    """Write our file and have GRUB take it; a Failed if it did not, with nothing changed."""
    try:
        before = machine.ours.read_text(encoding="utf-8") if machine.ours.exists() else None
    except OSError as error:
        raise Failed(f"/{OURS} cannot be read: {error.strerror}; nothing was changed") from None
    try:
        machine.ours.write_text(OURS_TEXT, encoding="utf-8")
    except OSError as error:
        raise Failed(f"/{OURS} cannot be written: {error.strerror}; nothing was changed") from None
    try:
        run("update-grub", apart=True)
        if not machine.is_set():
            raise Failed("GRUB's settings do not have rd.overlay after update-grub")
        if machine.starts_without_initramfs():
            raise Failed("GRUB's settings still start the machine without an initramfs first (GRUB_FORCE_PARTUUID), and rd.overlay needs one")
    except Failed as failed:
        again = _undo_on(machine, before, rerun=not str(failed).startswith("update-grub:"))
        raise Failed(_on_failure_message(failed, before, again)) from None


def _undo_on(machine, before, rerun=True):
    """Put back what was there before, or take ours away; then have GRUB see it."""
    undo_error = None
    try:
        if before is None:
            machine.ours.unlink(missing_ok=True)
        else:
            machine.ours.write_text(before, encoding="utf-8")
    except OSError as error:
        undo_error = f"/{OURS} cannot be put back: {error.strerror}"
    if not rerun:
        return undo_error
    try:
        run("update-grub", apart=True)
    except Failed as again:
        return f"{undo_error}; {again}" if undo_error else str(again)
    return undo_error


def _on_failure_message(failed, before, again):
    """The words for a failure in _put_on."""
    middle = "our earlier file was put back as it was" if before is not None else "our file was taken back"
    if again is None:
        return f"{failed}; {middle}, so nothing is changed"
    return f"{failed}; {middle}, but update-grub failed again ({again}): GRUB's settings may still hold rd.overlay: run update-grub"


def _checks(machine):
    """What status looks at."""
    layer = "read-only too"
    set_next = machine.is_set()
    off = "writable: read-only is off"
    disk_now = machine.found() if machine.layered else "writable until the restart" if set_next else off
    checks = [Check("the system disk", LAYERED, disk_now, "ok" if disk_now == LAYERED else "not ok")]

    next_start_value = layer if set_next else off
    next_start_status = "ok" if set_next else "not ok"
    if set_next and machine.starts_without_initramfs():
        next_start_value = "read-only, but GRUB starts the machine without an initramfs first, so the layer is not made: run read-only on again"
        next_start_status = "not ok"
    checks.append(Check("the next start", layer, next_start_value, next_start_status))

    if machine.layered:
        room = usage(ROOT / "run")
        share = room.used * 100 // room.total
        checks.append(Check("the layer in memory", f"under {FULL}%", f"{room.used // MIB} MiB of {room.total // MIB} MiB used, {share}%",
                            "ok" if share < FULL else "not ok"))

    last_check = _last_start(machine)
    if last_check:
        checks.append(last_check)

    return [*checks, Check("writable besides it, and kept", "", ", ".join(machine.writable) or "nothing", "to note")]


def _last_start(machine):
    """The check for the last start, or None."""
    if machine.layered:
        return None
    try:
        cmdline = (ROOT / "proc/cmdline").read_text(encoding="utf-8")
    except OSError:
        cmdline = ""
    if "rd.overlay" not in cmdline.split():
        return None

    value = ""
    try:
        done = subprocess.run(["systemctl", "show", "--property=InitRDTimestampMonotonic", "--value"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
        if done.returncode != 0:
            why = last_line(done.stderr)
            reason = f"systemctl: {why}" if why else "systemctl:"
            value = f"no layer was made, and whether it had an initramfs is not known ({reason})"
        else:
            line = done.stdout.strip().splitlines()[0] if done.stdout.strip() else ""
            if line == "0":
                value = "without an initramfs, so rd.overlay was not read"
            else:
                value = "with an initramfs, but no layer was made"
    except OSError as e:
        value = f"no layer was made, and whether it had an initramfs is not known (systemctl: {e.strerror})"

    return Check("the last start", "the layer made from rd.overlay", value, "not ok")


def status():
    """Say whether the system disk is read-only, now and at the next start; the exit code."""
    voice = _Voice("status")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 246)
    try:
        checks = _checks(Machine())
    except Failed as failed:
        return voice.fail(str(failed), 246)
    words, well = serverreport.total("read-only status", checks)
    voice.say(*map(serverreport.line, checks), words)
    return 0 if well else 246


def turn_off(dry_run):
    """Have a writable system disk from the next start on; the exit code."""
    voice = _Voice("off")
    if os.geteuid() != 0:
        return voice.fail(NEEDS_ROOT, 244)
    try:
        machine = Machine()
    except Failed as failed:
        return voice.fail(str(failed), 244)
    if not machine.is_set():
        if machine.layered and not machine.is_closed():
            return voice.fail(f"it was taken away already, but {STILL[machine.is_open()]}: restart now (sudo reboot); nothing was changed", 244)
        return voice.say("nothing to do: the system disk is writable " + ("from the next start on: sudo reboot" if machine.layered else "already"))
    return voice.say(*_off_lines(machine, dry_run)) if dry_run else stops.unbroken(lambda: _off(voice, machine), voice.fail)


def _off(voice, machine):
    """The change that off makes, and what is said of it; the exit code."""
    left_open = []
    try:
        with _opened(machine, left_open):
            _take_off(machine)
    except Failed as failed:
        return voice.fail("; ".join(dict.fromkeys([str(failed), *left_open])), 245)
    voice.say(*_off_lines(machine, dry_run=False))
    if left_open:
        return voice.fail("; ".join(dict.fromkeys(left_open)), 245)
    return 0


def _take_off(machine):
    """Take our file away and have GRUB see it, on the opened disk; a Failed if it did not, with our file there again. One that is gone already, by an off that was cut off, counts as taken away: GRUB has yet to see it."""
    before = OURS_TEXT
    try:
        with suppress(FileNotFoundError):
            before = machine.ours.read_text(encoding="utf-8")
            machine.ours.unlink()
    except OSError as error:
        raise Failed(f"/{OURS} cannot be taken away: {error.strerror}; nothing was changed") from None
    try:
        if machine.layered:
            run("chroot", str(ROOT / REAL), "update-grub", name="update-grub", apart=True)
        else:
            run("update-grub", apart=True)
        if machine.is_set():
            raise Failed("GRUB's settings still have rd.overlay after update-grub")
    except Failed as failed:
        machine.ours.write_text(before, encoding="utf-8")
        raise Failed(f"{failed}; our file was put back, so the system disk stays read-only") from None
