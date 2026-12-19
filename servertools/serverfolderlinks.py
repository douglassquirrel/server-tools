"""server-setup folder-links: folders on /data/work, kept under the read-only root, and links to them from where programs look. At the machine itself, as root. PLAN.md, open question 109 and Settled 159."""
import os  # noqa: F401
import posixpath  # noqa: F401
from pathlib import Path

from servertools.serverplace import Place  # noqa: F401

ROOT = Path("/")
WORK = "/data/work"
