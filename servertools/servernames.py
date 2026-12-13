"""server-setup names: a watch of every name a server looks up through systemd-resolved, for offline tests: start,
stop and report. PLAN.md, "server-setup: the offline kit", says what it does.
"""
import os
import re
import subprocess
import sys

from servertools import servers

TIME_LIMIT = 120
MINUTES = 90

START = """\
set -eu
minutes=$1
if systemctl is-active --quiet server-tools-names; then echo @@already@@; exit 0; fi
systemctl reset-failed server-tools-names.service 2>/dev/null || true
echo 'date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-names.ended' > /run/server-tools-names-ended.sh
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-names.since
rm -f /run/server-tools-names.ended
systemd-run --quiet --unit server-tools-names --property=RuntimeMaxSec="${minutes}m" --property=ExecStopPost="/bin/sh /run/server-tools-names-ended.sh" sh -c 'exec stdbuf -oL resolvectl monitor > /run/server-tools-names.txt 2>&1'
echo @@started@@
"""

STOP = """\
set -eu
if systemctl is-active --quiet server-tools-names; then systemctl stop server-tools-names; echo @@stopped@@; else echo @@not-running@@; fi
"""

READ = """\
echo "@@running@@ $(systemctl is-active server-tools-names 2>/dev/null)"
echo "@@since@@ $(cat /run/server-tools-names.since 2>/dev/null)"
echo "@@ended@@ $(cat /run/server-tools-names.ended 2>/dev/null)"
echo "@@watch@@"
cat /run/server-tools-names.txt 2>/dev/null
echo "@@end@@"
"""


def _ssh(settings, server, command, script):
    if server["user"] != "root":
        command = "sudo -n " + command
    argv = servers.ssh_argv(settings, server, command)
    try:
        proc = subprocess.run(argv, input=script, capture_output=True, text=True, timeout=TIME_LIMIT,
                              check=False)
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return None, "", ""


def _fail_change(name, verb, code, stderr):
    last = ""
    for line in reversed(stderr.splitlines()):
        if line.strip():
            last = line.strip()
            break
    if not last:
        last = "it said nothing"
    msg = f"names {verb}: the change failed on the server (exit {code}): {last}; see server-setup names report"
    print(f"server-setup: {name}: {msg}", file=sys.stderr)
    return 228


def _handle_change_response(name, verb, rc, out, err, marker_yes, marker_no, success_msg, no_change_msg):
    if rc is None or rc == 255:
        msg = f"names {verb}: the server did not answer: see server-setup names report"
        print(f"server-setup: {name}: {msg}", file=sys.stderr)
        return 203
    if rc != 0:
        return _fail_change(name, verb, rc, err)
    if marker_yes in out:
        print(f"server-setup: {name}: {success_msg}")
        return 0
    if marker_no in out:
        print(f"server-setup: {name}: {no_change_msg}")
        return 0
    return _fail_change(name, verb, rc, err)


def names_start(settings, server, name, minutes=MINUTES):
    cmd = f"sh -s {minutes}"
    rc, out, err = _ssh(settings, server, cmd, START)
    verb = "start"
    success = (f"names start: watching every name looked up through systemd-resolved on {name}, "
               f"for {minutes} minutes; then it stops by itself (names stop to stop it, names report to see them)")
    no_change = "names start: already watching: nothing changed"
    return _handle_change_response(name, verb, rc, out, err, "@@started@@", "@@already@@", success, no_change)


def names_stop(settings, server, name):
    cmd = "sh -s"
    rc, out, err = _ssh(settings, server, cmd, STOP)
    verb = "stop"
    success = "names stop: stopped (names report to see what was looked up)"
    no_change = "names stop: the watch was not running: nothing changed"
    return _handle_change_response(name, verb, rc, out, err, "@@stopped@@", "@@not-running@@", success, no_change)


def read_watch(text):
    facts = {"running": False, "since": "", "ended": "", "asked": []}
    pattern = re.compile(r"^→ Q: (\S+) IN (\S+)")
    for line in text.splitlines():
        if line.startswith("@@running@@"):
            parts = line.split(None, 1)
            if len(parts) > 1:
                state = parts[1].strip()
                facts["running"] = (state == "active")
        elif line.startswith("@@since@@"):
            parts = line.split(None, 1)
            if len(parts) > 1:
                facts["since"] = parts[1].strip()
        elif line.startswith("@@ended@@"):
            parts = line.split(None, 1)
            if len(parts) > 1:
                facts["ended"] = parts[1].strip()
        else:
            m = pattern.match(line)
            if m:
                facts["asked"].append((m.group(1), m.group(2)))
    return facts


def summary(facts):
    since = facts["since"]
    ended = facts["ended"]
    if ended:
        head = f"since {since}, until {ended}"
    else:
        head = f"since {since}, still watching"

    asked = facts["asked"]
    if not asked:
        return [f"names report: {head}: no name was looked up"]

    counts = {}
    order = []
    for item in asked:
        if item not in counts:
            counts[item] = 0
            order.append(item)
        counts[item] += 1
    n_lookups = len(asked)
    k_names = len({n for n, t in asked})
    l_word = "lookup" if n_lookups == 1 else "lookups"
    n_word = "name" if k_names == 1 else "names"
    lines = [f"names report: {head}: {n_lookups} {l_word} of {k_names} {n_word}"]
    sorted_items = sorted(order, key=lambda x: (-counts[x], order.index(x)))
    for item in sorted_items:
        name, type_ = item
        lines.append(f"names report: {counts[item]:4d}  {name} {type_}")
    return lines


def _read_watch_state(settings, server, name):
    cmd = "sh -s"
    rc, stdout, stderr = _ssh(settings, server, cmd, READ)

    if rc is None:
        msg = f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read."
        print(msg, file=sys.stderr)
        return None, 203
    if rc == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, "
               f"or unreachable from here; nothing was read.")
        print(msg, file=sys.stderr)
        return None, 203
    if rc != 0:
        last = ""
        for line in reversed(stderr.splitlines()):
            if line.strip():
                last = line.strip()
                break
        if not last:
            last = "it said nothing"
        msg = f"names report: the read failed on the server (exit {rc}): {last}"
        print(f"server-setup: {name}: {msg}", file=sys.stderr)
        return None, 228

    return read_watch(stdout), 0


def _write_report(lines, out_dir, since):
    os.makedirs(out_dir, exist_ok=True)
    since_clean = since.replace(":", "")
    base_name = f"names-report-{since_clean}.txt"
    path = os.path.join(out_dir, base_name)
    counter = 2
    while os.path.exists(path):
        base_name = f"names-report-{since_clean}-{counter}.txt"
        path = os.path.join(out_dir, base_name)
        counter += 1

    with open(path, "w", encoding="utf-8") as f:
        f.writelines(line + "\n" for line in lines)
    return path


def names_report(settings, server, name, out=None):
    if out is not None and os.path.exists(out) and not os.path.isdir(out):
        print(f"server-setup: {name}: names report: {out} is not a folder", file=sys.stderr)
        return 2

    facts, code = _read_watch_state(settings, server, name)
    if code != 0:
        return code

    if not facts["since"]:
        print(f"server-setup: {name}: names report: no watch has run since the server last started: nothing to report")
        return 0

    lines = summary(facts)
    for line in lines:
        print(f"server-setup: {name}: {line}")

    if out is not None:
        path = _write_report(lines, out, facts["since"])
        print(f"server-setup: {name}: names report: written to {path}")

    return 0
