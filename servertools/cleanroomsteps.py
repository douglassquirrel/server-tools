"""The steps by which cleanroom opens and closes a private drive: the programs, the logs, the disks and the marks. PLAN.md, Settled 183."""
import contextlib
import ctypes
import json
import os
import shutil
import signal
import stat
import subprocess
from pathlib import Path, PurePosixPath
from time import sleep
from time import time as now

from servertools import (
    cardapart,
    cardowner,
    serverbootlog,
    serverlog,
    serverreadonly,
)
from servertools.cardbase import format_name_list
from servertools.cleanroomchecks import AUDIT, LOWER, WORK, at, is_active
from servertools.cleanroomtop import why_not_ours
from servertools.drivemarks import LOG_SINCE, LOG_WORD, OPEN
from servertools.serverreadonly import Failed, Machine
from servertools.stops import holding_stops, putting_off_stops

AUDIT_CONF = "/etc/audit/auditd.conf"
JOURNAL_CONF = "/etc/systemd/journald.conf.d/zz-cleanroom.conf"   # read after log-folders' own, so it wins
JOURNAL_TEXT = "# cleanroom: the journal stays in memory until the next start.\n[Journal]\nStorage=volatile\n"
UNITS = "/etc/systemd/system"
# systemd itself opens this log, as root: its folder on the drive is root's. The empty variable keeps the program from opening its everyday log (serverbootlog.IN_THE_LOG).
OUTPUT_TEXT = "# cleanroom: what this program says goes to the private drive until the next start.\n[Service]\nStandardOutput=append:{}\nEnvironment=" + serverbootlog.VARIABLE + "=\n"
TRIES = 10          # to unmount a drive on the way back, half a second apart
ENDS_WITHIN = 30          # seconds that cryptsetup is given to end when it is asked to: the longest step of it is the reckoning of the key
ANSWERS_WITHIN = 30          # seconds that a program is given which is only asked something while a drive is unlocked
NOT_LOOKED_AT = "note: whether the command log is whole was not looked at before it was moved off the drive"
MARKS = "/run/miao"
MEMORY_LOG = f"{MARKS}/audit"         # the folder of the command log once it is off the drive, until the next start
CLIENT = f"{MARKS}/client"
RULE_TRIES = 20          # half seconds in which the command log's rule may come after auditd
SETTLE = 3                           # seconds: what a program is given to end by itself after its start, as server-boot add gives it
PROGRAMS = f"{MARKS}/programs"     # the units that ran when a drive was first opened since the start, for the next opening
WRITABLE = f"{MARKS}/writable"     # where the drive is mounted that cleanroom made writable, while it is: read-only there means that the kernel gave up writing on it
UNWRITTEN = f"{MARKS}/unwritten"   # the drives that not all reached, a line each, until the restart: the kernel tells of a write that failed only once
CARD_UNASKED = f"{MARKS}/card-unasked"   # there once a session was closed in which card was not asked, or not to the end: what its services hold in memory is there until the restart
GAVE_UP = {"emergency_ro", "shutdown"}          # options that only the kernel sets, on a filesystem that it stopped writing on
MEMORY_OF_FILES = "/proc/sys/vm/drop_caches"


def run(*argv):
    """Run a program; a Failed with what it said if it fails. The machine's own paths are given as they are. A stop is heard once it has ended: no step is left half done."""
    with holding_stops():
        serverreadonly.run(*argv)


def write(path, text):
    """Write a file of the machine, with its folder."""
    try:
        at(path).parent.mkdir(parents=True, exist_ok=True)
        at(path).write_text(text, encoding="utf-8")
    except OSError as error:
        raise Failed(f"{path} cannot be written: {error.strerror}") from None


NOT_ASKED_ANY_MORE = "the passphrase is not asked for any more: what you type from now on goes to the shell, so look before you type"
STOPPING = "cleanroom: stopping: unplug nothing until the last line has come: that may take some minutes"          # shown the moment a stop is heard


def unlock(device, code):
    """Have cryptsetup ask for the passphrase at the terminal and unlock the drive: whether it did. The passphrase is never ours."""
    asking = None
    try:
        with putting_off_stops():          # a stop in this very instant would leave it at its prompt, with nobody who knows of it
            asking = subprocess.Popen(["cryptsetup", "open", device, code], preexec_fn=_deaf_to_the_terminals_end)  # noqa: PLW1509 (no thread runs yet: cleanroomquiet's begins once the drive is unlocked)
        return asking.wait() == 0
    except OSError as error:
        raise Failed(f"cryptsetup: {error.strerror}") from None
    except BaseException:
        if asking:
            _end(asking)            # until it is gone it may still be unlocking the drive
        raise


def _deaf_to_the_terminals_end():
    """In cryptsetup's process, before it begins: a closed window and Ctrl-\\ reach every program of the terminal, and would end it at once, half way. We hear them and ask it to end."""
    for number in (signal.SIGHUP, signal.SIGQUIT):
        signal.signal(number, signal.SIG_IGN)


def _end(asking):
    """Have cryptsetup end. It is asked to, and heeds that between two steps of its own: killed half way it can leave the drive so that nobody can tell whether it is unlocked."""
    asking.terminate()
    try:
        asking.wait(ENDS_WITHIN)
    except subprocess.TimeoutExpired:
        asking.kill()
        asking.wait()


def is_unlocked(code):
    """Whether a drive is unlocked, by cryptsetup's own word (it ends with 4 when it is not); a Failed if it cannot tell."""
    try:
        done = subprocess.run(["cryptsetup", "status", code], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError as error:
        raise Failed(f"cryptsetup: {error.strerror}") from None
    if done.returncode not in (0, 4):
        raise Failed(serverreadonly.last_line(done.stderr) or f"cryptsetup status ended with {done.returncode}")
    return done.returncode == 0


def may_be_unlocked(code):
    """Whether a drive is unlocked, or that cannot be told."""
    try:
        return is_unlocked(code)
    except Failed:
        return True


def in_plain_words(error):
    """An error in words. Ours and the machine's say it themselves; any other is a fault in cleanroom, and is said as one, not shown as a traceback."""
    return str(error) if isinstance(error, (Failed, OSError)) else f"a fault in cleanroom itself ({type(error).__name__}: {error})"


MAY_BE_STOPPED = "may be stopped, or stop in a moment"          # a service whose STOP had begun when card was not heard any more: a STOP goes on by itself


def but_for_services(stopped, stopping):
    """What is not as it was once all was put back: the card's services that were stopped, and the one whose STOP had begun, if any. Words for the end of a sentence, "" if none was."""
    said = [f"{format_name_list(stopped)}, which {'is' if len(stopped) == 1 else 'are'} stopped"] if stopped else []
    said += [f"{name}, which {MAY_BE_STOPPED}" for name in stopping]
    return f", but for the card's service{'s' if len(stopped) + len(stopping) > 1 else ''} {', and '.join(said)}" if said else ""


def undo(ways_back):
    """Undo what was done, last first, whatever fails on the way; what could not be undone, in words."""
    left = []
    for back in reversed(ways_back):
        try:
            back()
        except Exception as error:  # noqa: BLE001 (the drive's lock is the last way back: nothing may keep us from it)
            left.append(in_plain_words(error))
    return left


class OnceLocked:
    """What is put back last of all, and only once every drive is locked: the marks, the work disk, the logs on it, and the programs that were stopped, in this order whenever each was noted. While a drive is not locked what is written must not land on the machine's own disk."""

    def __init__(self):
        self.marks, self.disk, self.logs, self.programs = [], [], [], []

    def close_work(self):
        """Make /data/work read-only, until the drive is locked or the restart. Where a session before left it so, it stays so."""
        if WORK in Machine().writable:
            self.disk.append(work_as_before)
        make_work("ro")

    def move_logs(self, back, folder, say):
        """Have the command log go to a folder of the drive, and the journal to memory. back: the ways back of the drive's own; the log goes to memory there, so that the drive can be unmounted."""
        before = read_audit_conf()
        back.append(lambda: log_off_the_drive(say))
        self.logs.append(lambda: put_audit_conf(before))
        self.logs.append(lambda: at(LOG_SINCE).unlink(missing_ok=True))
        self.logs.append(lambda: at(LOG_WORD).unlink(missing_ok=True))
        since = int(now())          # before anything of the log is moved: auditd may have no room from its first line on, and says so once
        write(LOG_WORD, NOT_LOOKED_AT)          # until cleanroomlog has looked: a run that ends without that leaves this word, and not none, which is well
        log_to(folder)
        why = _why_no_rule_now()
        if why:
            raise Failed(f"the command log is not kept on the drive: auditd runs, but {why}")
        write(LOG_SINCE, f"{since} {audit_started()} {serverlog.lines_lost()}\n")
        if not at(JOURNAL_CONF).exists():         # there: a session before left the journal in memory until the restart
            self.logs.append(journal_as_before)
        journal_in_memory()

    def put_back(self):
        """Do it; what could not be done, in words."""
        in_order = [way for ways in (self.marks, self.disk, self.logs, self.programs) for way in reversed(ways)]
        return undo(in_order[::-1])


def marks_stay(units):
    """What is so until the restart where a drive could not be locked on the way back, for the end of a sentence. units: the programs that were stopped for it."""
    shut = any(place == WORK and kind != "overlay" and "ro" in options for _, place, kind, options in Machine().mounts)
    said = ["the marks of an open drive stay, so that nothing is brought to the Mac beside it"]
    said += [f"the machine's own disk under {WORK} stays read-only"] if shut else []
    said += [f"and what was stopped for it stays stopped: {', '.join(map(program_name, units))}"] if units else []
    return f" (until then {', '.join(said)})"


def start_as_before(units):
    """Start the programs that ran before; a Failed that names each that does not run then."""
    wrong = start_programs(units)
    if wrong:
        raise Failed("; ".join(f"{program_name(unit)} does not run again{why and ': '}{why}" for unit, why in wrong.items()))


def lock(code):
    run("cryptsetup", "close", code)


def mount(code, place, options="nosuid,nodev"):
    at(place).mkdir(parents=True, exist_ok=True)
    run("mount", "-o", options, f"/dev/mapper/{code}", str(at(place)))


def c_library():
    return ctypes.CDLL(None, use_errno=True)


def syncfs(place):
    """Have the kernel write out all that waits for the filesystem mounted at place; an OSError if some of it did not get there. Asked of the kernel itself: a program such as sync may not pass its answer on."""
    fd = os.open(place, os.O_RDONLY)
    try:
        if c_library().syncfs(fd) != 0:
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number))
    finally:
        os.close(fd)


def write_out(place):
    """Wait until all that was written is on the drive itself; a Failed if some of it did not get there. Unmounting says nothing of that: the kernel lets go of a drive that failed, or is gone, without a word."""
    try:
        with holding_stops():
            syncfs(at(place))
    except OSError as error:
        raise Failed(error.strerror) from None
    if gave_up(place):
        raise Failed("the machine stopped writing on it after a fault")


def gave_up(place):
    """Whether the kernel stopped writing on a drive, as it does after a fault: what waited in memory is dropped then, and syncfs says that all is well. Plain "ro" is a fault only where cleanroom had made the drive writable."""
    signs = GAVE_UP | {"ro"} if _made_writable() == place else GAVE_UP
    return any(where == place and signs & set(options) for _, where, _, options in Machine().mounts)


def _made_writable():
    """Where the drive is mounted that cleanroom made writable, or None."""
    try:
        return at(WRITABLE).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def note_card(unasked):
    """Keep until the restart that card was not asked to the end in a session, or that it was, after one before in which it was not. If that cannot be kept, it has still been said."""
    with contextlib.suppress(Failed, OSError):
        if unasked:
            write(CARD_UNASKED, "")
        else:
            at(CARD_UNASKED).unlink(missing_ok=True)


def card_was_unasked():
    return at(CARD_UNASKED).exists()


def note_unwritten(code):
    """Keep until the restart that not all reached this drive. If that cannot be kept, it has still been said."""
    with contextlib.suppress(Failed):
        if not was_unwritten(code):
            write(UNWRITTEN, "".join(f"{one}\n" for one in [*unwritten(), code]))


def not_reached(code, failed):
    """Note that writing all out to this drive failed; the words that say it."""
    note_unwritten(code)
    return f"NOT all that was written reached {code} ({failed}): look at its files when it is open again"


def was_unwritten(code):
    return code in unwritten()


def unwritten():
    """The drives that not all reached, since the machine was started."""
    try:
        return at(UNWRITTEN).read_text(encoding="utf-8").split()
    except OSError:
        return []


def read_anew():
    """Have the kernel let go of what it holds of files in memory, so that what is read next comes from the drives themselves."""
    try:
        at(MEMORY_OF_FILES).write_text("3\n", encoding="utf-8")
    except OSError as error:
        raise Failed(f"what was copied cannot be read anew from the drives ({error.strerror})") from None


def umount(place):
    """Unmount, never by force."""
    run("umount", str(at(place)))
    _writable_no_more(place)


def let_go_of(place):
    """Unmount what was mounted from a drive that is no longer there."""
    run("umount", "-l", str(at(place)))
    _writable_no_more(place)


def _writable_no_more(place):
    if _made_writable() == place:
        at(WRITABLE).unlink()


def umount_if_mounted(code, place):
    """The way back of a mount that may not have been made. Tried again for some seconds: a program that is just ending may still have something open there."""
    for tries_left in reversed(range(TRIES)):
        if not any((device, where) == (f"/dev/mapper/{code}", place) for device, where, _, _ in Machine().mounts):
            return
        try:
            return umount(place)
        except Failed:
            if not tries_left:
                raise
        sleep(0.5)


def remount(place, how):
    """Make a mounted drive read-only ("ro") or writable ("rw")."""
    run("mount", "-o", f"remount,{how}", str(at(place)))
    if how == "rw":
        write(WRITABLE, f"{place}\n")


def make_work(how):
    """Make /data/work read-only ("ro"), or writable ("rw")."""
    run("mount", "-o", f"remount,{how}", str(at(WORK)))


def work_as_before():
    """The way back of a make_work("ro") that may not have been done."""
    if WORK not in Machine().writable:
        make_work("rw")


def flush(path):
    """Wait until what is written of a file or a folder is on the drive itself."""
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def keep_whole(path, text, new):
    """Write a file of a drive, whole or not at all, and on the drive itself before we go on: a drive may be pulled out the next moment. new: where it is written first, on the same drive. An OSError if it cannot be."""
    new.write_text(text, encoding="utf-8")
    flush(new)
    os.replace(new, path)
    flush(path.parent)


def keep_name(code, folder):
    """Write the drive's name in cleanroom's folder. One that was not kept whole had its drive refused from then on."""
    try:
        keep_whole(folder / "code", f"{code}\n", folder / "code.new")
        flush(folder.parent)
    except OSError as error:
        raise Failed(f"the drive's name cannot be written on it: {error.strerror}") from None


def own_folder(code, place, was_backup=None):
    """Make cleanroom's own folder on the drive, if this is its first time, and see to its name there. What to say of it: "first", "named again" (its name was never kept: the file is empty),
    or None. was_backup: the pair of a backup that becomes the main drive: copied from its main drive, it says that one's name, and gets its own. A Failed if the drive says that it is another."""
    folder = at(place) / "cleanroom"
    if not os.path.lexists(folder):
        folder.mkdir(mode=0o700)
    held = folder.lstat()
    why = why_not_ours(held.st_mode, held.st_uid, os.getuid())
    if why:
        raise Failed(f"its folder cleanroom is not as cleanroom makes it ({why}), so another account may have put it there, and root would write in it: ask whoever prepared {code}")
    try:
        said = (folder / "code").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        said = None
    except UnicodeDecodeError:
        raise Failed("the drive's name on it cannot be read: it is not text") from None
    if said and said != code:
        if was_backup and said == (was_backup.main or said):          # an empty mark names no main drive
            keep_name(code, folder)
            return None
        raise Failed(f"this drive says that it is {said}, not {code}")
    if not said:
        keep_name(code, folder)
        return "first" if said is None else "named again"
    return None


# The programs of server-boot, and card's services

def program_name(unit):
    """in-house-tools/page, of server-boot-in-house-tools.page.service."""
    return unit[len("server-boot-"):-len(".service")].replace(".", "/", 1)


def start_programs(units):
    """Start them; {unit: why} for each that does not run a moment later, why being "" where systemd gave no reason (it passes over a start whose condition says no, with exit 0)."""
    why = {}
    for unit in units:
        try:
            run("systemctl", "start", unit)
        except Failed as failed:
            why[unit] = str(failed)
    if units:
        sleep(SETTLE)
    return {unit: why.get(unit, "") for unit in units if not is_active(unit)}


def runs_or_will(unit):
    """Whether a program runs, one that is being stopped too, or systemd is about to start it again: for some seconds after its end it does not run, and then it does. A Failed where systemd says nothing: that is never "it does not run"."""
    try:
        said = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False).stdout.strip()
    except OSError as error:
        raise Failed(f"systemctl: {error.strerror}") from None
    if not said:
        raise Failed(f"systemctl does not say whether {unit} runs")
    return said in ("active", "activating", "reloading", "deactivating")


def running_programs():
    """The units of server-boot's programs that run, or will in a moment."""
    return [unit for unit in sorted(path.name for path in at(UNITS).glob("server-boot-*.service")) if runs_or_will(unit)]


def programs_before():
    """The units that ran when a drive was opened before, since the start, and are there still."""
    try:
        return [unit for unit in at(PROGRAMS).read_text(encoding="utf-8").split() if at(f"{UNITS}/{unit}").exists()]
    except OSError:
        return []


def stop_programs(units):
    if units:
        run("systemctl", "stop", *units)


def _output_file(unit):
    """The file that says where a program's output goes while a drive is open."""
    return f"{UNITS}/{unit}.d/90-cleanroom.conf"


def outputs(units):
    """What that file holds now for each program, None where there is none: for put_outputs."""
    return {unit: at(_output_file(unit)).read_text(encoding="utf-8") if at(_output_file(unit)).exists() else None for unit in units}


def put_outputs(before):
    """Have what the programs say go where it went before, as `outputs` found it."""
    for unit, text in before.items():
        if text is not None:
            write(_output_file(unit), text)
        elif at(_output_file(unit)).exists():
            at(_output_file(unit)).unlink()
            with contextlib.suppress(OSError):      # its folder too, unless it holds something else
                at(_output_file(unit)).parent.rmdir()
    run("systemctl", "daemon-reload")


def output_to(units, folder):
    """Have what the programs say go to a folder of the drive."""
    at(folder).mkdir(parents=True, exist_ok=True)
    for unit in units:
        write(_output_file(unit), OUTPUT_TEXT.format(f"{folder}/{unit[len('server-boot-'):-len('.service')]}.log"))
    run("systemctl", "daemon-reload")


# The logs

def read_audit_conf():
    try:
        return at(AUDIT_CONF).read_text(encoding="utf-8")
    except OSError as error:
        raise Failed(f"{AUDIT_CONF} cannot be read: {error.strerror}") from None


def put_audit_conf(text):
    """Write auditd's settings and have it start anew with them; a Failed if it does not run then."""
    write(AUDIT_CONF, text)
    try:
        run("systemctl", "restart", AUDIT)
    except Failed:          # systemd starts a unit five times in ten seconds and no more, unless its count is begun anew
        run("systemctl", "reset-failed", AUDIT)
        run("systemctl", "restart", AUDIT)
    if not is_active(AUDIT):
        raise Failed("auditd does not run after its log was moved")


def audit_started():
    """When auditd was started, as systemd has it: another number after each start, also where it died and systemd brought it back."""
    try:
        said = subprocess.run(["systemctl", "show", "--property=ExecMainStartTimestampMonotonic", "--value", AUDIT], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=ANSWERS_WITHIN).stdout.strip()
    except OSError as error:
        raise Failed(f"systemctl: {error.strerror}") from None
    except subprocess.TimeoutExpired:
        raise Failed(f"systemctl: no answer in {ANSWERS_WITHIN} seconds") from None
    if not said.strip("0"):
        raise Failed("systemctl does not say when auditd was started")
    return said


def log_to(folder):
    """Have the command log kept in a folder, from now on."""
    try:
        at(folder).mkdir(parents=True, exist_ok=True)
        at(folder).chmod(0o750)
    except OSError as error:
        raise Failed(f"{folder} cannot be made: {error.strerror}") from None
    lines, wanted = read_audit_conf().splitlines(), f"log_file = {folder}/audit.log"
    found = [number for number, line in enumerate(lines) if line.partition("=")[0].strip() == "log_file"]
    for number in found:
        lines[number] = wanted
    put_audit_conf("\n".join(lines if found else [*lines, wanted]) + "\n")


def _why_no_rule_now():
    """serverlog.why_no_rule, just after auditd was started anew: on Ubuntu 26.04 a unit of its own loads the rules after it, and nobody waits for that. So it is asked for ten seconds."""
    for _ in range(RULE_TRIES):
        why = serverlog.why_no_rule()
        if not why:
            break
        sleep(0.5)
    return why


def log_off_the_drive(say):
    """Have the command log kept in memory, so that a drive can be let go; whether it is. Nothing of it holds the drive up, which is to be locked first of all: an auditd that cannot be moved is stopped, and then holds nothing, and that is said."""
    try:
        log_to(MEMORY_LOG)
    except Failed as failed:
        say(f"note: the command log cannot be moved off the drive ({failed}): auditd is stopped, so no program is written down until the restart")
        with contextlib.suppress(Failed):          # the unmounting tells whether something still holds the drive
            run("systemctl", "stop", AUDIT)
        return False
    return True


def log_to_memory(say):
    """Have the command log kept in memory until the next start, and say so, and whether it writes programs down."""
    if not log_off_the_drive(say):
        return
    why = _why_no_rule_now()
    say(f"note: the command log is in memory now, but auditd runs, and {why}" if why else "the command log is in memory now, until the next start")


def journal_in_memory():
    write(JOURNAL_CONF, JOURNAL_TEXT)
    run("systemctl", "restart", "systemd-journald")


def journal_as_before():
    at(JOURNAL_CONF).unlink(missing_ok=True)
    run("systemctl", "restart", "systemd-journald")


# The overlay on /data/work: the machine's own, below and read-only; the drive's, on top and writable

HOLDS_AN_OVERLAY = ("ext4", "xfs")      # what the upper layer may lie on


def free_space(place):
    """(free, total) in bytes of the filesystem mounted at place: the free space is what a program may still write, as df says."""
    held = os.statvfs(at(place))
    return held.f_bavail * held.f_frsize, held.f_blocks * held.f_frsize


def check_filesystem(code, place):
    """A Failed unless the filesystem on the drive can hold the upper layer of an overlay."""
    kind = next((found for _, where, found, _ in Machine().mounts if where == place), "")
    if kind not in HOLDS_AN_OVERLAY:
        an = "an" if kind[:1] in ("a", "e", "i", "o", "u") else "a"
        raise Failed(f"{code} holds {an} {kind or 'unknown'} filesystem: the overlay under {WORK} needs {' or '.join(HOLDS_AN_OVERLAY)}")


def _mounted(target, kind=None):
    return any(where == target and (kind is None or found == kind) for _, where, found, _ in Machine().mounts)


def lower_bind():
    """The machine's own /data/work, bound at LOWER and private (a shared bind would show the overlay in it, too), read-only."""
    at(LOWER).mkdir(parents=True, exist_ok=True)
    run("mount", "--bind", str(at(WORK)), str(at(LOWER)))
    run("mount", "--make-private", str(at(LOWER)))
    run("mount", "-o", "remount,bind,ro", str(at(LOWER)))


def _layer_is_there():
    return _mounted(WORK, "overlay")


def release_lower():
    """Unmount the lower layer, if it is mounted. Not from beneath a layer that could not be unmounted: other programs' mount namespaces have the layer over their own copy of this one, and there it would stay for good, with the drive in use."""
    if _mounted(LOWER) and not _layer_is_there():
        umount(LOWER)


def mount_overlay(place):
    """Everything written under /data/work from now on lands in the drive's folders, which are made if the drive has none yet. The layer's top folder is shown as /data/work itself, so it takes the machine's owner and rights, each time."""
    upper, work = f"{place}/cleanroom/work-upper", f"{place}/cleanroom/work-wd"
    try:
        at(upper).mkdir(parents=True, exist_ok=True)
        at(work).mkdir(parents=True, exist_ok=True)
        _as(at(WORK), at(upper))
    except OSError as error:
        raise Failed(f"the drive's layer cannot be made: {error.strerror}") from None
    run("mount", "-t", "overlay", "overlay", "-o", f"nosuid,nodev,lowerdir={at(LOWER)},upperdir={at(upper)},workdir={at(work)},metacopy=on", str(at(WORK)))


def release_overlay():
    """Unmount the overlay, if it is the overlay that is mounted on /data/work, never the machine's own disk."""
    if _layer_is_there():
        umount(WORK)


def umount_from_no_layer(code, place):
    """The way back of the drive's mount. While its layer could not be unmounted, which was said, it stays: the kernel would let it go, but the drive would be in use through the layer, and `close` goes by where the drive is mounted."""
    if not _layer_is_there():
        umount_if_mounted(code, place)


def bring_card_conf(card, place):
    """Put the machine's card.conf in the drive's layer, in a folder that hides the machine's own card folder (opaque): the settings are the machine's, the state is the drive's.
    Card's folder is an account's, there and here, and in a session before that account could put anything in it, or in its place: so the file is read by a process of that account, through no link, and is
    written new, whatever that process says, as the owner's by whom that process was chosen: the path is not asked about once more, as another folder may lie there by then. While the drive is being opened nobody but root reaches the layer.
    The account's name, and the files that card keeps on the drive which are another's: root left them there, say, or the drive was last used where the account had another number."""
    try:
        text, rights, held = cardapart.conf_of(card)
    except Failed as failed:
        raise Failed(f"card.conf cannot be brought to the drive: {failed}") from None
    try:
        own = _folder_in_the_layer(at(f"{place}/cleanroom/work-upper"), PurePosixPath(card).relative_to(WORK))
        _give(held, own)
        _take_away(own / "card.conf")
        with open(os.open(own / "card.conf", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as new:
            new.write(text)
            os.fchown(new.fileno(), held.st_uid, held.st_gid)
            os.fchmod(new.fileno(), rights & 0o644)          # read by whom it was, written by its owner alone, and no program
        os.setxattr(own, "trusted.overlay.opaque", b"y")
        others = [name for name in cardowner.KEPT_THERE if name != "card.conf" and os.path.lexists(own / name) and cardowner.number_of(own / name) != held.st_uid]
    except OSError as error:
        raise Failed(f"card.conf cannot be brought to the drive: {error.strerror}") from None
    return cardowner.name_of(held.st_uid), others


def _folder_in_the_layer(top, inner):
    """A folder of the layer, made if it is not there. What is no folder on the way to it (a link, a file, the overlay's own mark of what was deleted) is taken away: it would lead root elsewhere."""
    top.mkdir(parents=True, exist_ok=True)
    for name in inner.parts:
        top = top / name
        if not (os.path.lexists(top) and stat.S_ISDIR(top.lstat().st_mode)):
            _take_away(top)
            top.mkdir()
    return top


def _take_away(path):
    """Take away whatever is there: a file, a link itself, a folder with all that is in it; nothing if nothing is."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif os.path.lexists(path):
        path.unlink()


def is_whiteout(path):
    """A file that the overlay uses to say that the machine's own file below is deleted: a character device with no number."""
    held = os.lstat(path)
    return stat.S_ISCHR(held.st_mode) and held.st_rdev == 0


def changed_in_session(place, card):
    """The machine's own files that the drive's layer changes or hides: (changed, deleted), as paths under /data/work. The card's folder is left out: cleanroom made it."""
    top = at(f"{place}/cleanroom/work-upper")
    skip = PurePosixPath(card).relative_to(WORK) if card else None
    changed, deleted = [], []
    for folder, names, files in os.walk(top):
        here = PurePosixPath(folder).relative_to(top)
        if skip is not None and (here == skip or skip in here.parents):
            names[:] = []
            continue
        for name in sorted([*files, *names]):
            path, mine = Path(folder) / name, here / name
            if os.path.lexists(at(LOWER) / mine):
                if is_whiteout(path):
                    deleted.append(str(mine))
                elif path.is_file():
                    changed.append(str(mine))
    return sorted(changed), sorted(deleted)


def _as(one, other):
    """Give other the owner and the rights of one."""
    _give(one.stat(), other)


def _give(held, other):
    """Give a file or a folder this owner, this group and these rights."""
    shutil.chown(other, held.st_uid, held.st_gid)
    other.chmod(held.st_mode & 0o7777)


def conditional_programs():
    """The units of server-boot's programs that start only while the file of an open drive is there (add --only-if-exists), whether or not they run."""
    return _programs_with("only_if")


def programs_to_leave():
    """The units of server-boot's programs that must not run while a drive is open (add --not-if-exists)."""
    return _programs_with("not_if")


def _programs_with(condition):
    """The units whose first line keeps this condition for the file of an open drive."""
    found = []
    for path in sorted(at(UNITS).glob("server-boot-*.service")):
        try:
            first = path.read_text(encoding="utf-8").partition("\n")[0]
            meta = json.loads(first[len("# server-boot "):]) if first.startswith("# server-boot ") else None
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get(condition) == OPEN:
            found.append(path.name)
    return found
