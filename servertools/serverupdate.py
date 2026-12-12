"""server-setup update: the deliberate update of a server: the hold let go, the package lists fetched and a full
upgrade made, the next kernel's NVIDIA module matched to the driver, the hold put back, a reboot, and the server read
again. Only with the card idle and Squirrel's OK in a dialog. PLAN.md, "server-setup", "Phase 2", 2c, says what it
does.
"""
import time


def update(settings, server, name, dry_run=False, clock=time.monotonic, sleep=time.sleep):
    """Run the update on the server; returns the exit code."""
    raise NotImplementedError("server-setup update is not built yet (Miao task 66a)")
