"""server-setup driver: list the NVIDIA drivers Ubuntu offers a server, and install one, Ubuntu's own way
(`ubuntu-drivers install --gpgpu`), only with the hold off, the card idle and Squirrel's OK in a dialog. PLAN.md,
"server-setup", "Phase 2", 2b, says what it does.
"""


def driver(settings, server, name, action, wanted=None, dry_run=False):
    """Run driver list or install on the server; returns the exit code."""
    raise NotImplementedError("server-setup driver is not built yet (Miao task 65a)")
