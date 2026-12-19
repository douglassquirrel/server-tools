"""server-setup read-only: the system disk read-only at every start, with a layer in memory over it, so that nothing written there outlives a restart; whether it
is so; and the way back. By dracut's own rd.overlay, one word on the kernel's command line. PLAN.md, Settled 153 and 154."""
from pathlib import Path

ROOT = Path("/")
