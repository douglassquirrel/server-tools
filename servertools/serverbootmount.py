"""server-boot mount: a memory disk (a tmpfs systemd mount unit) made at each start of the machine, before the programs that write in it.

`server-boot --here mount add|remove|list|status`. The machine's folders are taken from `serverboot.ROOT` each time, so the tests can put them
elsewhere."""
import json  # noqa: F401
import os  # noqa: F401
import pwd  # noqa: F401
import re  # noqa: F401
import sys  # noqa: F401

from servertools import serverboot  # noqa: F401

PREFIX = "# server-boot mount "
