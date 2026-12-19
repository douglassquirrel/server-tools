"""server-setup accept: the acceptance checks of a new machine, over ssh or at the machine itself: one read, which changes nothing, its facts,
and the report. PLAN.md, "server-setup accept"."""
import re

from servertools.serveracceptjudge import judge
from servertools.serversensors import read_smart

__all__ = ["READ", "judge", "read_accept"]

READ = ""


def read_accept(text):
    """The read's answer as facts; None if it was cut short."""
    raise NotImplementedError(re, read_smart)
