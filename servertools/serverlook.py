"""The box's monthly look, as lines for `accept` (qiang's Request 19, part 2; PLAN.md, open question 114): the work disk is a disk of its own and has room, the
system disk is read-only, the card has no errors and is cool, each disk's wear and temperature. One read that changes nothing, its facts, and the checks."""

import json

from servertools.serverreadonly import BELOW
from servertools.serverreport import Check

LOOKED_WORK = "/data/work a disk of its own"
READ = r"""
echo @@look@@
echo "@@lookwork@@ $(findmnt -n -o SOURCE -M /data/work 2>/dev/null)"
echo "@@lookfull@@ $(df -P /data/work 2>/dev/null | awk 'NR==2{print $5}')"
echo "@@lookroot@@ $(findmnt -n -o FSTYPE / 2>/dev/null) $(findmnt -n -o OPTIONS -M /run/rootfsbase 2>/dev/null)"
echo @@lookcard@@
nvidia-smi --query-gpu=temperature.gpu,ecc.errors.uncorrected.aggregate.total,ecc.errors.corrected.aggregate.total,retired_pages.pending --format=csv,noheader,nounits 2>/dev/null
echo "@@lookxid@@ $(journalctl -k -b --no-pager 2>/dev/null | awk '/ kernel: /{n++} /NVRM: Xid/{x++} END{if (n) print x + 0}')"
for n in $(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2 == "disk" {print $1}'); do echo "@@lookdisk@@ $n"; smartctl -j -A "/dev/$n" 2>/dev/null || true; done
echo @@look_end@@
""".lstrip("\n")


def _parse_int(val):
    """Parse an integer from a string, returning None if not possible."""
    if val is None or val.strip() == "" or val.strip() == "[N/A]":
        return None
    try:
        return int(val.strip())
    except ValueError:
        return None


def _extract_section(lines, start_marker, end_marker):
    """Extract lines between markers, excluding the markers themselves."""
    try:
        start_idx = lines.index(start_marker)
        end_idx = lines.index(end_marker)
    except ValueError:
        return None
    return lines[start_idx + 1:end_idx]


def read_look(text):
    """The facts of the answer to READ inside a longer text; None when the answer was cut short."""
    lines = text.splitlines()
    section_lines = _extract_section(lines, "@@look@@", "@@look_end@@")
    if section_lines is None:
        return None

    work_source = ""
    work_used = None
    root_fstype = ""
    card_temp = None
    card_uncorr = None
    card_corr = None
    card_pending = None
    card_xid = None
    disks = []

    i = 0
    while i < len(section_lines):
        line = section_lines[i]
        if line.startswith("@@lookwork@@"):
            parts = line.split(" ", 1)
            work_source = parts[1].strip() if len(parts) > 1 else ""
        elif line.startswith("@@lookfull@@"):
            parts = line.split(" ", 1)
            val_str = parts[1].strip() if len(parts) > 1 else ""
            if val_str.endswith("%"):
                num_part = val_str[:-1]
                work_used = _parse_int(num_part)
        elif line.startswith("@@lookroot@@"):
            parts = line.split(" ", 1)
            root_fstype = parts[1].strip() if len(parts) > 1 else ""
        elif line == "@@lookcard@@":
            if i + 1 < len(section_lines):
                card_line = section_lines[i + 1]
                if not card_line.startswith("@@"):
                    vals = [v.strip() for v in card_line.split(",")]
                    if len(vals) >= 4:
                        card_temp = _parse_int(vals[0])
                        card_uncorr = _parse_int(vals[1])
                        card_corr = _parse_int(vals[2])
                        card_pending = _parse_int(vals[3])
                    i += 1
        elif line.startswith("@@lookxid@@"):
            parts = line.split(" ", 1)
            val_str = parts[1].strip() if len(parts) > 1 else ""
            card_xid = _parse_int(val_str)
        elif line.startswith("@@lookdisk@@"):
            parts = line.split(" ", 1)
            name = parts[1].strip() if len(parts) > 1 else ""
            json_lines = []
            j = i + 1
            while j < len(section_lines):
                next_line = section_lines[j]
                if next_line.startswith("@@"):
                    break
                json_lines.append(next_line)
                j += 1
            wear = None
            temp = None
            json_text = "\n".join(json_lines).strip()
            if json_text:
                try:
                    data = json.loads(json_text)
                    nvme_log = data.get("nvme_smart_health_information_log", {})
                    wear = _parse_int(str(nvme_log.get("percentage_used")))
                    temp_data = data.get("temperature", {})
                    temp = _parse_int(str(temp_data.get("current")))
                except (json.JSONDecodeError, TypeError, AttributeError):
                    pass
            disks.append({"name": name, "wear": wear, "temperature": temp})
            i = j - 1
        i += 1

    return {
        "work": {"source": work_source, "used": work_used},
        "root": root_fstype,
        "card": {
            "temperature": card_temp,
            "uncorrected": card_uncorr,
            "corrected": card_corr,
            "pending": card_pending,
            "xid": card_xid
        },
        "disks": disks
    }


def _check_work(work):
    """Return the two checks for the work disk: its own disk and room on it."""
    source = work["source"]
    if source:
        c1 = Check(LOOKED_WORK, "yes", f"yes: on {source}", "ok")
    else:
        c1 = Check(LOOKED_WORK, "yes", "no: nothing is mounted there, so what is written is lost at the next restart", "not ok")
    used = work["used"]
    if used is None:
        c2 = Check("room on /data/work", "under 90% used", "not known: it could not be read", "to note")
    elif used >= 90:
        c2 = Check("room on /data/work", "under 90% used", f"{used}% used", "not ok")
    else:
        c2 = Check("room on /data/work", "under 90% used", f"{used}% used", "ok")
    return [c1, c2]


def _check_root(root):
    """Return the check for the system disk. root: the kind of its filesystem and, under a layer in memory, how the real disk below it is mounted."""
    if not root:
        return Check("the system disk", "read-only", "not known: it could not be read", "to note")
    kind, _, below = root.partition(" ")
    if kind == "overlay":
        how, found = below.split(","), "read-only: changes go to memory (overlay)"
        if "ro" in how:
            return Check("the system disk", "read-only", found, "ok")
        return Check("the system disk", "read-only", f"{found}, but {BELOW['rw' in how]}: restart the machine (sudo reboot)", "not ok")
    return Check("the system disk", "read-only", f"can be written ({root})", "to note")


def _log_not_read(uncorr, corr, pending):
    """Return the check for the card's errors when the kernel's log could not be read."""
    if uncorr is None and corr is None and pending is None:
        found = "not known: the kernel's log could not be read; the card does not report memory errors"
    elif corr is not None and corr > 0:
        found = f"not known: the kernel's log could not be read; {corr} corrected memory errors"
    else:
        found = "not known: the kernel's log could not be read; no memory errors"
    return Check("the card's errors", "none", found, "to note")


def _check_card_errors(card):
    """Return the check for the card's errors."""
    xid = card["xid"]
    uncorr = card["uncorrected"]
    corr = card["corrected"]
    pending = card["pending"]
    issues = []
    if xid is not None and xid > 0:
        issues.append(f"{xid} Xid in the kernel's log")
    if uncorr is not None and uncorr > 0:
        issues.append(f"{uncorr} uncorrected memory errors")
    if pending is not None and pending > 0:
        issues.append(f"{pending} page waiting to be retired")
    if issues:
        if xid is None:
            issues.append("the kernel's log could not be read")
        return Check("the card's errors", "none", "; ".join(issues), "not ok")
    if xid is None:
        return _log_not_read(uncorr, corr, pending)
    if uncorr is None and corr is None and pending is None:
        return Check("the card's errors", "none", "none in the kernel's log; the card does not report memory errors", "to note")
    if corr is not None and corr > 0:
        return Check("the card's errors", "none", f"{corr} corrected memory errors", "to note")
    return Check("the card's errors", "none", "none: no Xid in the kernel's log, no memory errors", "ok")


def _check_card_temperature(temp):
    """Return the check for the card's temperature."""
    if temp is None:
        return Check("the card's temperature at rest", "under 70 °C", "not known: it could not be read", "to note")
    if temp >= 70:
        return Check("the card's temperature at rest", "under 70 °C", f"{temp} °C", "not ok")
    return Check("the card's temperature at rest", "under 70 °C", f"{temp} °C", "ok")


def _check_disk(disk):
    """Return the two checks for a disk: its wear and temperature."""
    name = disk["name"]
    wear = disk["wear"]
    d_temp = disk["temperature"]
    if wear is None:
        c1 = Check(f"wear of {name}", "under 80% used", "not known: it could not be read", "to note")
    elif wear >= 80:
        c1 = Check(f"wear of {name}", "under 80% used", f"{wear}% used", "not ok")
    else:
        c1 = Check(f"wear of {name}", "under 80% used", f"{wear}% used", "ok")
    if d_temp is None:
        c2 = Check(f"temperature of {name}", "under 70 °C", "not known: it could not be read", "to note")
    elif d_temp >= 70:
        c2 = Check(f"temperature of {name}", "under 70 °C", f"{d_temp} °C", "not ok")
    else:
        c2 = Check(f"temperature of {name}", "under 70 °C", f"{d_temp} °C", "ok")
    return [c1, c2]


def look_checks(facts):
    """The checks for the facts: a list of serverreport.Check."""
    checks = []
    checks.extend(_check_work(facts["work"]))
    checks.append(_check_root(facts["root"]))
    checks.append(_check_card_errors(facts["card"]))
    checks.append(_check_card_temperature(facts["card"]["temperature"]))
    for disk in facts["disks"]:
        checks.extend(_check_disk(disk))
    return checks
