"""card hold: a line in the state that says that a piece of work is being done on this server, though the card may be empty just now (PLAN.md, "card hold"; Request 28). It reserves nothing: no rule of the queue looks at it. It ends
by itself at its time. `card status` shows it, and an install stops at it."""
from servertools.cardbase import (  # noqa: F401
    CardError,
    clock_time,
    format_name_list,
    parse_duration,
)
from servertools.cardstate import looking  # noqa: F401

LONGEST = 86400
MOST_CHARACTERS = 200
USAGE = ('card: hold: card hold --who NAME --for DURATION "WHAT IS BEING DONE"  or  card hold --renew N --for DURATION --who NAME  or  '
         "card hold --end N --who NAME")


def one_line(text):
    """The words on one line: each run of white space or control characters becomes one space, none at either end."""


def standing(state, now):
    """The holds whose time has not passed, in the order of their numbers."""


def hold_line(hold):
    """A hold in words: 'hold 1, film, since 08:00Z until 16:00Z: the third film'."""


def going_on(holds):
    """All these holds in one sentence's part, joined with '; '."""


def what_to_do(holds):
    """What a refused install says after the holds: 'Wait for its end, or ask film; to install all the same: --although-held'; of several: 'Wait for their end, or ask film and lab; ...', each name once."""


def command_hold(folder, args, clock):
    """card hold: write a hold, or with --renew or --end change one of the same name's."""
