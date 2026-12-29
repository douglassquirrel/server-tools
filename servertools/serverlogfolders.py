"""server-setup log-folders: the command log (auditd) and the terminal recordings (tlog, in the journal) kept on /data/work, so that they last through a restart under the read-only root. At the machine itself, as root, before read-only on. PLAN.md, Settled 165 and 364."""
import contextlib
import errno
import grp
import itertools
import os
import shutil
import subprocess
from pathlib import Path

from servertools import rootsown, stops
from servertools.serverplace import Place
from servertools.whoseplace import on_the_way

ROOT = Path("/")
WORK = "/data/work"
LOG_DIR = WORK + "/log"
AUDIT_DIR = LOG_DIR + "/audit"
JOURNAL_DIR = LOG_DIR + "/journal"
KEPT_IN = (LOG_DIR, AUDIT_DIR, JOURNAL_DIR)
AUDIT_CONF = "/etc/audit/auditd.conf"
AUDIT_RULES = "/etc/audit/rules.d/60-server-tools.rules"
AUDIT_DROPIN = "/etc/systemd/system/auditd.service.d/server-tools-work.conf"
JOURNAL_CONF = "/etc/systemd/journald.conf.d/server-tools-keep.conf"
JOURNAL_FLUSH_DROPIN = "/etc/systemd/system/systemd-journal-flush.service.d/server-tools-work.conf"
HALF = ".server-tools-moving-"          # how the name of a file begins that is being copied
JOURNAL_FILE = ".journal"
PLACE = Place("here")

AUDIT_DROPIN_TEXT = ("# server-tools log-folders: the audit log is on /data/work: wait for the disk, try again until it is there, never fail the box without it.\n"
                    "[Unit]\nAfter=data-work.mount\nWants=data-work.mount\nStartLimitIntervalSec=0\n"
                    "[Service]\nRestart=always\nRestartSec=2\nRestartPreventExitStatus=\n")

JOURNAL_CONF_TEXT = ("# server-tools log-folders: keep the journal, with tlog's recordings, on /data/work.\n"
                     "[Journal]\nStorage=persistent\nSystemMaxUse=1G\nSystemMaxFileSize=128M\n")

JOURNAL_FLUSH_TEXT = ("# server-tools log-folders: flush the journal to /data/work only once the disk is mounted (systemd does not follow the link "
                      "/var/log/journal when it orders mounts).\n[Unit]\nRequiresMountsFor=/data/work\n")


def _say(line):
    """Say a line with the log-folders prefix."""
    PLACE.say(f"log-folders: {line}")


def _fail(words, code):
    """Fail with the log-folders prefix; returns the exit code."""
    return PLACE.fail(f"log-folders: {words}", code)


def run_command(argv):
    """Run a program, in a session of its own, which the terminal's Ctrl-C does not reach, and give its exit code."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=False, start_new_session=True).returncode
    except OSError:
        return 127


def _check_root():
    """Check if running as root."""
    if os.geteuid() != 0:
        return "not root: log-folders changes the system: run it with sudo"
    return None


def _check_mounts(work_on_system):
    """Check that /data/work is mounted from disk if required."""
    try:
        content = (ROOT / "proc/mounts").read_text(encoding="utf-8")
    except OSError as e:
        return f"/proc/mounts cannot be read: {e.strerror}"
    if work_on_system:
        return None
    found = False
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            device, mount_point = parts[0], parts[1]
            if mount_point == WORK and device.startswith("/dev/"):
                found = True
                break
    if not found:
        return (f"{WORK} is not a disk of its own: what is written there is in the memory layer, and gone at the next start; "
                "mount its disk first (to go on all the same: --work-on-the-system-disk)")
    return None


def why_not_roots():
    """Why the folders of the logs are not root's alone, from the first folder down, in words; None if they are, or are not there yet. Whoever could change one could read, forge or hide the logs, and lead root elsewhere by a link."""
    above = rootsown.first_of_these_not_ours(on_the_way(os.path.dirname(WORK), ROOT))
    if above:
        return _not_roots(*rootsown.shown(above, ROOT))
    for folder in (WORK, *KEPT_IN):
        place = ROOT / folder.lstrip("/")
        found = rootsown.first_not_ours(place) if os.path.lexists(place) else None
        if not found:
            continue
        says = found.partition(": ")[2]
        if says == rootsown.NO_FOLDER:
            return f"{folder} is a link or a file, and no folder: the logs are kept through none: look at it, and take it out of the way"
        return _not_roots(folder, says)
    return None


def _not_roots(folder, says):
    """The words for a folder that another account than root could change."""
    return (f"{folder} can be changed by another account than root ({says}), who could read, forge or take away the logs there, or lead root elsewhere. "
            f"Look at what lies in it, then: sudo chown root:root {folder}; sudo chmod go-w {folder}")


def not_there_yet():
    """The folders of the logs that are not there."""
    return [folder for folder in KEPT_IN if not os.path.lexists(ROOT / folder.lstrip("/"))]


def _check_audit_setup():
    """Check if auditd is set up."""
    conf_path = ROOT / AUDIT_CONF.lstrip("/")
    rules_path = ROOT / AUDIT_RULES.lstrip("/")
    if not conf_path.is_file() or not rules_path.is_file():
        return "auditd is not set up here: run server-setup log on first"
    return None


def _check_journal_link():
    """Check if /var/log/journal is a link to the wrong place."""
    j_var = ROOT / "var/log/journal"
    if j_var.is_symlink():
        target = os.readlink(j_var)
        if target != JOURNAL_DIR:
            return f"/var/log/journal is a link to {target}, not to {JOURNAL_DIR}: take it away first"
    return None


def _check_existing_files():
    """Check if files would overwrite existing ones in WORK. After a run that did not come to its end they are ours, and what was written since goes beside them."""
    if _begun().exists():
        return None
    audit_src = ROOT / "var/log/audit"
    if audit_src.is_dir():
        for entry in audit_src.iterdir():
            dst = ROOT / AUDIT_DIR.lstrip("/") / entry.name
            if dst.exists():
                return f"{AUDIT_DIR}/{entry.name} is there already: nothing is written over a file"

    journal_src = ROOT / "var/log/journal"
    if journal_src.is_dir() and not journal_src.is_symlink():
        for entry in journal_src.iterdir():
            dst = ROOT / JOURNAL_DIR.lstrip("/") / entry.name
            if dst.exists():
                return f"{JOURNAL_DIR}/{entry.name} is there already: nothing is written over a file"
    return None


def _audit_conf_is_done(path, log_group=None):
    """True if auditd.conf has all five settings as written by this module."""
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    keys_map = {
        "log_file": "/data/work/log/audit/audit.log",
        "disk_full_action": "ignore",
        "disk_error_action": "ignore",
        "space_left_action": "ignore",
        "admin_space_left_action": "ignore",
    }
    if log_group:
        keys_map["log_group"] = log_group
    found = {}
    for line in content.splitlines():
        stripped = line.strip()
        if "=" in stripped:
            key_part = stripped.split("=")[0].strip()
            val_part = stripped.split("=", 1)[1].strip()
            if key_part in keys_map:
                found[key_part] = val_part
    return found == keys_map


def _dropins_are_done():
    """True if the systemd drop-ins hold exactly the text written by this module."""
    dropin_path = ROOT / AUDIT_DROPIN.lstrip("/")
    journal_path = ROOT / JOURNAL_CONF.lstrip("/")
    flush_path = ROOT / JOURNAL_FLUSH_DROPIN.lstrip("/")
    if not dropin_path.is_file() or not journal_path.is_file() or not flush_path.is_file():
        return False
    try:
        if dropin_path.read_text(encoding="utf-8") != AUDIT_DROPIN_TEXT:
            return False
        if journal_path.read_text(encoding="utf-8") != JOURNAL_CONF_TEXT:
            return False
        if flush_path.read_text(encoding="utf-8") != JOURNAL_FLUSH_TEXT:
            return False
    except OSError:
        return False
    return True


def _journal_link_is_done():
    """True if /var/log/journal is a link to JOURNAL_DIR."""
    j_var = ROOT / "var/log/journal"
    if not j_var.is_symlink():
        return False
    return os.readlink(j_var) == JOURNAL_DIR


def _already_done(log_group=None):
    """Check if the setup is already complete."""
    if _begun().exists():
        return False
    conf_path = ROOT / AUDIT_CONF.lstrip("/")
    if not _audit_conf_is_done(conf_path, log_group):
        return False
    if not _journal_link_is_done():
        return False
    return _dropins_are_done()


def _begun():
    """The mark of a run that has not come to its end: what lies in the new folders is ours then, and no reason to refuse."""
    return ROOT / LOG_DIR.lstrip("/") / ".log-folders-begun"


def _shown(path):
    """A path as the machine has it."""
    return f"/{os.path.relpath(path, ROOT)}"


def _cannot(path, error):
    return _Cannot(f"{_shown(path)} cannot be written: {error.strerror or error}; what was done before it is kept: run it again")


def _call(*argv):
    code = run_command(list(argv))
    if code != 0:
        raise _ServiceFail(code, " ".join(argv))


def _make_dirs(dry_run, log_group=None):
    """Make directories, and take away the halves of files that a run which was cut off left there."""
    audit_path = ROOT / AUDIT_DIR.lstrip("/")
    journal_path = ROOT / JOURNAL_DIR.lstrip("/")
    if dry_run:
        _say(f"would make {AUDIT_DIR} and {JOURNAL_DIR}")
        return
    try:
        audit_path.mkdir(parents=True, exist_ok=True)
        _begun().touch()
        os.chmod(audit_path, 0o750)
        if log_group:
            gid = grp.getgrnam(log_group).gr_gid
            os.chown(audit_path, -1, gid)
        journal_path.mkdir(parents=True, exist_ok=True)
        os.chmod(journal_path, 0o2755)
        for half in [*audit_path.rglob(f"{HALF}*"), *journal_path.rglob(f"{HALF}*")]:
            half.unlink()
    except OSError as e:
        raise _cannot(e.filename or audit_path, e) from None


def _stop_auditd(dry_run):
    """Stop auditd."""
    if dry_run:
        _say("would stop auditd")
        return
    _call("systemctl", "stop", "auditd")


def _logs_again():
    """After a run that failed: both logs written on a disk again, and in words whether they are: nobody else would see that a log is not kept."""
    flushed = run_command(["journalctl", "--flush"]) == 0
    run_command(["systemctl", "start", "auditd"])
    journal = "" if flushed and not _journal_in_memory() else "; the journal, with the terminal recordings, is written in memory only and is lost at a restart: before one, run this again until it says done"
    return journal + ("; auditd runs" if _auditd_runs() else "; auditd does NOT run, so no command is written down: sudo systemctl start auditd")


def _journal_in_memory():
    """Whether journald writes in memory: its files there go when it is told to write on the disk and can; `--flush` ends well either way. (A folder with a dot in its name is a service's own journal.)"""
    return any("." not in path.parent.name for path in (ROOT / "run/log/journal").glob(f"*/*{JOURNAL_FILE}"))


def _auditd_runs():
    return run_command(["systemctl", "is-active", "--quiet", "auditd"]) == 0


def _free(path):
    """This name, or the first one like it that is not taken: by a run before this one, after which the old place was written on. auditd and the journal both read each."""
    stem, end = (f"{path.name[:-len(JOURNAL_FILE)]}@before-", JOURNAL_FILE) if path.name.endswith(JOURNAL_FILE) else (f"{path.name}.", "")
    names = itertools.chain([path], (path.with_name(f"{stem}{number}{end}") for number in itertools.count(1)))
    return next(name for name in names if not os.path.lexists(name))


def _on_the_disk(path):
    """Have a file, or the names in a folder, written on the disk itself before anything else is done."""
    number = os.open(path, os.O_RDONLY)
    try:
        os.fsync(number)
    finally:
        os.close(number)


def _move_file(source, target):
    """Move one file, whole or not at all: on another disk it is copied under a name of ours first, readable by root alone until it is whole. The new name is on its disk before the old one goes, so a cut between the last two steps leaves the file in both places, and a half
    that is found always has its source still."""
    target = _free(target)
    half = target.with_name(f"{HALF}{target.name}")
    try:
        os.rename(source, target)
        return
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise _cannot(target, error) from None
    try:
        if not source.is_symlink():
            os.close(os.open(half, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        shutil.copy2(source, half, follow_symlinks=False)
        _on_the_disk(half)
        os.replace(half, target)
        _on_the_disk(target.parent)
        source.unlink()
    except OSError as error:
        with contextlib.suppress(OSError):
            half.unlink()
        raise _cannot(target, error) from None


def _move_all(source, target):
    """Move all that a folder holds into another, folder by folder."""
    for entry in sorted(source.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            _move_file(entry, target / entry.name)
            continue
        inside = target / entry.name
        try:
            if not inside.is_dir():
                inside.mkdir()
                shutil.copystat(entry, inside)
            _move_all(entry, inside)
            entry.rmdir()
        except OSError as error:
            raise _cannot(inside, error) from None


def _move_audit_logs(dry_run):
    """Move audit logs."""
    src = ROOT / "var/log/audit"
    if not src.is_dir() or not any(src.iterdir()):
        return
    if dry_run:
        _say(f"would move entries from {src} to {AUDIT_DIR}")
        return
    _move_all(src, ROOT / AUDIT_DIR.lstrip("/"))


def _write_audit_conf(dry_run, log_group=None):
    """Write auditd.conf settings, whole or not at all."""
    path = ROOT / AUDIT_CONF.lstrip("/")
    if dry_run:
        _say(f"would update {AUDIT_CONF}")
        return
    keys_map = {"log_file": "/data/work/log/audit/audit.log", "disk_full_action": "ignore", "disk_error_action": "ignore",
                "space_left_action": "ignore", "admin_space_left_action": "ignore"}
    if log_group:
        keys_map["log_group"] = log_group
    new = path.with_name(f"{path.name}.server-tools-new")
    try:
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines, seen = [], set()
        for line in lines:
            stripped = line.strip()
            key_part = stripped.split("=")[0].strip() if "=" in stripped else None
            if key_part in keys_map:
                new_lines.append(f"{key_part} = {keys_map[key_part]}\n")
                seen.add(key_part)
            else:
                new_lines.append(line)
        for key, val in keys_map.items():
            if key not in seen:
                new_lines.append(f"{key} = {val}\n")
        new.write_text("".join(new_lines), encoding="utf-8")
        shutil.copymode(path, new)
        with open(new, "rb") as written:
            os.fsync(written.fileno())
        os.replace(new, path)
    except OSError as e:
        with contextlib.suppress(OSError):
            new.unlink()
        raise _cannot(path, e) from None


def _write_dropins(dry_run):
    """Write systemd drop-ins."""
    if dry_run:
        _say(f"would write {AUDIT_DROPIN}, {JOURNAL_CONF} and {JOURNAL_FLUSH_DROPIN}")
        return
    for name, text in ((AUDIT_DROPIN, AUDIT_DROPIN_TEXT), (JOURNAL_CONF, JOURNAL_CONF_TEXT), (JOURNAL_FLUSH_DROPIN, JOURNAL_FLUSH_TEXT)):
        path = ROOT / name.lstrip("/")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError as e:
            raise _cannot(path, e) from None


def _reload_and_start_auditd(dry_run):
    """Reload daemon and start auditd."""
    if dry_run:
        _say("would reload daemon and start auditd")
        return
    _call("systemctl", "daemon-reload")
    _call("systemctl", "start", "auditd")


def _move_journal(dry_run):
    """Move journal directory. journald is told first to let go of its files: one that it put aside in the midst of the move had made it fail, and what it wrote between the move and its restart was lost. It writes in memory from then on, and _restart_journald has it
    bring that along."""
    src = ROOT / "var/log/journal"
    if src.is_symlink():
        return
    if dry_run:
        _say(f"would move {src} to {JOURNAL_DIR} and link it")
        return
    run_command(["journalctl", "--relinquish-var"])
    if src.is_dir():
        _move_all(src, ROOT / JOURNAL_DIR.lstrip("/"))
    try:
        if src.is_dir():
            src.rmdir()
        os.symlink(JOURNAL_DIR, src)
    except OSError as e:
        raise _cannot(src, e) from None


def _restart_journald(dry_run):
    """Restart journald."""
    if dry_run:
        _say("would restart systemd-journald")
        return
    _call("systemctl", "restart", "systemd-journald")
    _call("journalctl", "--flush")


class _Cannot(Exception):
    """Raised when a path cannot be made."""
    def __init__(self, words):
        self.words = words


class _ServiceFail(Exception):
    """Raised when systemctl or journalctl fails."""
    def __init__(self, code, words):
        self.code = code
        self.words = words


def log_folders(dry_run, work_on_system, log_group=None):
    """Set up log folders on /data/work."""
    err = _check_root() or _check_mounts(work_on_system) or why_not_roots() or _check_audit_setup() or _check_journal_link() or _check_existing_files()
    if err:
        return _fail(f"{err}; nothing was changed", 249)
    if log_group:
        try:
            grp.getgrnam(log_group)
        except KeyError:
            return _fail(f"there is no group {log_group} on this machine; nothing was changed", 249)
    if _already_done(log_group):
        _say("nothing to do: the log is kept on /data/work already")
        return 0
    if dry_run:
        for step in _steps(True, log_group):
            step()
        _say("--dry-run: nothing was changed")
        return 0
    return stops.unbroken(lambda: _change(log_group), _fail)


def _steps(dry_run, log_group):
    return [lambda: _make_dirs(dry_run, log_group), lambda: _stop_auditd(dry_run), lambda: _move_audit_logs(dry_run),
            lambda: _write_audit_conf(dry_run, log_group), lambda: _write_dropins(dry_run), lambda: _reload_and_start_auditd(dry_run),
            lambda: _move_journal(dry_run), lambda: _restart_journald(dry_run)]


def _change(log_group):
    """All the steps, to the end; the exit code. However it ends, auditd is started again and the journal written on a disk, and it is said where one is not."""
    try:
        for step in _steps(False, log_group):
            step()
        if not _auditd_runs() or _journal_in_memory():          # the mark stays, so that the next run does not say "nothing to do"
            return _fail(f"the log folders are on /data/work{_logs_again()}", 250)
        _begun().unlink()
    except _ServiceFail as e:
        return _fail(f"{e.words} failed (exit {e.code}): what was done before it is kept; run it again{_logs_again()}", 250)
    except _Cannot as e:
        return _fail(f"{e.words}{_logs_again()}", 250)
    except OSError as e:
        return _fail(f"{_cannot(_begun(), e).words}{_logs_again()}", 250)
    _say("done: the log is kept on /data/work")
    return 0
