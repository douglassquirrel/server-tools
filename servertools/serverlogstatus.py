"""server-setup log-folders status: a read-only look at whether the command log and the journal are kept on /data/work as log-folders leaves them: where
each lies, the settings that keep a full disk from stopping the box, the three drop-ins, whether auditd and journald run, whether /data/work is a disk of its
own, and how much is kept. At the machine itself, as root; it changes nothing. PLAN.md, Settled 165 and 166."""
import os  # noqa: F401
from pathlib import Path

from servertools import serverlog, serverlogfolders, serverreport  # noqa: F401
from servertools.serverplace import Place

ROOT = Path("/")
PLACE = Place("here")
CEILING = serverlog.CEILING
NEEDS_ROOT = "not root: it reads files only root can read: run it with sudo; nothing was changed"


def run_command(argv):
    """Run a program and give its exit code."""
    return serverlogfolders.run_command(argv)
