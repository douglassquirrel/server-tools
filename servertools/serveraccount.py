"""server-setup service-account: the service account (miao), the group that may read its logs, and the sudoers rule that lets one login run card as
that account, made at the machine itself, as root. PLAN.md, "The service account miao" (Request 22; Settled 191 and 192)."""
import re
from pathlib import Path

from servertools.serverplace import Place

ROOT = Path("/")
SUDOERS_FILE = "/etc/sudoers.d/server-tools-service-account"
NAME = re.compile(r"[a-z_][a-z0-9_-]{0,30}")
CARD = re.compile(r"/[A-Za-z0-9_+-][A-Za-z0-9_.+/-]*")
HOME = "/nonexistent"
SHELL = "/usr/sbin/nologin"
REFUSED, FAILED = 229, 230
PLACE = Place("here")


def service_account(user, group, login, card, dry_run):
    """Make the account, the group, the membership and the rule; the exit code."""
    raise NotImplementedError
