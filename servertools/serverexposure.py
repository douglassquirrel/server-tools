"""What a box shows to the network: how ssh lets people in, what listens, and whether the firewall is on. One read for `accept` and `network status`, which change nothing; the facts are read from its answer and judged here. PLAN.md, Settled 160 and 162 (qiang's adjustments)."""
import re

from servertools.serverreport import Check

READ = r"""
echo @@sshd@@
sshd -T 2>/dev/null | grep -E '^(passwordauthentication|kbdinteractiveauthentication|usepam|permitrootlogin) ' || true
echo @@keylogins@@
journalctl --no-pager -o cat _UID=0 _COMM=sshd _COMM=sshd-session 2>/dev/null | grep -c 'Accepted publickey' || true
echo @@listening@@
if said=$(ss -H -ltnup 2>&1); then printf '%s\n' "$said"; else echo "@@notlisted@@ ss: $(printf '%s' "$said" | tail -n 1)"; fi
echo @@firewall@@
ufw status 2>/dev/null | head -1 || true
echo @@exposure_end@@
""".lstrip("\n")
NOT_LISTED = "@@notlisted@@"          # ss could not be asked, and why
BY_KEY = ("prohibit-password", "without-password")
DHCP_CLIENT = ("udp", "68")
SSH = ("tcp", "22")


def read_exposure(text):
    """Read facts from the answer, or None if cut short."""
    if "@@exposure_end@@" not in text:
        return None
    sections = {}
    current_name = None
    for line in text.splitlines():
        if line.startswith("@@") and line.endswith("@@"):
            current_name = line[2:-2]
            sections[current_name] = []
        elif current_name is not None:
            sections[current_name].append(line)

    sshd_lines = sections.get("sshd", [])
    sshd = {}
    for l in sshd_lines:
        parts = l.strip().split(None, 1)
        if len(parts) == 2:
            sshd[parts[0].lower()] = parts[1]

    keylogins_text = "\n".join(sections.get("keylogins", [])).strip()
    try:
        keylogins = int(keylogins_text)
    except ValueError:
        keylogins = 0

    firewall_lines = sections.get("firewall", [])
    firewall = firewall_lines[0].strip() if firewall_lines else ""

    listening_lines = sections.get("listening", [])
    listening = []
    for l in listening_lines:
        parsed = _parse_listen_line(l)
        if parsed:
            listening.append(parsed)

    facts = {"sshd": sshd, "keylogins": keylogins, "firewall": firewall, "listening": listening}
    lost = [l[len(NOT_LISTED):].strip() for l in listening_lines if l.startswith(NOT_LISTED)]
    return {**facts, "not_listed": lost[0]} if lost else facts


def _parse_listen_line(line):
    """Parse one ss -H -ltnup line into (proto, address, port, program) or None."""
    words = line.split()
    if len(words) < 5:
        return None
    proto = words[0]
    addr_port = words[4]

    last_colon = addr_port.rfind(":")
    if last_colon == -1:
        return None
    port = addr_port[last_colon + 1:]
    addr = addr_port[:last_colon]

    if "%" in addr:
        addr = addr.split("%")[0]
    if addr.startswith("[") and addr.endswith("]"):
        addr = addr[1:-1]

    program = ""
    match = re.search(r'users:\(\("([^"]+)"', line)
    if match:
        program = match.group(1)

    return (proto, addr, port, program)


def exposure_checks(facts):
    """Give the five checks of what a box shows to the network."""
    return [
        _check_passwords(facts),
        _check_root_login(facts),
        _check_listening_on_network(facts),
        _check_listening_loopback(facts),
        _check_firewall(facts),
    ]


def _password_by_pam(sshd):
    """Whether a password still comes in with PasswordAuthentication off: PAM asks for it, by keyboard-interactive. None where one of the two settings is not known."""
    if "kbdinteractiveauthentication" not in sshd or "usepam" not in sshd:
        return None
    return sshd["kbdinteractiveauthentication"].lower() != "no" and sshd["usepam"].lower() != "no"


def _check_passwords(facts):
    """Check if ssh logins with a password are allowed."""
    looked = "ssh logins with a password"
    expected = "off"
    sshd = facts["sshd"]
    if "passwordauthentication" not in sshd:
        found = "not known: sshd's settings could not be read"
        verdict = "to note"
    else:
        val = sshd["passwordauthentication"].lower()
        by_pam = _password_by_pam(sshd)
        if val == "no" and by_pam is None:
            found = "not known: sshd's settings could not be read whole"
            verdict = "to note"
        elif val == "no" and not by_pam:
            found = "off"
            verdict = "ok"
        elif val == "yes" or by_pam:
            n = facts["keylogins"]
            if n == 0:
                found = "on; no login with a key is shown yet, so it stays on for now"
                verdict = "to note"
            else:
                plural = "is" if n == 1 else "are"
                noun = "login" if n == 1 else "logins"
                off = " and ".join([*(["PasswordAuthentication no"] if val == "yes" else []), *(["KbdInteractiveAuthentication no"] if by_pam else [])])
                found = f"on, and {n} {noun} with a key {plural} shown: turn it off ({off} in sshd's settings)"
                verdict = "not ok"
        else:
            found = "unknown value"
            verdict = "to note"
    return Check(looked, expected, found, verdict)


def _check_root_login(facts):
    """Check if root can login via ssh."""
    looked = "ssh login as root"
    expected = "off or by key only"
    sshd = facts["sshd"]
    if "permitrootlogin" not in sshd:
        found = "not known: sshd's settings could not be read"
        verdict = "to note"
    else:
        val = sshd["permitrootlogin"].lower()
        if val == "no":
            found = "off"
            verdict = "ok"
        elif val in BY_KEY:
            found = "by key only"
            verdict = "ok"
        elif val == "forced-commands-only":
            found = "only for a forced command"
            verdict = "ok"
        elif val == "yes":
            found = "on, with a password too"
            verdict = "not ok"
        else:
            found = "unknown value"
            verdict = "to note"
    return Check(looked, expected, found, verdict)


def _is_loopback(addr):
    """True if the address is loopback."""
    return addr.startswith("127.") or addr == "::1"


def _check_listening_on_network(facts):
    """Check what listens on non-loopback addresses."""
    looked = "what listens on the network"
    expected = "ssh only"
    if "not_listed" in facts:
        return Check(looked, expected, f"could not be looked at ({facts['not_listed']})", "not ok")
    listeners = facts["listening"]

    non_loopback = [l for l in listeners if not _is_loopback(l[1])]

    ssh_listeners = [l for l in non_loopback if (l[0], l[2]) == SSH]
    dhcp_listeners = [l for l in non_loopback if (l[0], l[2]) == DHCP_CLIENT]

    others = [l for l in non_loopback if (l[0], l[2]) != SSH and (l[0], l[2]) != DHCP_CLIENT]

    unique_others = {}
    for proto, addr, port, prog in others:
        key = (proto, port, prog)
        if key not in unique_others:
            unique_others[key] = True

    sorted_others = sorted(unique_others.keys(), key=lambda k: (int(k[1]), k[0]))

    if sorted_others:
        parts = []
        for proto, port, prog in sorted_others:
            if prog:
                parts.append(f"{port}/{proto} {prog}")
            else:
                parts.append(f"{port}/{proto}")
        found = f"{len(sorted_others)} besides ssh: " + "; ".join(parts)
        verdict = "not ok"
    elif ssh_listeners:
        found = "ssh only"
        if dhcp_listeners:
            found += ", and the DHCP client (68/udp)"
        verdict = "ok"
    else:
        found = "nothing listens on 22/tcp: ssh is not running"
        verdict = "to note"

    return Check(looked, expected, found, verdict)


def _check_listening_loopback(facts):
    """Check what listens on loopback addresses."""
    looked = "what listens on this machine only"
    expected = ""
    if "not_listed" in facts:
        return Check(looked, expected, f"could not be looked at ({facts['not_listed']})", "to note")
    listeners = facts["listening"]

    loopback = [l for l in listeners if _is_loopback(l[1])]

    unique_loopback = {}
    for proto, addr, port, prog in loopback:
        key = (proto, addr, port)
        if key not in unique_loopback:
            unique_loopback[key] = prog

    sorted_keys = sorted(unique_loopback.keys(), key=lambda k: (int(k[2]), k[0], k[1]))

    parts = []
    for proto, addr, port in sorted_keys:
        prog = unique_loopback[(proto, addr, port)]
        if prog:
            parts.append(f"{proto} {addr}:{port} {prog}")
        else:
            parts.append(f"{proto} {addr}:{port}")

    if parts:
        found = "; ".join(parts)
    else:
        found = "nothing"

    return Check(looked, expected, found, "to note")


def _check_firewall(facts):
    """Check if the firewall is active."""
    looked = "the firewall (ufw)"
    expected = "on"
    status = facts["firewall"]

    if status == "Status: active":
        found = "on"
        verdict = "ok"
    elif status == "Status: inactive":
        found = "off"
        verdict = "to note"
    else:
        found = "not known: ufw is not installed or could not be read"
        verdict = "to note"

    return Check(looked, expected, found, verdict)
