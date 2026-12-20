"""server-setup first-boot's step that turns multicast DNS off: systemd-resolved listens for it on 5353/udp on every address, even with no link up, so
that `network status` and `accept` could never say the box listens for ssh only. Our drop-in keeps it off (MulticastDNS=no): nothing here uses .local
names. The functions work on the facts first-boot's read gives (@@mdns@@ and @@resolved@@) and say nothing and change nothing themselves. PLAN.md,
Settled 171 (Squirrel, 20 December 2026: "do b")."""
import shlex

DROPIN_DIR = "/etc/systemd/resolved.conf.d"
DROPIN_FILE = f"{DROPIN_DIR}/server-tools-no-mdns.conf"
DROPIN_LINES = ("# server-tools' server-setup first-boot: multicast DNS off (it listens on 5353/udp on every address); remove this file to have it again.",
                "[Resolve]", "MulticastDNS=no")
# The two lines first-boot's read adds before its end mark: whether our drop-in is there, and whether systemd-resolved runs.
READ = (f'echo "@@mdns@@ $(if [ -e {DROPIN_FILE} ]; then echo yes; else echo no; fi)"\n'
        'echo "@@resolved@@ $(systemctl is-active systemd-resolved 2>/dev/null)"\n')


def wanted(facts):
    """True only when mdns is "no" and resolved is "active"."""
    return facts.get("mdns") == "no" and facts.get("resolved") == "active"


def would_line(facts):
    """The dry run's line for this step."""
    return f"would turn multicast DNS off: our file {DROPIN_FILE} (MulticastDNS=no), and restart systemd-resolved: nothing listens for it then"


def question_part():
    """The dialog's words for this step."""
    return "turns multicast DNS off"


def script():
    """The shell text that does the step."""
    quoted = " ".join(shlex.quote(line) for line in DROPIN_LINES)
    return (
        f"mkdir -p {DROPIN_DIR}\n"
        f"printf '%s\\n' {quoted} > {DROPIN_FILE}\n"
        "systemctl restart systemd-resolved\n"
        "echo '@@did@@ mdns'\n"
    )


def wrong(facts):
    """What is not as asked after the step."""
    if wanted(facts):
        return ["multicast DNS is still on"]
    return []
