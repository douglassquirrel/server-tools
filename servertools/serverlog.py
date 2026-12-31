"""server-setup log: the command log kept on a server itself (tlog for people at a terminal, auditd for every program
started), read and judged. `log status` reads only. PLAN.md, "server-setup log (planned)", "How it is built", 67a,
says what it does; `log on` and `log off` are serverlogchange's.
"""
import re
import subprocess
import sys

from servertools import serverplace, servers

TIME_LIMIT = 120
AUDITCTL_WITHIN = 30          # seconds; it asks the kernel alone
WRAPPER = "/usr/local/sbin/server-tools-session"
SSHD_FILE = "/etc/ssh/sshd_config.d/60-server-tools-log.conf"
TMPFILES_FILE = "/etc/tmpfiles.d/server-tools-utmp.conf"
RULES_FILE = "/etc/audit/rules.d/60-server-tools.rules"
SAVED_FILE = "/etc/audit/server-tools-auditd-before.conf"
PATHS = (WRAPPER, SSHD_FILE, TMPFILES_FILE, RULES_FILE, SAVED_FILE)
CEILING = {"max_log_file": "200", "num_logs": "10", "max_log_file_action": "ROTATE"}
MOTD_MARK = "#server-tools-log# "

WRAPPER_TEXT = (
    "#!/bin/sh\n"
    "# server-tools' command log (server-setup log on): a session that asks for a command runs it as sshd would; one"
    " that\n"
    "# asks for none (a person at a terminal) is recorded by tlog, or, when tlog cannot record, given a shell"
    " unrecorded.\n"
    'if [ -n "$SSH_ORIGINAL_COMMAND" ]; then\n'
    '  exec "$SHELL" -c "$SSH_ORIGINAL_COMMAND"\n'
    "fi\n"
    "if [ -e /run/utmp ] && [ -u /usr/bin/tlog-rec-session ]; then\n"
    "  exec /usr/bin/tlog-rec-session\n"
    "fi\n"
    'echo "server-tools: this session is not recorded: tlog cannot record now" >&2\n'
    'logger -t server-tools-session "a terminal session of $(id -un) is not recorded: tlog cannot record now"\n'
    'exec "$SHELL" -l\n')

SSHD_ROOT = ("# server-tools' command log (server-setup log on): every ssh session of this user goes through our"
             " wrapper.\n"
             "Match User root\n"
             "    ForceCommand /usr/local/sbin/server-tools-session\n")

TMPFILES_TEXT = ("# server-tools' command log (server-setup log on): tlog needs /run/utmp, which Ubuntu 26.04 does not"
                 " make.\n"
                 "f /run/utmp 0664 root utmp -\n")

RULE_KEY = "server-tools-exec"
NEVER_SET_UP = "where it was never set up, that is done from the Mac before the network is closed, by server-setup's log on"
RULES_TEXT = ("## server-tools' command log (server-setup log on): every program started by a logged-in user.\n"
              "-a always,exit -F arch=b64 -S execve,execveat -F auid>=0 -F auid!=unset -k server-tools-exec\n")

READ = (
    "echo @@packages@@\n"
    "dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' tlog auditd 2>/dev/null\n"
    f"for f in {WRAPPER} {SSHD_FILE} {TMPFILES_FILE} {RULES_FILE} {SAVED_FILE}; do\n"
    '  if [ -f "$f" ]; then echo "@@file@@ $f"; awk 1 "$f"; else echo "@@nofile@@ $f"; fi\n'
    "done\n"
    "if [ -e /run/utmp ]; then echo '@@utmp@@ yes'; else echo '@@utmp@@ no'; fi\n"
    "if [ -u /usr/bin/tlog-rec-session ]; then echo '@@setuid@@ yes'; else echo '@@setuid@@ no'; fi\n"
    "if auditctl -l 2>/dev/null | grep -q 'key=server-tools-exec'; then echo '@@loaded@@ yes'; "
    "else echo '@@loaded@@ no'; fi\n"
    'echo "@@auditd@@ $(systemctl is-active auditd 2>/dev/null)"\n'
    "echo @@auditconf@@\n"
    "grep -E '^ *(max_log_file|num_logs|max_log_file_action) *=' /etc/audit/auditd.conf 2>/dev/null\n"
    "echo @@pam@@\n"
    "grep pam_motd /etc/pam.d/sshd 2>/dev/null\n"
    + serverplace.LAYER_READ + "\ntrue\n")


class _CannotTell(Exception):
    """auditctl gave no answer: why, in words."""


def _auditctl(option):
    """What auditctl says with this option."""
    try:
        done = subprocess.run(["auditctl", option], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=AUDITCTL_WITHIN)
    except OSError as error:
        raise _CannotTell(f"auditctl: {error.strerror}") from None
    except subprocess.TimeoutExpired:
        raise _CannotTell(f"auditctl {option} did not answer within {AUDITCTL_WITHIN:g} seconds") from None
    if done.returncode != 0:
        raise _CannotTell(f"auditctl {option} ended with exit {done.returncode}: {serverplace.last_line(done.stderr)}")
    return done.stdout


def why_no_rule():
    """Why programs are not written down at this machine though auditd runs: the kernel does not hold our rule, or holds it and is switched off, or that cannot be told; "" where they are. On Ubuntu 26.04 the rules are loaded by a unit of their own, which may fail while auditd runs."""
    asked = "our rule is loaded"
    try:
        if f"key={RULE_KEY}" not in _auditctl("-l"):
            return f"our rule (key {RULE_KEY}) is not loaded, so no program is written down: sudo augenrules --load loads it, and systemctl status audit-rules says why it was not; {NEVER_SET_UP}"
        asked = "the kernel's audit is switched on"
        enabled = re.search(r"^enabled (\d+)$", _auditctl("-s"), re.MULTILINE)
        if not enabled:
            raise _CannotTell("auditctl -s does not say")
    except _CannotTell as why:
        return f"whether {asked} cannot be told ({why})"
    return "" if enabled[1] != "0" else "the kernel's audit is switched off, so no program is written down, though our rule is loaded: sudo auditctl -e 1 switches it on"


def lines_lost():
    """How many lines of audit's the kernel has dropped since the machine was started, as its queue was full or nobody took them; None where that cannot be told."""
    try:
        found = re.search(r"^lost (\d+)$", _auditctl("-s"), re.MULTILINE)
    except _CannotTell:
        return None
    return int(found[1]) if found else None


def sshd_text(user):
    """The text of the ssh setting file for user."""
    return SSHD_ROOT.replace("Match User root", f"Match User {user}")


def _parse_packages(facts, line):
    words = line.split()
    if len(words) == 2 and words[0] in ("tlog", "auditd"):
        facts["packages"][words[0]] = words[1]


def _parse_auditconf(facts, line):
    if "=" not in line:
        return
    key, _, value = line.partition("=")
    key = key.strip()
    value = value.strip()
    if key in CEILING:
        facts["auditconf"][key] = value


def _parse_pam(facts, line):
    s = line.strip()
    if s.startswith(MOTD_MARK.rstrip()) and "pam_motd.so" in s:
        facts["pam"]["off"] += 1
    elif re.match(r"session\s+optional\s+pam_motd\.so", s):
        facts["pam"]["on"] += 1


def _read_file_marker(facts, s):
    """Handle @@file@@ and @@nofile@@ markers; return (part, path)."""
    if s.startswith("@@file@@ "):
        path = s[len("@@file@@ "):].strip()
        if path in facts["files"]:
            facts["files"][path] = ""
        return ("file", path)
    if s.startswith("@@nofile@@ "):
        path = s[len("@@nofile@@ "):].strip()
        if path in facts["files"]:
            facts["files"][path] = None
        return (None, None)
    return (None, None)


def _read_marker(facts, line):
    """Handle a marker line; return (part, path)."""
    s = line.strip()
    part, path = _read_file_marker(facts, s)
    if part is not None or s.startswith("@@nofile@@"):
        return (part, path)
    for key in ("utmp", "setuid", "loaded"):
        marker = f"@@{key}@@ "
        if s.startswith(marker):
            facts[key] = s[len(marker):].strip() == "yes"
            return (None, None)
    if s.startswith("@@auditd@@ "):
        facts["auditd"] = s[len("@@auditd@@ "):].strip()
        return (None, None)
    if s.startswith("@@packages@@"):
        return ("packages", None)
    if s.startswith("@@auditconf@@"):
        return ("auditconf", None)
    if s.startswith("@@pam@@"):
        return ("pam", None)
    if s.startswith("@@layer@@ "):
        if s[len("@@layer@@ "):].strip() == "overlay":
            facts["layered"] = True
        return (None, None)
    return (None, None)


def _read_body(facts, part, path, line):
    """Handle a body line."""
    if part == "file" and path in facts["files"]:
        facts["files"][path] += line
    elif part == "packages":
        _parse_packages(facts, line)
    elif part == "auditconf":
        _parse_auditconf(facts, line)
    elif part == "pam":
        _parse_pam(facts, line)


def read_log(text):
    """Read the server's answer into facts."""
    facts = {"packages": {}, "files": {path: None for path in PATHS}, "utmp": False, "setuid": False,
             "loaded": False, "auditd": "", "auditconf": {}, "pam": {"on": 0, "off": 0}}
    part = None
    path = None
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\n")
        if stripped.startswith("@@"):
            part, path = _read_marker(facts, stripped)
        elif part is not None:
            _read_body(facts, part, path, line)
    return facts


def read_facts(settings, server, name):
    """Make the one ssh call; returns (facts, code)."""
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    try:
        done = servers.run_ssh(argv, TIME_LIMIT, input=READ)
    except servers.SshNotStarted as failed:
        print(f"server-setup: {name}: log: {failed}: nothing was read", file=sys.stderr)
        return None, 203
    if done is None:
        print(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.", file=sys.stderr)
        return None, 203

    if done.returncode == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable from "
               "here; nothing was read.")
        print(msg, file=sys.stderr)
        return None, 203
        
    if done.returncode != 0:
        last_line = ""
        for l in done.stderr.splitlines():
            if l.strip():
                last_line = l.strip()
        if not last_line:
            last_line = "it said nothing"
        print(f"server-setup: {name}: log: the read failed on the server (exit {done.returncode}): {last_line}",
              file=sys.stderr)
        return None, 220
        
    return read_log(done.stdout), 0


def _piece_packages(facts):
    missing = []
    for pkg in ("tlog", "auditd"):
        if facts["packages"].get(pkg) != "ii":
            missing.append(pkg)
    if not missing:
        return (True, "tlog and auditd are installed")
    return (False, "not installed: " + ", ".join(missing))


def _piece_files(facts, user):
    pieces = []
    labels = [
        ("our session wrapper", WRAPPER, WRAPPER_TEXT),
        ("our ssh setting", SSHD_FILE, sshd_text(user)),
        ("our utmp line", TMPFILES_FILE, TMPFILES_TEXT),
        ("our audit rule", RULES_FILE, RULES_TEXT)
    ]
    for label, path, wanted in labels:
        content = facts["files"][path]
        if content is None:
            pieces.append((False, f"{label} {path} is not there"))
        elif content == wanted:
            pieces.append((True, f"{label} {path} is there, as log on writes it"))
        else:
            pieces.append((False, f"{label} {path} is there, but not as log on would write it"))
    return pieces


def _piece_record(facts):
    if facts["utmp"] and facts["setuid"]:
        return (True, "tlog can record: /run/utmp is there and tlog-rec-session is setuid")
    reasons = []
    if not facts["utmp"]:
        reasons.append("/run/utmp is not there")
    if not facts["setuid"]:
        reasons.append("tlog-rec-session is not setuid")
    return (False, "tlog cannot record: " + "; ".join(reasons))


def _piece_auditd(facts):
    if facts["auditd"] == "active" and facts["loaded"]:
        return (True, "auditd is running with our rule (key server-tools-exec)")
    reasons = []
    if facts["auditd"] != "active":
        word = facts["auditd"] if facts["auditd"] else "nothing"
        reasons.append(f"not running (systemctl says {word})")
    if not facts["loaded"]:
        reasons.append("our rule is not loaded")
    return (False, "auditd: " + "; ".join(reasons))


def _piece_ceiling(facts):
    ok = True
    values = []
    for key in ("max_log_file", "num_logs", "max_log_file_action"):
        val = facts["auditconf"].get(key)
        if val is None:
            ok = False
            values.append("none")
        elif val != CEILING[key]:
            ok = False
            values.append(val)
        else:
            values.append(val)
            
    if ok:
        return (True, "the audit log's ceiling is ours: 10 files of 200 MB, rotated")
    msg = f"the audit log's ceiling is not ours: max_log_file {values[0]}, num_logs {values[1]}, max_log_file_action {values[2]}"
    return (False, msg)


def _piece_pam(facts):
    on = facts["pam"]["on"]
    off = facts["pam"]["off"]
    if on > 0:
        return (False, f"Ubuntu's message of the day is on for ssh sessions ({on} pam_motd lines not marked)")
    if off > 0:
        return (True, f"Ubuntu's message of the day is off for ssh sessions ({off} pam_motd lines marked)")
    return (True, "Ubuntu's message of the day is off for ssh sessions (no pam_motd line in /etc/pam.d/sshd)")


def pieces(facts, user):
    """Return list of nine (ok, text) tuples."""
    res = [_piece_packages(facts)]
    res.extend(_piece_files(facts, user))
    res.append(_piece_record(facts))
    res.append(_piece_auditd(facts))
    res.append(_piece_ceiling(facts))
    res.append(_piece_pam(facts))
    return res


def status(settings, server, name):
    """Run status on the server; returns exit code."""
    facts, code = read_facts(settings, server, name)
    if code != 0:
        return code
    
    ps = pieces(facts, server["user"])
    ok_count = 0
    for ok, text in ps:
        print(f"server-setup: {name}: log: {text}")
        if ok:
            ok_count += 1
            
    total = len(ps)
    if ok_count == total:
        print(f"server-setup: {name}: log complete ({total} of {total})")
        return 0
    else:
        print(f"server-setup: {name}: log not complete ({ok_count} of {total})")
        return 219
