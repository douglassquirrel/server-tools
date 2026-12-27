"""server-setup log on and log off: set up the command log kept on a server itself (tlog for people at a terminal,
auditd for every program started), and take it away again, changing our own files and the few system settings PLAN.md
names, and nothing else. PLAN.md, "server-setup log (planned)", "How it is built", 67b, says what it does; the read
and `log status` are serverlog's.
"""
import re
import shlex
import subprocess
import sys

from servertools import serverdriver, serverfromfolder, serverlog, serverplace, servers, typed

TIME_LIMIT = 120
INSTALL_TIME_LIMIT = 900
PROVE = "systemctl stop server-tools-log-revert.timer && echo @@kept@@"
OFF = typed.there("server-setup", "read-only", "off", "--here")
LAYERED_MSG = ("log on: the system disk is read-only under a layer in memory: what log on writes now would be gone at the next start, "
               f"and the command log with it: at the machine, run {OFF} and restart it first; "
               "nothing was changed")
LAYERED_OFF = ("log off: the system disk is read-only under a layer in memory: what log off takes away now would be back at the next start: "
               f"at the machine, run {OFF} and restart it first; nothing was changed")


def _write_lines(path, text, mode):
    lines = []
    quoted = " ".join(shlex.quote(line) for line in text.splitlines())
    lines.append(f"printf '%s\\n' {quoted} > {path}.new")
    lines.append(f"chmod {mode} {path}.new")
    lines.append(f"mv {path}.new {path}")
    return lines

def saved_values(text):
    if not text:
        return ()
    found = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if key in serverlog.CEILING and re.fullmatch(r"[A-Za-z0-9_]+", value):
            found[key] = value
    result = []
    for k in serverlog.CEILING:
        if k in found:
            result.append((k, found[k]))
    return tuple(result)

def _audit_lines():
    sv = serverlog.SAVED_FILE
    lines = []
    lines.append(
        f"[ -e {sv} ] || {{ grep -E '^ *(max_log_file|num_logs|max_log_file_action) *=' "
        f"/etc/audit/auditd.conf > {sv}.new || true; mv {sv}.new {sv}; }}"
    )
    lines.append(
        "sed -i -E -e 's/^ *max_log_file *=.*/max_log_file = 200/' "
        "-e 's/^ *num_logs *=.*/num_logs = 10/' "
        "-e 's/^ *max_log_file_action *=.*/max_log_file_action = ROTATE/' /etc/audit/auditd.conf"
    )
    lines.append("augenrules --load >/dev/null")
    lines.append("systemctl restart auditd")
    return lines


def _revert_sshd_lines(s, user):
    lines = []
    lines.append("systemctl stop server-tools-log-revert.timer 2>/dev/null || true")
    lines.append(
        "systemctl reset-failed server-tools-log-revert.service server-tools-log-revert.timer "
        "2>/dev/null || true"
    )
    lines.append(
        f"systemd-run --quiet --unit server-tools-log-revert --on-active=120 "
        f"--timer-property=AccuracySec=1s sh -c 'rm -f {s}; systemctl reload ssh'"
    )
    lines += _write_lines(s, serverlog.sshd_text(user), "644")
    lines.append(
        f"if ! sshd -t; then rm -f {s}; systemctl stop server-tools-log-revert.timer; "
        "echo 'sshd -t refused our ssh setting: it was taken out again, and nothing was reloaded' >&2; exit 3; fi"
    )
    lines.append("systemctl reload ssh")
    return lines


def on_script(facts, user, from_folder=False):
    """The change. With from_folder, its first argument is a folder of packages on the server, and tlog and auditd come from it alone."""
    missing = [p for p in ("tlog", "auditd") if facts["packages"].get(p) != "ii"]
    lines = ["set -e", "export DEBIAN_FRONTEND=noninteractive"]
    if missing and from_folder:
        lines += serverfromfolder.source_lines()
        lines.append(f"apt-get $from install -y -q {' '.join(missing)} >/dev/null")
    elif missing:
        lines.append(f"apt-get install -y -q {' '.join(missing)} >/dev/null")

    w = serverlog.WRAPPER
    s = serverlog.SSHD_FILE
    t = serverlog.TMPFILES_FILE
    r = serverlog.RULES_FILE

    lines += _write_lines(w, serverlog.WRAPPER_TEXT, "755")
    lines += _write_lines(t, serverlog.TMPFILES_TEXT, "644")
    lines += _write_lines(r, serverlog.RULES_TEXT, "640")

    lines.append(f"systemd-tmpfiles --create {t}")
    lines.append(
        "dpkg-statoverride --list /usr/bin/tlog-rec-session >/dev/null || "
        "dpkg-statoverride --update --add _tlog _tlog 6755 /usr/bin/tlog-rec-session"
    )
    lines += _audit_lines()
    lines.append(
        "sed -i -E 's/^(session[[:space:]]+optional[[:space:]]+pam_motd\\.so.*)$"
        "/#server-tools-log# \\1/' /etc/pam.d/sshd"
    )
    lines += _revert_sshd_lines(s, user)

    return "\n".join(lines) + "\n"

def off_script(facts):
    saved = saved_values(facts["files"][serverlog.SAVED_FILE])
    w = serverlog.WRAPPER
    s = serverlog.SSHD_FILE
    t = serverlog.TMPFILES_FILE
    r = serverlog.RULES_FILE
    sv = serverlog.SAVED_FILE

    lines = ["set -e", f"rm -f -- {s}", "sshd -t", "systemctl reload ssh",
             "systemctl stop server-tools-log-revert.timer 2>/dev/null || true",
             f"rm -f -- {w} {t} {r}"]
    if saved:
        sed_parts = []
        for k, v in saved:
            sed_parts.append(f"-e 's/^ *{k} *=.*/{k} = {v}/'")
        lines.append("sed -i -E " + " ".join(sed_parts) + " /etc/audit/auditd.conf")
    lines.append(f"rm -f -- {sv}")
    lines.append("dpkg-statoverride --remove /usr/bin/tlog-rec-session >/dev/null 2>&1 || true")
    lines.append("sed -i -E 's/^#server-tools-log# //' /etc/pam.d/sshd")
    lines.append("augenrules --load >/dev/null")
    lines.append("systemctl restart auditd")
    return "\n".join(lines) + "\n"

def _print_out(name, msg):
    print(f"server-setup: {name}: {msg}")

def _print_err(name, msg):
    print(f"server-setup: {name}: {msg}", file=sys.stderr)

def _last_line(text):
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip()
    return "it said nothing"

def _ask_ok(name, words):
    argv = ["osascript"]
    for line in serverdriver.DIALOG:
        argv.extend(["-e", line])
    argv.extend(["--", words, "Turn on"])
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    except OSError as e:
        return False, f"the dialog could not be shown ({e})"

    out = done.stdout.strip()
    err = done.stderr.strip()

    if done.returncode == 0:
        if out == "button returned:Turn on, gave up:false":
            return True, ""
        if "gave up:true" in out:
            return False, "nobody answered the dialog in 5 minutes"
        return False, "the dialog's answer was not Turn on"

    if "(-128)" in err:
        return False, "the dialog was cancelled"
    return False, f"the dialog could not be shown ({err})"

def _say_would_on(name, facts, found, folder=None, looked=None):
    missing = [p for p in ("tlog", "auditd") if facts["packages"].get(p) != "ii"]
    for i, (ok, _) in enumerate(found):
        if ok:
            continue
        if i == 0 and folder:
            would = looked["would"]
            need = "it needs" if would == 1 else "they need"
            _print_out(name, f"log on: would install: {', '.join(missing)}, from {folder} on the server alone "
                             f"({serverfromfolder.counted(would, 'package')} with what {need})")
        elif i == 0:
            _print_out(name, f"log on: would install: {', '.join(missing)}")
        elif 1 <= i <= 4:
            paths = [serverlog.WRAPPER, serverlog.SSHD_FILE, serverlog.TMPFILES_FILE, serverlog.RULES_FILE]
            _print_out(name, f"log on: would write {paths[i-1]}")
        elif i == 5:
            _print_out(name, "log on: would let tlog record (/run/utmp at every boot; tlog-rec-session setuid _tlog)")
        elif i == 6:
            _print_out(name, "log on: would load our audit rule and restart auditd")
        elif i == 7:
            _print_out(name, "log on: would set the audit log's ceiling: 10 files of 200 MB, rotated "
                             "(auditd.conf's values kept for log off)")
        elif i == 8:
            _print_out(name, "log on: would turn Ubuntu's message of the day off for ssh sessions")


def _change(settings, server, name, action, script, words=()):
    cmd = servers.remote(["sh", "-s", "--", *words]) if words else "sh -s"
    if server["user"] != "root":
        cmd = f"sudo -n {cmd}"
    argv = servers.ssh_argv(settings, server, cmd)
    try:
        done = servers.run_ssh(argv, INSTALL_TIME_LIMIT, input=script)
    except servers.SshNotStarted as failed:
        _print_err(name, f"log {action}: {failed}: nothing was changed")
        return 203

    if done is None or done.returncode == 255:
        if action == "on":
            msg = ("log on: the server stopped answering during the change: it may or may not have been made, "
                   "and our ssh setting is taken out again by itself within two minutes; see server-setup log status")
        else:
            msg = ("log off: the server stopped answering during the change: it may or may not have been made; "
                   "see server-setup log status")
        _print_err(name, msg)
        return 203

    if done.returncode != 0:
        last = _last_line(done.stderr)
        _print_err(name, f"log {action}: the change failed on the server (exit {done.returncode}): {last}; "
                         "see server-setup log status")
        return 221

    return 0


def _prove(settings, server, name):
    user = server["user"]
    prove_cmd = PROVE if user == "root" else f"sudo -n {PROVE}"
    argv = servers.ssh_argv(settings, server, prove_cmd)
    done, why = None, "it did not answer"
    try:
        done = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted as failed:
        why = str(failed)

    if done is not None and done.returncode == 0 and "@@kept@@" in done.stdout.splitlines():
        _print_out(name, "log on: a new ssh call came through our wrapper: our ssh setting is kept")
        return 0

    if done is not None and done.returncode != 255:
        why = f"exit {done.returncode}: {_last_line(done.stderr)}"
    _print_err(name, f"log on: a new ssh call did not come through our wrapper ({why}): our ssh setting is taken "
                     "out again by itself within two minutes")
    return 222


def _ask_on(name, user):
    words = (f"Turn the command log on for {name}? Every ssh session of {user} then goes through our wrapper, "
             "tlog records people at a terminal, auditd records every program, and Ubuntu's message of the day "
             "is turned off.")
    approved, why = _ask_ok(name, words)
    if not approved:
        _print_err(name, f"not approved: {why}; nothing was changed")
        return 223
    return 0


def log_on(settings, server, name, dry_run=False, packages=None):
    """Turn the log on. With packages (a folder of packages on the server), what is not installed comes from that folder alone, once a look at
    it has found it as listed and holding what is wanted."""
    facts, code = serverlog.read_facts(settings, server, name)
    if code != 0:
        return code
    ps = serverlog.pieces(facts, server["user"])
    if all(ok for ok, _ in ps):
        _print_out(name, "log on: already complete (9 of 9): nothing changed")
        return 0
    if facts.get("layered"):
        _print_err(name, LAYERED_MSG)
        return 244
    missing = [p for p in ("tlog", "auditd") if facts["packages"].get(p) != "ii"]
    folder, looked = (packages if missing else None), None
    if packages and not missing:
        _print_out(name, f"log on: tlog and auditd are installed: nothing is taken from {packages}")
    if folder:
        code, looked = serverfromfolder.look(serverplace.Place(name, settings, server), "log on", folder, missing, 220)
        if code != 0:
            return code
    if dry_run:
        _say_would_on(name, facts, ps, folder, looked)
        _print_out(name, "--dry-run: nothing was changed")
        return 0
    code = _ask_on(name, server["user"])
    if code != 0:
        return code
    code = _change(settings, server, name, "on", on_script(facts, server["user"], bool(folder)), (folder,) if folder else ())
    if code != 0:
        return code
    _print_out(name, "log on: the change was made; our ssh setting is taken out again by itself in two minutes "
                     "unless a new ssh call proves it")
    code = _prove(settings, server, name)
    if code != 0:
        return code
    code = serverlog.status(settings, server, name)
    if code == 219:
        return 221
    return code

def _ours(facts):
    paths = [serverlog.WRAPPER, serverlog.SSHD_FILE, serverlog.TMPFILES_FILE, serverlog.RULES_FILE,
             serverlog.SAVED_FILE]
    return [p for p in paths if facts["files"][p] is not None]


def _say_would_off(name, ours, marked):
    for p in ours:
        if p != serverlog.SAVED_FILE:
            _print_out(name, f"log off: would remove {p}")
    if serverlog.SAVED_FILE in ours:
        _print_out(name, "log off: would put back auditd.conf's values as log on found them")
    if marked:
        _print_out(name, "log off: would turn Ubuntu's message of the day back on for ssh sessions")
    _print_out(name, "log off: tlog and auditd stay installed")
    _print_out(name, "--dry-run: nothing was changed")


def _report_off(name, facts):
    ours = _ours(facts)
    marked = facts["pam"]["off"] > 0

    if not ours and not marked:
        _print_out(name, "log off: done: none of our files, Ubuntu's message of the day on again; tlog and auditd "
                         "stay installed")
        return 0

    for p in ours:
        _print_out(name, f"log off: still there: {p}")
    if marked:
        _print_out(name, "log off: Ubuntu's message of the day is still off for ssh sessions")
    _print_out(name, "log off: not complete")
    return 221


def log_off(settings, server, name, dry_run=False):
    facts, code = serverlog.read_facts(settings, server, name)
    if code != 0:
        return code

    ours = _ours(facts)
    marked = facts["pam"]["off"] > 0

    if not ours and not marked:
        _print_out(name, "log off: already off (none of our files; Ubuntu's message of the day not marked): "
                         "nothing changed")
        return 0

    if facts.get("layered"):
        _print_err(name, LAYERED_OFF)
        return 244

    if dry_run:
        _say_would_off(name, ours, marked)
        return 0

    script = off_script(facts)
    code = _change(settings, server, name, "off", script)
    if code != 0:
        return code

    _print_out(name, "log off: the change was made")

    facts, code = serverlog.read_facts(settings, server, name)
    if code != 0:
        return code

    return _report_off(name, facts)
