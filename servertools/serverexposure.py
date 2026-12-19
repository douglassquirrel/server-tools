"""What a box shows to the network: how ssh lets people in, what listens, and whether the firewall is on. One read for `accept` and `network status`, which change nothing; the facts are read from its answer and judged here. PLAN.md, Settled 160 and 162 (qiang's adjustments)."""
import re  # noqa: F401

from servertools.serverreport import Check  # noqa: F401

READ = r"""
echo @@sshd@@
sshd -T 2>/dev/null | grep -E '^(passwordauthentication|permitrootlogin) ' || true
echo @@keylogins@@
journalctl --no-pager -o cat -u ssh -u sshd 2>/dev/null | grep -c 'Accepted publickey' || true
echo @@listening@@
ss -H -ltnup 2>/dev/null || true
echo @@firewall@@
ufw status 2>/dev/null | head -1 || true
echo @@exposure_end@@
""".lstrip("\n")
BY_KEY = ("prohibit-password", "without-password")
DHCP_CLIENT = ("udp", "68")
SSH = ("tcp", "22")
