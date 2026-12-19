"""server-boot's command line: its flags and their refusals, and each verb handed to serverboot. PLAN.md, Settled 155, says what it does."""
import argparse  # noqa: F401
import re  # noqa: F401
import sys  # noqa: F401

from servertools import serverboot  # noqa: F401

WHO = r"[a-z0-9][a-z0-9-]{0,39}"
