"""server-setup network status and network open: one report that shows a machine's network is closed, and the record of its set-up window.
PLAN.md, "server-setup network"."""
import calendar
import contextlib
import re
import time

from servertools import serverclock, serverexposure, servernetwork, serverreport
from servertools.serverplace import last_line
from servertools.serverreport import Check

_MORE = f"""\
echo @@window@@
cat "$root{servernetwork.WINDOW_FILE}" 2>/dev/null || true
echo @@connections@@
ss -Htun state established 2>/dev/null || true
echo @@started@@
journalctl -b -o cat -u systemd-networkd --no-pager 2>/dev/null | grep -m3 'DHCPv[46] address .* acquired' || true
if nft list table inet server-tools-block >/dev/null 2>&1; then echo "@@block@@ on"; else echo "@@block@@ off"; fi
BLOCKED=$(journalctl -k -b -o cat --no-pager 2>/dev/null | grep 'SERVER-TOOLS-BLOCKED ' || true)
COUNT=$(printf '%s\\n' "$BLOCKED" | grep -c 'SERVER-TOOLS-BLOCKED ' || true)
echo "@@blocked@@ $COUNT"
if [ "$COUNT" != "0" ]; then echo "$BLOCKED" | tail -n 1; fi
echo @@done@@
"""
MORE = _MORE.replace("echo @@done@@\n", serverexposure.READ + serverclock.READ + "echo @@done@@\n")
READ = servernetwork.READ + MORE
OPEN = f"""\
set -eu
root=$1
start=$2
limit=$3
record="$root{servernetwork.WINDOW_FILE}"
if [ -f "$record" ] && ! grep -q '^closed=' "$record"; then
    echo "@@extended@@"
    cat "$record"
    mkdir -p "$(dirname "$record")"
    opened=$(grep '^opened=' "$record" | cut -d= -f2)
    printf 'opened=%s\\nlimit=%s\\n' "$opened" "$limit" > "$record.new"
    mv "$record.new" "$record"
    exit 0
fi
mkdir -p "$(dirname "$record")"
printf 'opened=%s\\nlimit=%s\\n' "$start" "$limit" > "$record.new"
mv "$record.new" "$record"
echo "@@written@@"
"""


def read_status(text):
    """READ's answer as facts, with the window and what tried to get out; None if it is cut short."""
    if "@@done@@" not in text:
        return None
    facts = servernetwork.read_facts(text)
    if facts is None:
        return None
    parts = _sections(text)
    facts["window"] = _key_values(parts.get("window", []))
    facts["connections"] = _connections(parts.get("connections", []))
    facts["started"] = parts.get("started", [])
    block_lines = parts.get("block", [])
    facts["block"] = bool(block_lines and block_lines[0].strip() == "on")
    blocked_lines = parts.get("blocked", [])
    facts["blocked"], facts["last_blocked"] = _blocked(blocked_lines)
    exposure_facts = serverexposure.read_exposure(text)
    if exposure_facts is not None:
        facts["exposure"] = exposure_facts
    clock_facts = serverclock.read_clock(text)
    if clock_facts is not None:
        facts["clock"] = clock_facts
    return facts


def _key_values(lines):
    found = {}
    for line in lines:
        if "=" in line:
            key, _, value = line.partition("=")
            found[key.strip()] = value.strip()
    return found


def _connections(lines):
    connections = []
    for line in lines:
        fields = line.split()
        if len(fields) >= 2:
            local, remote = fields[-2], fields[-1]
            if not (remote.startswith(("127.", "[::1]"))):
                connections.append((local, remote))
    return connections


def _blocked(lines):
    count = 0
    last = ""
    if lines:
        with contextlib.suppress(ValueError):
            count = int(lines[0])
        if count > 0 and len(lines) > 1:
            last = lines[1]
    return count, last


def _sections(text):
    found, lines = {}, []
    for line in text.splitlines():
        mark = re.fullmatch(r"@@([a-z]+)@@ ?(.*)", line)
        if mark:
            lines = found.setdefault(mark[1], [])
            if mark[2]:
                lines.append(mark[2].strip())
        elif line.strip():
            lines.append(line.strip())
    return found


def status_checks(facts, now):
    """The closed checks plus four more: connections, addresses taken, outgoing blocks, and the window."""
    window = facts["window"]
    reopened = "reopened" in window and "closed" not in window
    checks = servernetwork.open_checks(facts) if reopened else servernetwork.closed_checks(facts)
    checks.append(_connections_check(facts["connections"]))
    checks.append(_started_check(facts["started"], reopened))
    checks.append(_outgoing_check(facts["block"], facts["blocked"], facts["last_blocked"]))
    checks.append(_window_check(facts["window"], now))
    if "exposure" in facts:
        checks.extend(serverexposure.exposure_checks(facts["exposure"]))
    if "clock" in facts:
        checks.extend(serverclock.clock_checks(facts["clock"]))
    return checks


def _connections_check(conns):
    if conns:
        found_str = f"{len(conns)}: " + "; ".join(f"{l} with {r}" for l, r in conns)
        return Check("connections with other machines", "none", found_str, "not ok")
    return Check("connections with other machines", "none", "none", "ok")


def _started_check(started, reopened=False):
    if reopened:
        found_str = "an address was taken: " + "; ".join(started) if started else "no address was taken"
        return Check("the network since this start", "an address", found_str, "ok" if started else "to note")
    if started:
        found_str = "an address was taken: " + "; ".join(started)
        return Check("the network since this start", "no address was taken", found_str, "not ok")
    return Check("the network since this start", "no address was taken", "no address was taken", "ok")


def _outgoing_check(block, count, last_blocked):
    looked = "what tried to get out since this start"
    if not block:
        return Check(looked, "", "not known: server-setup block is not on here", "to note")
    if count == 0:
        return Check(looked, "nothing", "nothing", "ok")
    found_str = f"{count}, the last: {last_blocked}"
    return Check(looked, "nothing", found_str, "not ok")


def _window_check(window, now):
    looked = "the set-up window"
    if not window:
        return Check(looked, "", "no window was opened here", "to note")
    if "reopened" in window and "closed" not in window:
        return Check(looked, "open again", f"reopened at {window['reopened']}", "ok")
    if "closed" in window:
        return Check(looked, "closed", f"closed at {window['closed']}", "ok")
    opened = window.get("opened", "")
    limit = window.get("limit", "")
    if not limit:
        return Check(looked, "closed", "its record has no limit", "not ok")
    try:
        limit_time = calendar.timegm(time.strptime(limit, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return Check(looked, "closed", "its record has no limit", "not ok")
    if limit_time < now:
        found_str = f"open since {opened}, and past its limit, {limit}"
    else:
        found_str = f"open since {opened}, to be closed by {limit}"
    return Check(looked, "closed", found_str, "not ok")


def network_status(place, now):
    """Show that a machine's network is closed; the exit code."""
    code, out, err = place.ask(READ, [""])
    if code is None or code != 0:
        return place.read_failed("network status", code, err, 240)
    facts = read_status(out)
    if facts is None:
        return place.read_failed("network status", code, err, 240)
    checks = status_checks(facts, now)
    for check in checks:
        place.say(f"network status: {serverreport.line(check)}")
    words, well = serverreport.total("network status", checks)
    place.say(f"network status: {words}")
    return 0 if well else 240


def network_open(place, days, now):
    """Write the record of the set-up window's opening; the exit code."""
    start = servernetwork.stamp(now)
    limit = servernetwork.stamp(now + days * 86400)
    code, out, err = place.ask(OPEN, ["", start, limit])
    if code is None or (code == 255 and not place.here):
        return place.read_failed("network open", code, err, 241)
    if code != 0:
        return place.fail(f"network open: the window's record cannot be written (exit {code}): {last_line(err)}", 241)
    if "@@extended@@" in out:
        record_data = _key_values(out.splitlines()[1:])
        old_opened = record_data.get("opened", "")
        old_limit = record_data.get("limit", "")
        msg = (f"the set-up window, open since {old_opened}, now ends {limit} "
               f"({days} {'day' if days == 1 else 'days'} from now; it was to end {old_limit}); network off closes it")
        place.say(f"network open: {msg}")
        return 0
    if "@@written@@" in out:
        msg = f"the set-up window is open from {start} to {limit} ({days} {'day' if days == 1 else 'days'}); network off closes it"
        place.say(f"network open: {msg}")
        return 0
    return place.fail("network open: unexpected answer", 241)
