"""server-card install's question to the server's card, before anything is sent: is a piece of work going on there (PLAN.md, "card hold"; Request 28)?"""
import json  # noqa: F401
import subprocess  # noqa: F401
import sys  # noqa: F401

from servertools import cardhold, servers  # noqa: F401


def ask(settings, server):
    """(the holds that stand, None), or (None, why it cannot be told); the pair (None, None) when ssh itself failed (exit 255)."""


def look(settings, server, name, although_held, dry_run):
    """Say on stderr what is going on on the server; the words to refuse the install with, or None when it may go on."""
