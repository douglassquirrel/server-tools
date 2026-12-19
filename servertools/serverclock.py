"""The box's clock as one line to note: the time in UTC, the time zone, and whether network time is on. One read for `accept` and `network status`, which change nothing. PLAN.md, Settled 163 and 164 (qiang's mail of 12:14Z)."""
import re  # noqa: F401

from servertools.serverreport import Check  # noqa: F401

READ = r"""
echo @@clock@@
date -u '+%Y-%m-%d %H:%M:%S'
echo @@clockset@@
timedatectl show -p Timezone -p NTP 2>/dev/null || true
echo @@clock_end@@
""".lstrip("\n")
LOOKED = "the time (UTC)"
