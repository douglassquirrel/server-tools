"""The box's monthly look, as lines for `accept` (qiang's Request 19, part 2; PLAN.md, open question 114): the work disk is a disk of its own and has room, the
system disk is read-only, the card has no errors and is cool, each disk's wear and temperature. One read that changes nothing, its facts, and the checks."""

LOOKED_WORK = "/data/work a disk of its own"
READ = ""


def read_look(text):
    """The facts of the answer to READ inside a longer text; None when the answer was cut short."""
    raise NotImplementedError


def look_checks(facts):
    """The checks for the facts: a list of serverreport.Check."""
    raise NotImplementedError
