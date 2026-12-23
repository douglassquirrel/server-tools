"""Secure Boot's state on a machine, for server-setup accept: one read that changes nothing, the state it gives, and the check line beside the
state expected of the machine (SECURE_BOOT in the file of expected values). PLAN.md, "server-setup accept"."""

LOOKED = "Secure Boot"
READ = ""


def read_secure_boot(text):
    """The state in the answer to READ inside a longer text: on, off, bios, or empty when it cannot be told; None when the answer has no such line."""
    raise NotImplementedError


def secure_boot_checks(state, wanted):
    """The check for the state beside the one wanted (on, off, or None for nothing expected): a list of one serverreport.Check."""
    raise NotImplementedError
