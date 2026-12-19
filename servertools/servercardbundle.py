"""server-card bundle: a project's committed tree written as one checked release file, to be carried on a stick and installed with card install-release. On the Mac, no ssh. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import hashlib  # noqa: F401
import os  # noqa: F401
import time  # noqa: F401
from pathlib import Path  # noqa: F401

from servertools import serverrelease  # noqa: F401

BUNDLE_USAGE = ("server-card: bundle takes only --out FOLDER, --dry-run, --commit REF and --who PROJECT --checkout FOLDER: "
                "server-card bundle --out FOLDER [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]")
OWN_PATHS = ("card", "server-job", "server-boot", "servertools")
