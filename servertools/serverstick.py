"""server-setup stick: our tools on a drive that is carried to a machine with no network, and a check of them there. PLAN.md, Settled 152."""
import time
from pathlib import Path

CHECKOUT = Path(__file__).resolve().parent.parent


def stamp(now, form="%Y-%m-%dT%H%M%SZ"):
    """The time in UTC, without the colons that exFAT refuses in a name."""
    return time.strftime(form, time.gmtime(now))
