"""The file of expected values server-setup accept compares a new machine with (--expect FILE): KEY=VALUE lines, the machine's own, never in
the code. PLAN.md, "server-setup accept"."""
import re


class ExpectError(Exception):
    """A line that cannot be read: its number and why, in words."""


def read_expected(text):
    """The expected values in the file's text, by their names; an ExpectError for a wrong line."""
    raise NotImplementedError(re)
