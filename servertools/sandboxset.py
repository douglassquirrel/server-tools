"""A casual sandbox's set file, `/etc/card-sandbox/NAME.conf`, read as a pure function, and the systemd lines made from it.

A set file holds only `MEMORY=/run/NAME` (the memory disk, a server-boot mount) and one `ALLOW=PATH` line for each path that may be
written besides it. The sandbox's properties are fixed in code, so no file can weaken them. server-boot (a unit's lines) and card
(the `-p` words of a transient unit) both take them from `properties`."""
import os  # noqa: F401
import re  # noqa: F401
import stat  # noqa: F401
from dataclasses import dataclass  # noqa: F401
from pathlib import Path

SET_FOLDER = Path("/etc/card-sandbox")
