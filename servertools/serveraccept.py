"""server-setup accept: the acceptance checks of a new machine, over ssh or at the machine itself: one read, which changes nothing, its facts,
and the report. PLAN.md, "server-setup accept"."""
import contextlib
import re
import sys
import time

from servertools import (
    serverclock,
    serverexpect,
    serverexposure,
    serverkernellog,
    serverlook,
    serverreport,
    serversecureboot,
    serverunwhole,
)
from servertools.serveracceptjudge import judge
from servertools.serversensors import read_smart

__all__ = ["READ", "accept", "judge", "read_accept"]

_READ = (r"""
T=${1:-}
tool() {
  if command -v "$1" >/dev/null 2>&1; then "$@"; return; fi
  for d in usr/sbin usr/bin; do
    if [ -n "$T" ] && [ -x "$T/$d/$1" ]; then p=$T/$d/$1; shift; LD_LIBRARY_PATH=$(echo "$T"/usr/lib/*-linux-gnu) "$p" "$@"; return; fi
  done
  return 127
}
echo "@@cpu@@ $(LC_ALL=C lscpu | sed -n 's/^Model name: *//p' | head -1)"
echo "@@cores@@ $(LC_ALL=C lscpu -p=CORE,SOCKET | grep -v '^#' | sort -u | wc -l)"
echo "@@threads@@ $(nproc --all)"
. /etc/os-release; echo "@@release@@ $PRETTY_NAME"
echo "@@kernel@@ $(uname -r)"
echo "@@memory@@ $(awk '/^MemTotal:/{print $2}' /proc/meminfo)"
echo @@modules@@
tool dmidecode -t memory 2>/dev/null | sed -n 's/^\t\(Error Correction Type\|Size\|Type\|Type Detail\|Speed\|Configured Memory Speed\): */\1: /p'
echo "@@edac@@ $(ls -d /sys/devices/system/edac/mc/mc* 2>/dev/null | wc -l)"
echo @@card@@
tool nvidia-smi --query-gpu=name,memory.total,driver_version,power.default_limit,ecc.mode.current --format=csv,noheader 2>/dev/null
echo "@@cuda@@ $(tool nvidia-smi 2>/dev/null | sed -n 's/.*CUDA Version: *\([0-9.]*\).*/\1/p' | head -1)"
echo @@pci@@
lspci 2>/dev/null | grep -i nvidia
echo @@disks@@
lsblk -dnb -o NAME,SIZE,TYPE,MODEL 2>/dev/null
for n in $(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2 == "disk" {print $1}'); do
  echo "@@smart@@ $n"
  tool smartctl -j -H -A "/dev/$n" 2>/dev/null || true
done
echo @@errors@@
""" + f"if {serverkernellog.READABLE}; then" + r"""
  journalctl -k -b --no-pager -o short-iso 2>/dev/null | grep -E '\[Hardware Error\]|NVRM: Xid|EDAC MC[0-9]+: [0-9]+ [CU]E|I/O error, dev|critical medium error|Memory failure' | head -20
else echo @@unread@@; fi
echo @@links@@
ip -br addr 2>/dev/null
echo @@radios@@
for r in /sys/class/rfkill/*; do if [ -e "$r/type" ]; then echo "$(cat "$r/name") $(cat "$r/type") soft=$(cat "$r/soft") hard=$(cat "$r/hard")"; fi; done
echo @@end@@
""").lstrip("\n")

READ = _READ.replace("echo @@end@@\n", serverexposure.READ + serverclock.READ + serverlook.READ + serversecureboot.READ + serverunwhole.RESTART_READ + "echo @@end@@\n")


def read_accept(text):
    """The read's answer as facts; None if it was cut short."""
    sections = _sections(text)
    if sections is None:
        return None
    values = {name: sections.get(name, ("", []))[0] for name in ("cpu", "release", "kernel", "cuda", "cores", "threads", "edac", "memory")}
    lines = {name: [line.strip() for line in sections.get(name, ("", []))[1] if line.strip()]
             for name in ("modules", "card", "pci", "errors", "disks", "links", "radios")}
    modules, ecc = _parse_modules(lines["modules"])
    facts = {**{name: values[name] for name in ("cpu", "release", "kernel", "cuda")},
             **{name: _int_or_none(values[name]) for name in ("cores", "threads", "edac", "memory")},
             "ecc": ecc, "modules": modules, "card": _parse_card(lines["card"]), "pci": lines["pci"], "errors": None if "unread" in sections else lines["errors"],
             "disks": _parse_disks(lines["disks"], sections.get("smarts", [])), "links": _parse_links(lines["links"]),
             "radios": _parse_radios(lines["radios"])}
    exposure = serverexposure.read_exposure(text)
    if exposure is not None:
        facts["exposure"] = exposure
    clock = serverclock.read_clock(text)
    if clock is not None:
        facts["clock"] = clock
    look = serverlook.read_look(text)
    if look is not None:
        facts["look"] = look
    secure_boot = serversecureboot.read_secure_boot(text)
    if secure_boot is not None:
        facts["secure_boot"] = secure_boot
    if "nextkernel" in sections:
        facts["restart"] = serverunwhole.read_restart(text)
    return facts


def _sections(text):
    """The text parted at its @@name@@ marks: each name's value and lines, and every disk's "smart" in the list "smarts"."""
    if "@@end@@" not in text:
        return None
    sections, lines = {}, []
    for line in text.splitlines():
        mark = re.match(r"@@([^@]+)@@(.*)$", line)
        if not mark:
            lines.append(line)
            continue
        lines = []
        if mark[1] == "smart":
            sections.setdefault("smarts", []).append((mark[2].strip(), lines))
        else:
            sections[mark[1]] = (mark[2].strip(), lines)
    return sections


def _int_or_none(val):
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def _parse_modules(lines):
    """Parse dmidecode memory module lines."""
    modules = []
    current = None
    ecc_type = ""
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("Error Correction Type:"):
            ecc_type = stripped[len("Error Correction Type:"):].strip()
            continue
        parts = stripped.split(": ", 1)
        if len(parts) != 2:
            continue
        key, value = parts
        if key == "Size":
            if value == "No Module Installed":
                current = None
                continue
            current = {"size": value, "type": "", "detail": "", "speed": "", "configured": ""}
            modules.append(current)
        elif current is not None:
            if key == "Type":
                current["type"] = value
            elif key == "Type Detail":
                current["detail"] = value
            elif key == "Speed":
                current["speed"] = value
            elif key == "Configured Memory Speed":
                current["configured"] = value
    return modules, ecc_type


def _parse_card(lines):
    """Parse nvidia-smi csv output."""
    cards = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped == "No devices were found":
            continue
        parts = stripped.split(", ")
        if len(parts) != 5:
            continue
        name, mem_str, driver, power_str, ecc = parts
        memory = None
        if mem_str != "[N/A]" and "MiB" in mem_str:
            with contextlib.suppress(ValueError):
                memory = int(mem_str.split()[0])
        power = None
        if power_str != "[N/A]" and "W" in power_str:
            with contextlib.suppress(ValueError):
                power = float(power_str.split()[0])
        cards.append({"name": name, "memory": memory, "driver": driver, "power": power, "ecc": ecc})
    return cards


def _parse_disks(lines, smarts):
    """Parse lsblk disk lines and associate with smart data."""
    disks = []
    smart_map = {}
    for name, s_lines in smarts:
        content = "\n".join(s_lines).strip()
        smart_map[name] = content

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 3)
        if len(parts) < 3:
            continue
        name, size_str, dtype = parts[0], parts[1], parts[2]
        model = parts[3] if len(parts) > 3 else ""
        if dtype != "disk":
            continue
        size = _int_or_none(size_str)
        smart_text = smart_map.get(name)
        smart_data = None
        if smart_text:
            smart_data = read_smart(smart_text)
        disks.append({"name": name, "size": size, "model": model, "smart": smart_data})
    return disks


def _parse_links(lines):
    """Parse ip link lines."""
    links = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        name, state = parts[0], parts[1]
        addresses = parts[2:]
        links.append((name, state, addresses))
    return links


def _parse_radios(lines):
    """Parse rfkill radio lines."""
    radios = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split()
        if len(parts) < 4:
            continue
        name, r_type = parts[0], parts[1]
        soft_str = parts[2]
        hard_str = parts[3]
        soft_val = soft_str.endswith("=1")
        hard_val = hard_str.endswith("=1")
        radios.append({"name": name, "type": r_type, "soft": soft_val, "hard": hard_val})
    return radios


def accept(place, expect, out, now):
    """Run the acceptance checks on a machine."""
    try:
        expected = _expected_values(expect)
    except OSError as error:
        print(f"server-setup: {error}", file=sys.stderr)
        return 235
    except serverexpect.ExpectError as error:
        print(f"server-setup: {expect}: {error}", file=sys.stderr)
        return 235

    code, text, err = place.ask(READ)
    facts = read_accept(text) if code == 0 else None
    if code != 0 or facts is None:
        return place.read_failed("accept", code, err, 234)

    if "restart" in facts:
        facts["restart"]["here"] = place.here          # what is to be typed is named as it lies there
    checks = judge(facts, expected)
    lines = [serverreport.line(check) for check in checks]
    if not expect:
        lines.append("no --expect FILE: only the disks' health and the kernel's errors were judged")
    total_line, passed = serverreport.total("accept", checks)
    lines.append(total_line)

    for line in lines:
        place.say(f"accept: {line}")

    if out:
        return (_report(place, lines, out, now) or (0 if passed else 234))
    return 0 if passed else 234


def _report(place, lines, out, now):
    """Write the report and say where it is; returns exit code."""
    header = f"server-setup accept: {place.name}, {_utc_time(now)}"
    report_lines = [header] + lines
    try:
        path = serverreport.write(out, "accept", place.name, report_lines, now)
        place.say(f"accept: the report is in {path}")
    except serverreport.ReportError as error:
        return place.fail(f"accept: {error}", 235)
    return 0


def _expected_values(path):
    """Read the expected values file."""
    if path is None:
        return {"disks": []}
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as error:
        raise OSError(f"{path} cannot be read: {error.strerror}") from None
    except UnicodeDecodeError:
        raise OSError(f"{path} cannot be read: it is not text") from None
    return serverexpect.read_expected(text)


def _utc_time(now):
    """Format time as UTC string."""
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))
