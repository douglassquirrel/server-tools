"""server-setup block report: what the outgoing block stopped on a server, and the program behind each attempt.
PLAN.md, "server-setup: the offline kit", says what it does.
"""

import os
import re
import sys

from servertools import serverkernellog, servers

TIME_LIMIT = 120
FAILED = 225          # what was asked for could not be done, or not be looked at

REPORT = """\
s=$(cat /run/server-tools-block.since 2>/dev/null)
e=$(cat /run/server-tools-block.ended 2>/dev/null)
echo "@@since@@ $s"
echo "@@ended@@ $e"
[ -n "$s" ] || exit 0
echo "@@kernel@@"
if """ + serverkernellog.READABLE + """ && said=$(journalctl -k --since "$s" ${e:+--until "$e"} --no-pager -o cat); then printf '%s\\n' "$said" | grep 'SERVER-TOOLS-BLOCKED '; else echo @@unread@@; fi
echo "@@audit@@"
if [ -n "$e" ]; then
  said=$(ausearch --input-logs -k server-tools-connect -i --start "$(date -d "$s" +%x)" "$(date -d "$s" +%T)" --end "$(date -d "$e" +%x)" "$(date -d "$e" +%T)" 2>&1); code=$?
else
  said=$(ausearch --input-logs -k server-tools-connect -i --start "$(date -d "$s" +%x)" "$(date -d "$s" +%T)" 2>&1); code=$?
fi
if [ -n "$e" ]; then rules=$(cat /run/server-tools-block.rules 2>/dev/null || echo 2); else rules=$(auditctl -l 2>/dev/null | grep -c key=server-tools-connect); fi
if [ "$(systemctl is-active auditd 2>/dev/null)" != active ]; then echo "@@notseen@@ auditd does not run"
elif auditctl -s 2>/dev/null | grep -q '^enabled 0'; then echo "@@notseen@@ the kernel's audit is switched off"
elif [ "$rules" -lt 2 ]; then echo "@@notseen@@ $rules of its 2 audit rules is loaded"
elif [ "$code" -ne 0 ] && ! printf '%s\\n' "$said" | grep -qx '<no matches>'; then echo "@@notseen@@ ausearch: $(printf '%s\\n' "$said" | tail -n 1)"
fi
printf '%s\\n' "$said" | grep -E '^type=(SYSCALL|SOCKADDR) '
echo "@@users@@"
getent passwd | cut -d: -f1,3
echo "@@end@@"
"""


def read_report(text):
    """The machine's answer as facts. not_seen: why nobody saw which program connected, in words; "" where auditd did."""
    facts = {"since": "", "ended": "", "blocked": [], "connects": [], "users": {}, "unread": False, "not_seen": ""}
    part = ""
    sockaddrs = {}
    for line in text.splitlines():
        if line == serverkernellog.MARK:
            facts["unread"] = True
        elif line.startswith("@@since@@"):
            facts["since"] = line[len("@@since@@"):].strip()
        elif line.startswith("@@ended@@"):
            facts["ended"] = line[len("@@ended@@"):].strip()
        elif line == "@@kernel@@":
            part = "kernel"
        elif line == "@@audit@@":
            part = "audit"
        elif line.startswith("@@notseen@@"):
            facts["not_seen"] = line[len("@@notseen@@"):].strip()
        elif line == "@@users@@":
            part = "users"
        elif line == "@@end@@":
            part = ""
        else:
            _parse_line(line, part, facts, sockaddrs)
    return facts


def _parse_line(line, part, facts, sockaddrs):
    if part == "kernel":
        _parse_kernel(line, facts)
    elif part == "audit":
        _parse_audit(line, facts, sockaddrs)
    elif part == "users":
        _parse_user(line, facts)


def _parse_kernel(line, facts):
    if "SERVER-TOOLS-BLOCKED" not in line:
        return
    words = line.split()
    dst = None
    proto = None
    dport = ""
    uid = ""
    for w in words:
        if w.startswith("DST="):
            dst = w[4:]
        elif w.startswith("PROTO="):
            proto = w[6:].lower()
        elif w.startswith("DPT="):
            dport = w[4:]
        elif w.startswith("UID="):
            uid = w[4:]
    if dst is not None and proto is not None:
        facts["blocked"].append((dst, dport, proto, uid))


def _parse_audit(line, facts, sockaddrs):
    serial_match = re.search(r'msg=audit\([^)]*:(\d+)\)', line)
    if not serial_match:
        return
    serial = serial_match.group(1)
    if line.startswith("type=SOCKADDR "):
        fam_match = re.search(r'saddr_fam=(inet|inet6)\s+laddr=(\S+)\s+lport=(\d+)', line)
        if fam_match:
            addr = fam_match.group(2)
            port = fam_match.group(3)
            sockaddrs[serial] = (addr, port)
    elif line.startswith("type=SYSCALL ") and " syscall=connect " in line:
        exe_match = re.search(r'exe=(\S+)', line)
        if exe_match and serial in sockaddrs:
            addr, port = sockaddrs[serial]
            exe = exe_match.group(1)
            facts["connects"].append((addr, port, exe))


def _parse_user(line, facts):
    if ":" in line:
        name, uid = line.rsplit(":", 1)
        facts["users"][uid] = name


def _summary_head(head, blocked):
    if not blocked:
        return [f"block report: {head}: nothing was blocked"]
    n_packets = len(blocked)
    place_counts = {}
    order = []
    for b in blocked:
        if b not in place_counts:
            place_counts[b] = 0
            order.append(b)
        place_counts[b] += 1
    k_places = len(place_counts)
    p_str = "packet" if n_packets == 1 else "packets"
    pl_str = "place" if k_places == 1 else "places"
    return [f"block report: {head}: {n_packets} {p_str} blocked, to {k_places} {pl_str}"], \
           sorted(order, key=lambda x: (-place_counts[x], order.index(x))), place_counts


def _summary_place_line(count, place, users, connect_map, not_seen):
    dst, port, proto, uid = place
    where = f"{dst} port {port} ({proto})" if port else f"{dst} ({proto})"
    if uid == "":
        who = "an unknown user"
    elif uid in users:
        who = users[uid]
    else:
        who = f"user {uid}"
    exes = connect_map.get((dst, port), [])
    if exes:
        prog_str = ", ".join(exes)
        return f"block report: {count:3d}  {where}, from {who}: {prog_str}"
    return f"block report: {count:3d}  {where}, from {who}" + ("" if not_seen else " (no connect was seen: it sent without one)")


def _summary_names_line(connects):
    resolved_exes = {}
    for addr, port, exe in connects:
        if addr == "127.0.0.53" and port == "53":
            if exe not in resolved_exes:
                resolved_exes[exe] = 0
            resolved_exes[exe] += 1
    if not resolved_exes:
        return None
    parts = [f"{exe} ({cnt})" for exe, cnt in resolved_exes.items()]
    return f"block report: names were asked of systemd-resolved by: {', '.join(parts)}"


def _build_connect_map(connects):
    connect_map = {}
    for addr, port, exe in connects:
        key = (addr, port)
        if key not in connect_map:
            connect_map[key] = []
        if exe not in connect_map[key]:
            connect_map[key].append(exe)
    return connect_map


def summary(facts):
    since = facts["since"]
    ended = facts["ended"]
    blocked = facts["blocked"]
    connects = facts["connects"]
    users = facts["users"]

    head = f"since {since}, until {ended}" if ended else f"since {since}, still on"

    if facts["unread"]:
        return [f"block report: {head}: what was blocked is not known: {serverkernellog.NOT_READ}"]
    result = _summary_head(head, blocked)
    if isinstance(result, list):
        return result
    lines, sorted_places, place_counts = result

    if facts["not_seen"]:
        lines.append(f"block report: which programs sent them is not known: {facts['not_seen']}")
    connect_map = _build_connect_map(connects)

    for place in sorted_places:
        count = place_counts[place]
        lines.append(_summary_place_line(count, place, users, connect_map, facts["not_seen"]))

    names_line = _summary_names_line(connects)
    if names_line:
        lines.append(names_line)

    return lines


def _do_read(settings, server, name):
    command = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, command)
    proc = servers.run_ssh(argv, TIME_LIMIT, input=REPORT)
    if proc is None:
        msg = (f"server-setup: {name} did not answer within "
               f"{TIME_LIMIT:g} seconds: nothing was read.")
        sys.stderr.write(msg + "\n")
        return None, 203

    if proc.returncode == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be "
               "stopped, starting, or unreachable from here; nothing was read.")
        sys.stderr.write(msg + "\n")
        return None, 203

    if proc.returncode != 0:
        err_lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
        last_err = err_lines[-1] if err_lines else "it said nothing"
        msg = (f"server-setup: {name}: block report: the read failed on the "
               f"server (exit {proc.returncode}): {last_err}")
        sys.stderr.write(msg + "\n")
        return None, FAILED

    return read_report(proc.stdout), 0


def _write_out(out, since, lines):
    os.makedirs(out, exist_ok=True)
    base_name = since.replace(":", "")
    target_path = os.path.join(out, f"block-report-{base_name}.txt")
    counter = 2
    while os.path.exists(target_path):
        target_path = os.path.join(out, f"block-report-{base_name}-{counter}.txt")
        counter += 1
    with open(target_path, "w", encoding="utf-8") as f:
        f.writelines(line + "\n" for line in lines)
    return target_path


def report(settings, server, name, out=None):
    prefix = f"server-setup: {name}: "
    if out is not None and os.path.exists(out) and not os.path.isdir(out):
        sys.stderr.write(prefix + f"block report: {out} is not a folder\n")
        return 2

    facts, code = _do_read(settings, server, name)
    if facts is None:
        return code

    if not facts["since"]:
        print(prefix + "block report: no block has been on since the server last started: nothing to report")
        return 0

    lines = summary(facts)
    for line in lines:
        print(prefix + line)

    if out:
        path = _write_out(out, facts["since"], lines)
        print(prefix + f"block report: written to {path}")

    return FAILED if facts["unread"] or (facts["not_seen"] and facts["blocked"]) else 0
