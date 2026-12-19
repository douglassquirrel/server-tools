"""card install-release: a release file from a stick put on this machine, or the way back to the release before. Reads the file, never changes it; the work is releaseinstall's. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import time  # noqa: F401
from pathlib import Path

from servertools import releaseinstall  # noqa: F401
from servertools.cardbase import CardError  # noqa: F401

OWN_FILE = Path(__file__).resolve()
RELEASE_USAGE = ("card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run]  or  "
                 "card install-release --back NAME [--projects FOLDER] [--dry-run]")
