"""The report of server-setup's box verbs: one line a check, and the same lines in a file. PLAN.md, "server-setup at the box"."""
import time
from collections import namedtuple
from pathlib import Path

# What was looked at, what was expected ("" when nothing is), what was found, and the verdict: ok, not ok or to note.
Check = namedtuple("Check", "looked expected found verdict")


class ReportError(Exception):
    """The report cannot be written: why, in words."""


def line(check):
    """One check as one line."""
    found = " ".join(check.found.split())
    expected = f" (expected {check.expected})" if check.expected else ""
    return f"{'NOT OK' if check.verdict == 'not ok' else check.verdict}: {check.looked}: {found}{expected}"


def total(verb, checks):
    """The last line, and whether all is well: something was looked at, and no check is not ok."""
    counts = {verdict: sum(1 for check in checks if check.verdict == verdict) for verdict in ("ok", "not ok", "to note")}
    if not checks:
        return f"{verb} NOT passed: nothing was looked at", False
    if counts["not ok"]:
        return f"{verb} NOT passed: {counts['not ok']} not ok, {counts['ok']} ok, {counts['to note']} to note", False
    return f"{verb} passed: {counts['ok']} ok, {counts['to note']} to note", True


def write(folder, verb, name, lines, now):
    """Write the lines to a file of their own in the folder, made if missing; its path."""
    folder = Path(folder)
    path = folder / f"{verb}-{name}-{time.strftime('%Y-%m-%dT%H%M%SZ', time.gmtime(now))}.txt"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(path, "x", encoding="utf-8") as file:
            file.write("".join(f"{text}\n" for text in lines))
    except FileExistsError:
        if path.exists():
            raise ReportError(f"{path} is there already: nothing was written over") from None
        raise ReportError(f"{folder} cannot be written: it is not a folder") from None
    except OSError as error:
        raise ReportError(f"{folder} cannot be written: {error.strerror}") from None
    return path
