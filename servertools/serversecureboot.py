"""Secure Boot's state on a machine, for server-setup accept: one read that changes nothing, the state it gives, and the check line beside the
state expected of the machine (SECURE_BOOT in the file of expected values). PLAN.md, "server-setup accept"."""
from servertools.serverreport import Check

LOOKED = "Secure Boot"
MARKER = "@@secureboot@@"
BIOS_MSG = "cannot be read: this machine was started by BIOS, not UEFI"
NOT_SAID_MSG = "cannot be read: this machine was started by UEFI, but its SecureBoot variable is not there or is neither 0 nor 1"
READ = r'''echo "@@secureboot@@ $(if [ -d /sys/firmware/efi ]; then echo "uefi $(od -An -tu1 -j4 -N1 /sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c 2>/dev/null | tr -d ' ')"; else echo bios; fi)"''' + "\n"


def read_secure_boot(text):
    """The state in the answer to READ inside a longer text: on, off, bios, or empty when it cannot be told; None when the answer has no such line."""
    for line in text.splitlines():
        if line.startswith(MARKER):
            rest = line[len(MARKER):].strip()
            parts = rest.split()
            if parts == ["uefi", "1"]:
                return "on"
            if parts == ["uefi", "0"]:
                return "off"
            if parts == ["bios"]:
                return "bios"
            return ""
    return None


def secure_boot_checks(state, wanted):
    """The check for the state beside the one wanted (on, off, or None for nothing expected): a list of one serverreport.Check."""
    if state == "on" or state == "off":
        found = state
    elif state == "bios":
        found = BIOS_MSG
    else:
        found = NOT_SAID_MSG

    expected = wanted if wanted is not None else ""

    if wanted is None:
        verdict = "to note"
    elif state == wanted:
        verdict = "ok"
    else:
        verdict = "not ok"

    return [Check(LOOKED, expected, found, verdict)]
