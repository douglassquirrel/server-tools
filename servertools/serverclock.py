"""The box's clock as one line to note: the time in UTC, the time zone, and whether network time is on. One read for `accept` and `network status`, which change nothing. PLAN.md, Settled 163 and 164 (qiang's mail of 12:14Z)."""

from servertools.serverreport import Check

READ = r"""
echo @@clock@@
date -u '+%Y-%m-%d %H:%M:%S'
echo @@clockset@@
timedatectl show -p Timezone -p NTP 2>/dev/null || true
echo @@clock_end@@
""".lstrip("\n")
LOOKED = "the time (UTC)"


def read_clock(text):
    """Read the clock facts from the text of the answer."""
    if "@@clock_end@@" not in text:
        return None
    lines = text.splitlines()
    sections = {}
    current = None
    for line in lines:
        if line.startswith("@@") and line.endswith("@@"):
            current = line[2:-2]
            sections[current] = []
        elif current is not None:
            sections[current].append(line)

    clock_lines = sections.get("clock", [])
    time_val = ""
    if clock_lines:
        time_val = clock_lines[0].strip()

    clockset_lines = sections.get("clockset", [])
    timezone_val = ""
    ntp_val = ""
    for line in clockset_lines:
        if line.startswith("Timezone="):
            timezone_val = line[len("Timezone="):]
        elif line.startswith("NTP="):
            ntp_val = line[len("NTP="):]

    return {"time": time_val, "timezone": timezone_val, "ntp": ntp_val}


def clock_checks(facts):
    """Return the checks for the clock facts."""
    time_val = facts["time"]
    if not time_val:
        found = "not known: the clock could not be read"
    else:
        tz = facts["timezone"] or "not known"
        ntp = facts["ntp"]
        if ntp == "yes":
            state = "on"
        elif ntp == "no":
            state = "off"
        else:
            state = "not known"
        found = f"{time_val} UTC; time zone {tz}; network time {state}"
    return [Check(LOOKED, "", found, "to note")]
