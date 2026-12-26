"""server-setup log-folders: the command log (auditd) and the terminal recordings (tlog, in the journal) kept on /data/work, so that they last through a restart under the read-only root. At the machine itself, as root, before read-only on. PLAN.md, Settled 165."""
import grp
import os
import shutil
import subprocess
from pathlib import Path

from servertools import rootsown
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
    """Run a program and give its exit code."""
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=False).returncode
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
    """Check if files would overwrite existing ones in WORK."""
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
    conf_path = ROOT / AUDIT_CONF.lstrip("/")
    if not _audit_conf_is_done(conf_path, log_group):
        return False
    if not _journal_link_is_done():
        return False
    return _dropins_are_done()


def _make_dirs(dry_run, log_group=None):
    """Make directories."""
    audit_path = ROOT / AUDIT_DIR.lstrip("/")
    journal_path = ROOT / JOURNAL_DIR.lstrip("/")
    if dry_run:
        _say(f"would make {AUDIT_DIR} and {JOURNAL_DIR}")
        return
    try:
        audit_path.mkdir(parents=True, exist_ok=True)
        os.chmod(audit_path, 0o750)
        if log_group:
            gid = grp.getgrnam(log_group).gr_gid
            os.chown(audit_path, -1, gid)
        journal_path.mkdir(parents=True, exist_ok=True)
        os.chmod(journal_path, 0o2755)
    except OSError as e:
        raise _Cannot(f"{e.filename} cannot be written: {e.strerror}; what was done before it is kept")


def _stop_auditd(dry_run):
    """Stop auditd."""
    if dry_run:
        _say("would stop auditd")
        return
    code = run_command(["systemctl", "stop", "auditd"])
    if code != 0:
        raise _ServiceFail(code, "stop auditd")


def _move_audit_logs(dry_run):
    """Move audit logs."""
    src = ROOT / "var/log/audit"
    dst = ROOT / AUDIT_DIR.lstrip("/")
    if not src.is_dir() or not any(src.iterdir()):
        return
    if dry_run:
        _say(f"would move entries from {src} to {AUDIT_DIR}")
        return
    try:
        for entry in src.iterdir():
            shutil.move(str(entry), str(dst / entry.name))
    except OSError as e:
        raise _Cannot(f"{e.filename} cannot be moved: {e.strerror}; what was done before it is kept")


def _write_audit_conf(dry_run, log_group=None):
    """Write auditd.conf settings."""
    path = ROOT / AUDIT_CONF.lstrip("/")
    if dry_run:
        _say(f"would update {AUDIT_CONF}")
        return
    keys_map = {"log_file": "/data/work/log/audit/audit.log", "disk_full_action": "ignore", "disk_error_action": "ignore",
                "space_left_action": "ignore", "admin_space_left_action": "ignore"}
    if log_group:
        keys_map["log_group"] = log_group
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
        path.write_text("".join(new_lines), encoding="utf-8")
    except OSError as e:
        raise _Cannot(f"{path} cannot be written: {e.strerror}; what was done before it is kept")


def _write_dropins(dry_run):
    """Write systemd drop-ins."""
    dropin_path = ROOT / AUDIT_DROPIN.lstrip("/")
    journal_path = ROOT / JOURNAL_CONF.lstrip("/")
    flush_path = ROOT / JOURNAL_FLUSH_DROPIN.lstrip("/")

    if dry_run:
        _say(f"would write {AUDIT_DROPIN}, {JOURNAL_CONF} and {JOURNAL_FLUSH_DROPIN}")
        return

    try:
        dropin_path.parent.mkdir(parents=True, exist_ok=True)
        dropin_path.write_text(AUDIT_DROPIN_TEXT, encoding="utf-8")
        journal_path.parent.mkdir(parents=True, exist_ok=True)
        journal_path.write_text(JOURNAL_CONF_TEXT, encoding="utf-8")
        flush_path.parent.mkdir(parents=True, exist_ok=True)
        flush_path.write_text(JOURNAL_FLUSH_TEXT, encoding="utf-8")
    except OSError as e:
        raise _Cannot(f"{e.filename} cannot be written: {e.strerror}; what was done before it is kept")


def _reload_and_start_auditd(dry_run):
    """Reload daemon and start auditd."""
    if dry_run:
        _say("would reload daemon and start auditd")
        return
    code = run_command(["systemctl", "daemon-reload"])
    if code != 0:
        raise _ServiceFail(code, "daemon-reload")
    code = run_command(["systemctl", "start", "auditd"])
    if code != 0:
        raise _ServiceFail(code, "start auditd")


def _move_journal(dry_run):
    """Move journal directory."""
    src = ROOT / "var/log/journal"
    dst = ROOT / JOURNAL_DIR.lstrip("/")
    if src.is_symlink():
        return
    if dry_run:
        _say(f"would move {src} to {JOURNAL_DIR} and link it")
        return
    try:
        if src.is_dir():
            for entry in src.iterdir():
                shutil.move(str(entry), str(dst / entry.name))
            src.rmdir()
        os.symlink(JOURNAL_DIR, src)
    except OSError as e:
        raise _Cannot(f"{e.filename} cannot be written: {e.strerror}; what was done before it is kept")


def _restart_journald(dry_run):
    """Restart journald."""
    if dry_run:
        _say("would restart systemd-journald")
        return
    code = run_command(["systemctl", "restart", "systemd-journald"])
    if code != 0:
        raise _ServiceFail(code, "restart systemd-journald")


class _Cannot(Exception):
    """Raised when a path cannot be made."""
    def __init__(self, words):
        self.words = words


class _ServiceFail(Exception):
    """Raised when systemctl fails."""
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
    steps = [lambda: _make_dirs(dry_run, log_group), lambda: _stop_auditd(dry_run), lambda: _move_audit_logs(dry_run),
             lambda: _write_audit_conf(dry_run, log_group), lambda: _write_dropins(dry_run), lambda: _reload_and_start_auditd(dry_run),
             lambda: _move_journal(dry_run), lambda: _restart_journald(dry_run)]
    try:
        for step in steps:
            step()
    except _ServiceFail as e:
        return _fail(f"systemctl {e.words} failed (exit {e.code}): what was done before it is kept; run it again", 250)
    except _Cannot as e:
        return _fail(e.words, 250)
    if dry_run:
        _say("--dry-run: nothing was changed")
    else:
        _say("done: the log is kept on /data/work")
    return 0
