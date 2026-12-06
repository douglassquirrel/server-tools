"""card: share one graphics card on a server between projects and its owner.

One folder of state on the server; no background process: each `card run` waits its own turn.
PLAN.md, "card", says what it does.
"""
import re

UNITS = {"s": 1, "m": 60, "h": 3600}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smh])")


class CardError(Exception):
    """A failure with a plain message for stderr and an exit code."""

    def __init__(self, message, code=120):
        super().__init__(message)
        self.message = message
        self.code = code


def not_a_duration(text):
    """The words for a duration that cannot be read."""
    return f"'{text}' is not a duration: give a number and s, m or h, such as 90s, 45m or 2h"


def parse_duration(text):
    """Seconds in a duration such as 90s, 45m or 2h; a CardError if it is not one."""
    match = DURATION.fullmatch(text)
    if not match or float(match.group(1)) == 0:
        raise CardError(f"card: {not_a_duration(text)}", 2)
    return float(match.group(1)) * UNITS[match.group(2)]


def parse_conf(text):
    """The settings in card.conf's text: OWNER, and SHORT and GRACE in seconds."""
    conf = {"SHORT": 1800, "GRACE": 60}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, equals, value = line.partition("=")
        key, value = key.strip(), unquote(value.strip())
        if not equals:
            raise CardError(f"card: card.conf line {number}: not KEY=value: '{line}'")
        if key not in ("OWNER", "SHORT", "GRACE"):
            raise CardError(
                f"card: card.conf line {number}: unknown setting '{key}': "
                "the settings are OWNER, SHORT and GRACE"
            )
        if key == "OWNER":
            conf[key] = value
            continue
        try:
            conf[key] = parse_duration(value)
        except CardError:
            raise CardError(
                f"card: card.conf line {number}: {key}: {not_a_duration(value)}"
            ) from None
    if not conf.get("OWNER"):
        raise CardError(
            "card: card.conf names no OWNER: add a line OWNER=NAME, the name whose commands come first"
        )
    return conf


def active_reservation(state, now):
    """The reservation still holding the card, or None."""
    reservation = state["reservation"]
    if reservation and reservation["until"] > now:
        return reservation
    return None


def whose_turn(state, conf, now):
    """The number of the job that may start now, or None."""
    if any(job["state"] == "running" for job in state["jobs"]):
        return None
    waiting = [job for job in state["jobs"] if job["state"] == "waiting"]
    reservation = active_reservation(state, now)
    if reservation:
        waiting = [job for job in waiting if job["who"] == reservation["who"]]
    if not waiting:
        return None
    return min(waiting, key=lambda job: turn_key(job, conf))["id"]


def turn_key(job, conf):
    """Sort key: put-back jobs, then the owner's, then short ones, then long; first come first."""
    if job["who"] == conf["OWNER"]:
        rank = 0
    elif job["limit"] <= conf["SHORT"]:
        rank = 1
    else:
        rank = 2
    return (not job["requeued"], rank, job["id"])


def unquote(value):
    """A value without the one pair of matching quotes around it, if it has them."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value
