"""What is known of server-setup's verbs besides their flags: which of them only read. PLAN.md, Settled 347."""

# Everything else changes something on the machine it is typed for, or on a drive.
READS = frozenset({"inspect", "check", "baseline", "hold status", "driver list", "log status", "block status", "block report", "names report", "memlog report", "freeze", "accept",
                   "network status", "stick check", "packages check", "read-only status", "log-folders status", "no-traces status"})


def called(args):
    """The verb with its action, as it is typed."""
    return " ".join(filter(None, (args.verb, getattr(args, "action", None))))


def only_reads(args):
    return called(args) in READS or getattr(args, "dry_run", False)
