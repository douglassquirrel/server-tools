"""server-setup hold: hold a server's NVIDIA driver and the kernel it was built for, so that no update replaces them
unasked; and let them go again. `hold status` reads only; `hold on` and `hold off` change the holds and our own apt
file, `/etc/apt/apt.conf.d/52server-tools-hold`, and nothing else. PLAN.md, "server-setup", "Phase 2", 2a, says what
it does.
"""


def hold(settings, server, name, action, dry_run=False):
    """Run hold status, on or off on the server; returns the exit code."""
    raise NotImplementedError("server-setup hold is not built yet (Miao task 64a)")
