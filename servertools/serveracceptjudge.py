"""What server-setup accept makes of the facts it read on a machine, beside the values expected of it: one check a line. PLAN.md,
"server-setup accept"."""
from servertools.serverreport import Check


def judge(facts, expected):
    """The checks, in their order; what nothing was expected of is to note."""
    raise NotImplementedError(Check)
