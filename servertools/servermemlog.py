"""server-setup memlog: a record of main memory, swap and the graphics card's memory through a test window, for the memory test
of Miao's tests: start, stop and report. PLAN.md, "server-setup memlog" (Settled 138), says what it does.
"""
import os
import sys

from servertools import serverkernellog, servers

TIME_LIMIT = 120
FAILED = 228          # what was asked for could not be done, or not be looked at


MINUTES = 90


INTERVAL = 5


START = """\
set -eu
minutes=$1
if systemctl is-active --quiet server-tools-memlog; then echo @@already@@; exit 0; fi
systemctl reset-failed server-tools-memlog.service 2>/dev/null || true
cat > /run/server-tools-memlog.sh <<'SAMPLER'
while :; do
  t=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  m=$(awk '/^MemTotal/{t=$2} /^MemAvailable/{a=$2} /^SwapTotal/{st=$2} /^SwapFree/{sf=$2} END{printf "%d,%d", (t-a)/1024, (st-sf)/1024}' /proc/meminfo)
  c=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1)
  echo "$t,$m,${c:-none}"
  sleep 5
done
SAMPLER
echo 'date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-memlog.ended' > /run/server-tools-memlog-ended.sh
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-memlog.since
rm -f /run/server-tools-memlog.ended
: > /run/server-tools-memlog.csv
systemd-run --quiet --unit server-tools-memlog --property=RuntimeMaxSec="${minutes}m" --property=ExecStopPost="/bin/sh /run/server-tools-memlog-ended.sh" --property=StandardOutput=append:/run/server-tools-memlog.csv /bin/sh /run/server-tools-memlog.sh
echo @@started@@
"""


STOP = """\
set -eu
if systemctl is-active --quiet server-tools-memlog; then systemctl stop server-tools-memlog; echo @@stopped@@; else echo @@not-running@@; fi
"""


READ = """\
echo "@@running@@ $(systemctl is-active server-tools-memlog 2>/dev/null)"
echo "@@since@@ $(cat /run/server-tools-memlog.since 2>/dev/null)"
echo "@@ended@@ $(cat /run/server-tools-memlog.ended 2>/dev/null)"
echo "@@samples@@"
cat /run/server-tools-memlog.csv 2>/dev/null
echo "@@kills@@"
since=$(cat /run/server-tools-memlog.since 2>/dev/null)
if [ -n "$since" ]; then
  if """ + serverkernellog.READABLE + """ && said=$(journalctl -k --since "$(date -u -d "$since" '+%Y-%m-%d %H:%M:%S') UTC" --no-pager 2>/dev/null); then printf '%s\\n' "$said" | grep -i -E 'out of memory|killed process|oom-kill' || true; else echo @@unread@@; fi
fi
echo "@@end@@"
"""


def _ssh(settings, server, command, script):
    if server["user"] != "root":
        command = "sudo -n " + command
    argv = servers.ssh_argv(settings, server, command)
    proc = servers.run_ssh(argv, TIME_LIMIT, input=script)
    return (None, "", "") if proc is None else (proc.returncode, proc.stdout, proc.stderr)


def _fail_change(name, verb, code, stderr):
    last = ""
    for line in reversed(stderr.splitlines()):
        if line.strip():
            last = line.strip()
            break
    if not last:
        last = "it said nothing"
    msg = f"memlog {verb}: the change failed on the server (exit {code}): {last}; see server-setup memlog report"
    print(f"server-setup: {name}: {msg}", file=sys.stderr)
    return FAILED


def _handle_change_response(name, verb, rc, out, err, marker_yes, marker_no, success_msg, no_change_msg):
    if rc is None or rc == 255:
        msg = f"memlog {verb}: the server did not answer: see server-setup memlog report"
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


def memlog_start(settings, server, name, minutes=MINUTES):
    cmd = f"sh -s {minutes}"
    rc, out, err = _ssh(settings, server, cmd, START)
    verb = "start"
    success = (f"memlog start: sampling main memory, swap and the card's memory every {INTERVAL} seconds on {name}, "
               f"for {minutes} minutes; then it stops by itself (memlog stop to stop it, memlog report to see the peaks)")
    no_change = "memlog start: already sampling: nothing changed"
    return _handle_change_response(name, verb, rc, out, err, "@@started@@", "@@already@@", success, no_change)


def memlog_stop(settings, server, name):
    cmd = "sh -s"
    rc, out, err = _ssh(settings, server, cmd, STOP)
    verb = "stop"
    success = "memlog stop: stopped (memlog report to see the peaks)"
    no_change = "memlog stop: it was not sampling: nothing changed"
    return _handle_change_response(name, verb, rc, out, err, "@@stopped@@", "@@not-running@@", success, no_change)


def read_log(text):
    facts = {"running": False, "since": "", "ended": "", "samples": [], "kills": [], "unread": False}
    section = ""
    for line in text.splitlines():
        if line == serverkernellog.MARK:
            facts["unread"] = True
        elif line.startswith("@@running@@"):
            val = _value_after_mark(line)
            if val is not None:
                facts["running"] = (val == "active")
        elif line.startswith("@@since@@"):
            val = _value_after_mark(line)
            if val is not None:
                facts["since"] = val
        elif line.startswith("@@ended@@"):
            val = _value_after_mark(line)
            if val is not None:
                facts["ended"] = val
        elif line.startswith("@@samples@@"):
            section = "samples"
        elif line.startswith("@@kills@@"):
            section = "kills"
        elif line.startswith("@@end@@"):
            section = ""
        else:
            _add_section_line(facts, section, line)
    return facts


def _add_section_line(facts, section, line):
    if section == "samples":
        parsed = _parse_sample(line)
        if parsed:
            facts["samples"].append(parsed)
    elif section == "kills":
        stripped = line.strip()
        if stripped:
            facts["kills"].append(stripped)


def _value_after_mark(line):
    parts = line.split(None, 1)
    if len(parts) > 1:
        return parts[1].strip()
    return None


def _parse_sample(line):
    parts = line.split(",")
    if len(parts) != 4:
        return None
    time_str, used_str, swap_str, card_str = parts
    try:
        used = int(used_str)
        swap = int(swap_str)
        if card_str.lower() == "none":
            card = None
        else:
            card = int(card_str)
    except ValueError:
        return None
    return (time_str, used, swap, card)


def peak(samples, column):
    best_val = None
    best_time = None
    for s in samples:
        val = s[column]
        if val is None:
            continue
        if best_val is None or val > best_val:
            best_val = val
            best_time = s[0]
    if best_val is None:
        return None
    return (best_val, best_time)


def summary(facts):
    since = facts["since"]
    ended = facts["ended"]
    samples = facts["samples"]
    kills = facts["kills"]
    prefix = "memlog report: "
    if ended:
        head = f"{prefix}since {since}, until {ended}"
    else:
        head = f"{prefix}since {since}, still sampling"
    lines = []
    lines.extend(_sample_lines(prefix, head, samples))
    lines.extend([f"{prefix}kernel: whether something was killed for lack of memory is not known: {serverkernellog.NOT_READ}"] if facts["unread"] else _kill_lines(prefix, kills))
    return lines


def _sample_lines(prefix, head, samples):
    lines = []
    if not samples:
        lines.append(f"{head}: no sample yet")
        return lines
    n_samples = len(samples)
    lines.append(f"{head}: {n_samples} samples, one every {INTERVAL} seconds")
    p_mem = peak(samples, 1)
    if p_mem:
        lines.append(f"{prefix}main memory in use: peak {p_mem[0]} MiB at {p_mem[1]}")
    p_swap = peak(samples, 2)
    if p_swap:
        if p_swap[0] == 0:
            lines.append(f"{prefix}swap in use: none")
        else:
            lines.append(f"{prefix}swap in use: peak {p_swap[0]} MiB at {p_swap[1]}")
    p_card = peak(samples, 3)
    if p_card:
        lines.append(f"{prefix}the card's memory in use: peak {p_card[0]} MiB at {p_card[1]}")
    else:
        lines.append(f"{prefix}the card's memory in use: no card was seen")
    return lines


def _kill_lines(prefix, kills):
    lines = []
    if not kills:
        lines.append(f"{prefix}kernel: nothing was killed for lack of memory")
    else:
        n_kills = len(kills)
        word = "program was" if n_kills == 1 else "programs were"
        lines.append(f"{prefix}kernel: {n_kills} {word} killed for lack of memory:")
        for k in kills:
            lines.append(f"{prefix}  {k}")
    return lines


def _read_state(settings, server, name):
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
        msg = f"memlog report: the read failed on the server (exit {rc}): {last}"
        print(f"server-setup: {name}: {msg}", file=sys.stderr)
        return None, FAILED

    return read_log(stdout), 0


def _write_report(lines, out_dir, since, samples_text):
    os.makedirs(out_dir, exist_ok=True)
    since_clean = since.replace(":", "")

    base_name = f"memlog-report-{since_clean}.txt"
    path_txt = os.path.join(out_dir, base_name)
    counter = 2
    while os.path.exists(path_txt):
        base_name = f"memlog-report-{since_clean}-{counter}.txt"
        path_txt = os.path.join(out_dir, base_name)
        counter += 1

    with open(path_txt, "w", encoding="utf-8") as f:
        f.writelines(line + "\n" for line in lines)

    csv_base = f"memlog-{since_clean}.csv"
    path_csv = os.path.join(out_dir, csv_base)
    counter = 2
    while os.path.exists(path_csv):
        csv_base = f"memlog-{since_clean}-{counter}.csv"
        path_csv = os.path.join(out_dir, csv_base)
        counter += 1

    with open(path_csv, "w", encoding="utf-8") as f:
        f.write(samples_text)

    return path_txt, path_csv


def memlog_report(settings, server, name, out=None):
    if out is not None and os.path.exists(out) and not os.path.isdir(out):
        print(f"server-setup: {name}: memlog report: {out} is not a folder", file=sys.stderr)
        return 2

    facts, code = _read_state(settings, server, name)
    if code != 0:
        return code

    if not facts["since"]:
        print(f"server-setup: {name}: memlog report: no sampling has run since the server last started: nothing to report")
        return 0

    lines = summary(facts)
    for line in lines:
        print(f"server-setup: {name}: {line}")

    if out is not None:
        samples_text = "".join(f"{s[0]},{s[1]},{s[2]},{'none' if s[3] is None else s[3]}\n" for s in facts["samples"])
        path_txt, path_csv = _write_report(lines, out, facts["since"], samples_text)
        print(f"server-setup: {name}: memlog report: written to {path_txt}")
        print(f"server-setup: {name}: memlog report: the samples are in {path_csv}")

    return FAILED if facts["unread"] else 0
