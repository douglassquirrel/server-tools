"""server-boot: one program of a project's kept running from the machine's start, as a systemd unit of ours: added, looked at, stopped, started, and taken
away. On the machine itself. PLAN.md, Settled 155, says what it does."""
from collections import namedtuple
from pathlib import Path

ROOT = Path("/")
# What add is given: env is a list of "KEY=VALUE", stop_wait whole seconds, argv the program's whole path and its arguments.
Program = namedtuple("Program", "who name user folder env stop_wait argv")
