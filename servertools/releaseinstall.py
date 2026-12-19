"""card install-release's work: a release file put beside the others in PROJECTS/NAME/releases/ID and PROJECTS/NAME/current switched to it by one rename, and the way back to the release installed before. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import os  # noqa: F401
import shutil  # noqa: F401
import tarfile  # noqa: F401
from io import BytesIO  # noqa: F401
from pathlib import Path  # noqa: F401

from servertools import serverrelease, servers  # noqa: F401
from servertools.cardbase import CardError  # noqa: F401

INSTALLED = "INSTALLED"
REFUSED = 132
FAILED = 133
