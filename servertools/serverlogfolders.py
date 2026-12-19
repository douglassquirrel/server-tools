"""server-setup log-folders: the command log (auditd) and the terminal recordings (tlog, in the journal) kept on /data/work, so that they last through a restart under the read-only root. At the machine itself, as root, before read-only on. PLAN.md, Settled 165."""
import os  # noqa: F401
import shutil  # noqa: F401
import subprocess  # noqa: F401
from pathlib import Path

from servertools.serverplace import Place

ROOT = Path("/")
WORK = "/data/work"
LOG_DIR = WORK + "/log"
AUDIT_DIR = LOG_DIR + "/audit"
JOURNAL_DIR = LOG_DIR + "/journal"
AUDIT_CONF = "/etc/audit/auditd.conf"
AUDIT_RULES = "/etc/audit/rules.d/60-server-tools.rules"
AUDIT_DROPIN = "/etc/systemd/system/auditd.service.d/server-tools-work.conf"
JOURNAL_CONF = "/etc/systemd/journald.conf.d/server-tools-keep.conf"
PLACE = Place("here")
