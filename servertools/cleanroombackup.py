"""cleanroom backup, and the mark that tells a backup drive from a main one. PLAN.md, question 117 (qiang's Request 21)."""
from collections import namedtuple

from servertools.cleanroomchecks import CODE, at
from servertools.serverreadonly import Failed

MARK = ".cleanroom-pair"
Pair = namedtuple("Pair", "main backup")


def mark_text(main, backup):
    """The mark of a backup drive: one line naming the main drive and the backup."""
    return f"MAIN={main} BACKUP={backup}\n"


def parse_mark(text):
    """The pair that a mark names; a Failed that shows the mark if it is none."""
    found = {}
    for word in text.split():
        key, _, value = word.partition("=")
        if key not in ("MAIN", "BACKUP") or key in found or not CODE.fullmatch(value):
            found = {}
            break
        found[key] = value
    if len(found) != 2 or found["MAIN"] == found["BACKUP"]:
        raise Failed(f"the mark {text.strip()!r} is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08")
    return Pair(found["MAIN"], found["BACKUP"])


def read_mark(place):
    """The pair that the mark of the drive at this place names; None if it has no mark; a Failed if the mark cannot be read."""
    try:
        text = at(f"{place}/{MARK}").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise Failed(f"the mark cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None
    return parse_mark(text)
