"""server-setup log-folders status: a read-only look at whether the command log and the journal are kept on /data/work as log-folders leaves them: where
each lies, the settings that keep a full disk from stopping the box, the three drop-ins, whether auditd and journald run, whether /data/work is a disk of its
own, and how much is kept. At the machine itself, as root; it changes nothing. PLAN.md, Settled 165 and 166."""
import contextlib
import os
from pathlib import Path

from servertools import serverlog, serverlogfolders, serverplace, serverreport
from servertools.serverplace import Place

ROOT = Path("/")
PLACE = Place("here")
CEILING = serverlog.CEILING
LAYERED = "note: the system disk is read-only under a layer in memory: this is how it is until the next start; what was changed under the layer is gone then"
NEEDS_ROOT = "not root: it reads files only root can read: run it with sudo; nothing was changed"


def run_command(argv):
    """Run a program and give its exit code."""
    return serverlogfolders.run_command(argv)


def _audit_settings():
    """Read auditd.conf settings; None if unreadable."""
    path = ROOT / serverlogfolders.AUDIT_CONF.lstrip("/")
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return None
    found = {}
    for line in content.splitlines():
        stripped = line.strip()
        if "=" in stripped:
            key_part = stripped.split("=")[0].strip()
            val_part = stripped.split("=", 1)[1].strip()
            found[key_part] = val_part
    return found


def _check_audit_place(settings):
    """Check the audit log's place."""
    looked = "the audit log's place"
    expected = "/data/work/log/audit/audit.log"
    if settings is None:
        found = "auditd's settings cannot be read"
        verdict = "not ok"
    else:
        found = settings.get("log_file", "not set")
        verdict = "ok" if found == expected else "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _check_audit_disk(settings):
    """Check auditd on a full or failing disk."""
    looked = "auditd on a full or failing disk"
    expected = "ignore"
    keys = ["disk_full_action", "disk_error_action", "space_left_action", "admin_space_left_action"]
    if settings is None:
        found = "auditd's settings cannot be read"
        verdict = "not ok"
    else:
        bad = []
        all_ignore = True
        for key in keys:
            val = settings.get(key, "not set")
            if val != "ignore":
                all_ignore = False
                bad.append(f"{key} {val}")
        if all_ignore:
            found = "ignore"
            verdict = "ok"
        else:
            found = ", ".join(bad)
            verdict = "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _check_audit_ceiling(settings):
    """Check the audit log's ceiling."""
    looked = "the audit log's ceiling"
    num_logs = str(serverlog.CEILING["num_logs"])
    max_log_file = str(serverlog.CEILING["max_log_file"])
    max_log_file_action = serverlog.CEILING["max_log_file_action"]
    expected = f"{num_logs} files of {max_log_file} MB, {max_log_file_action}"
    if settings is None:
        found = "auditd's settings cannot be read"
        verdict = "not ok"
    else:
        n = settings.get("num_logs", "not set")
        m = settings.get("max_log_file", "not set")
        a = settings.get("max_log_file_action", "not set")
        found = f"{n} files of {m} MB, {a}"
        verdict = "ok" if found == expected else "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _check_journal_place():
    """Check the journal's place."""
    looked = "the journal's place"
    expected = f"a link to {serverlogfolders.JOURNAL_DIR}"
    j_var = ROOT / "var/log/journal"
    if j_var.is_symlink():
        target = os.readlink(j_var)
        found = f"a link to {target}"
        verdict = "ok" if target == serverlogfolders.JOURNAL_DIR else "not ok"
    elif j_var.is_dir():
        found = "a folder on the system disk"
        verdict = "not ok"
    else:
        found = "missing"
        verdict = "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _dropin_ok(path_const, text_const):
    """True if drop-in matches exactly."""
    path = ROOT / path_const.lstrip("/")
    try:
        return path.read_text(encoding="utf-8") == text_const
    except OSError:
        return False


def _check_dropins():
    """Check the drop-ins."""
    looked = "the drop-ins"
    expected = "all three as written"
    items = [
        (serverlogfolders.AUDIT_DROPIN, serverlogfolders.AUDIT_DROPIN_TEXT),
        (serverlogfolders.JOURNAL_CONF, serverlogfolders.JOURNAL_CONF_TEXT),
        (serverlogfolders.JOURNAL_FLUSH_DROPIN, serverlogfolders.JOURNAL_FLUSH_TEXT),
    ]
    missing = [p for p, t in items if not _dropin_ok(p, t)]
    if not missing:
        found = "all three as written"
        verdict = "ok"
    else:
        found = "missing or changed: " + ", ".join(missing)
        verdict = "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _check_services():
    """Check auditd and journald are running."""
    looked = "auditd and journald"
    expected = "both running"
    audit_code = run_command(["systemctl", "is-active", "--quiet", "auditd"])
    journald_code = run_command(["systemctl", "is-active", "--quiet", "systemd-journald"])
    audit_running = audit_code == 0
    journald_running = journald_code == 0
    if audit_running and journald_running:
        found = "both running"
        verdict = "ok"
    elif not audit_running and not journald_running:
        found = "auditd and systemd-journald are not running"
        verdict = "not ok"
    elif not audit_running:
        found = "auditd is not running"
        verdict = "not ok"
    else:
        found = "systemd-journald is not running"
        verdict = "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _check_rule():
    """Check that the kernel holds the rule by which programs are written down: auditd runs without it too."""
    why = serverlog.why_no_rule()
    return serverreport.Check("our rule, by which programs are written down", "loaded", why or "loaded", "not ok" if why else "ok")


def _check_work_mount():
    """Check /data/work is a disk of its own."""
    looked = "/data/work"
    expected = "a disk of its own"
    try:
        content = (ROOT / "proc/mounts").read_text(encoding="utf-8")
    except OSError:
        found = "/proc/mounts cannot be read"
        verdict = "not ok"
        return serverreport.Check(looked, expected, found, verdict)
    device = None
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            dev, mount_point = parts[0], parts[1]
            if mount_point == serverlogfolders.WORK and dev.startswith("/dev/"):
                device = dev
                break
    if device:
        found = device
        verdict = "ok"
    else:
        found = "the system disk"
        verdict = "not ok"
    return serverreport.Check(looked, expected, found, verdict)


def _fmt_size(b):
    """Format size in bytes."""
    if b < 1024:
        return f"{b} bytes"
    if b < 1048576:
        return f"{b/1024:.1f} KiB"
    return f"{b/1048576:.1f} MiB"


def _dir_stats(root_path, recursive=False):
    """Count files and sum sizes in dir."""
    count = 0
    total_size = 0
    if root_path.is_dir():
        iterator = root_path.rglob("*") if recursive else root_path.iterdir()
        for item in iterator:
            if item.is_file() and not item.is_symlink():
                try:
                    total_size += item.stat().st_size
                    count += 1
                except OSError:
                    pass
    return count, total_size


def _fmt_stat(count, size):
    """Format stat as string."""
    plural = "file" if count == 1 else "files"
    return f"{count} {plural}, {_fmt_size(size)}"


def _check_whose():
    """Check that nobody but root could change the folders of the logs."""
    why, wanted = serverlogfolders.why_not_roots(), "root's alone"
    missing = serverlogfolders.not_there_yet()
    if missing and not why:
        return serverreport.Check("the folders of the logs", "", f"not there yet: {', '.join(missing)}", "to note")
    return serverreport.Check("the folders of the logs", wanted, why or wanted, "not ok" if why else "ok")


def _check_kept_there():
    """Check what is kept there."""
    looked = "kept there"
    expected = ""
    audit_dir = ROOT / serverlogfolders.AUDIT_DIR.lstrip("/")
    journal_dir = ROOT / serverlogfolders.JOURNAL_DIR.lstrip("/")
    a_count, a_size = _dir_stats(audit_dir, False)
    j_count, j_size = _dir_stats(journal_dir, True)
    if a_count == 0 and j_count == 0:
        found = "nothing yet"
    else:
        a_str = _fmt_stat(a_count, a_size)
        j_str = _fmt_stat(j_count, j_size)
        found = f"audit log {a_str}; journal {j_str}"
    return serverreport.Check(looked, expected, found, "to note")


def status():
    """Say whether logs are kept on /data/work; the exit code."""
    if os.geteuid() != 0:
        return PLACE.fail(f"log-folders status: {NEEDS_ROOT}", 251)
    settings = _audit_settings()
    checks = [
        _check_audit_place(settings),
        _check_audit_disk(settings),
        _check_audit_ceiling(settings),
        _check_journal_place(),
        _check_dropins(),
        _check_services(),
        _check_rule(),
        _check_work_mount(),
        _check_whose(),
        _check_kept_there(),
    ]
    lines = [serverreport.line(c) for c in checks]
    words, well = serverreport.total("log-folders status", checks)
    lines.append(words)
    with contextlib.suppress(OSError):          # _check_work_mount has said that it cannot be read
        if serverplace.is_layered():
            lines.insert(0, LAYERED)
    for line in lines:
        PLACE.say(f"log-folders status: {line}")
    return 0 if well else 251
