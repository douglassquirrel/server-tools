"""server-setup: take a server from bare to a checked, held, offline-ready model box, in phases, from the Mac.

Phase 1 only reads: `inspect` (the machine's facts), `check` (the card answers, its name, the open kernel module, every
NVIDIA package held) and `baseline` (the fuller record, written on the Mac). Each is one ssh call whose command changes
nothing on the server. PLAN.md, "server-setup", says what it does.
"""


def main(argv, now=None):
    """Run server-setup with these arguments; returns the exit code."""
    raise NotImplementedError("server-setup is not built yet (Miao task 61)")
