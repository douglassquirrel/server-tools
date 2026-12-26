"""card hold: a line in the state that says that a piece of work is being done on this server, though the card may be empty just now (PLAN.md, "card hold"; Request 28). It reserves nothing: no rule of the queue looks at it. It ends
by itself at its time. `card status` shows it, and an install stops at it."""
from servertools import typed
from servertools.cardbase import (
    CardError,
    clock_time,
    format_name_list,
    parse_duration,
)
from servertools.cardstopping import say_if_stopping

LONGEST = 86400
MOST_CHARACTERS = 200
WITH_A_YES = "with a yes from them or from the server's owner: --although-held NAME, the name of who said it"
USAGE = ('card: hold: card hold --who NAME --for DURATION "WHAT IS BEING DONE"  or  card hold --renew N --for DURATION --who NAME  or  '
         "card hold --end N --who NAME")


def _validate_args(args):
    """Check the arguments and return who, seconds, renew, end, what_clean. Raises CardError if invalid."""
    who = args.who
    duration = args.duration
    renew = args.renew
    end = args.end
    what_raw = args.what

    if who is None:
        raise CardError(USAGE, 2)

    what_clean = one_line(what_raw) if what_raw is not None else ""

    if not _is_valid_form(renew, end, duration, what_clean):
        raise CardError(USAGE, 2)

    if what_clean and len(what_clean) > MOST_CHARACTERS:
        raise CardError(f"card: hold: say what is being done in at most {MOST_CHARACTERS} characters", 2)

    seconds = None
    if duration is not None:
        seconds = parse_duration(duration)
        if seconds > LONGEST:
            raise CardError("card: hold: --for: at most 24h", 2)

    return who, seconds, renew, end, what_clean


def _is_valid_form(renew, end, duration, what_clean):
    """Return True if the combination of renew, end, duration, and what_clean forms a valid command."""
    new_hold = renew is None and end is None and duration is not None and what_clean != ""
    renewed = renew is not None and end is None and duration is not None and what_clean == ""
    ended = end is not None and renew is None and duration is None and what_clean == ""
    return new_hold or renewed or ended


def one_line(text):
    """The words on one line: each run of white space or control characters becomes one space, none at either end."""
    if text is None:
        return ""
    chars = []
    for char in text:
        if ord(char) < 32 or ord(char) == 127:
            chars.append(" ")
        else:
            chars.append(char)
    return " ".join("".join(chars).split())


def standing(state, now):
    """The holds whose time has not passed, in the order of their numbers."""
    holds = state.get("holds", [])
    active = [h for h in holds if h["until"] > now]
    active.sort(key=lambda h: h["id"])
    return active


def hold_line(hold):
    """A hold in words: 'hold 1, film, since 08:00Z until 16:00Z: the third film'."""
    since = clock_time(hold["since"])
    until = clock_time(hold["until"])
    return f"hold {hold['id']}, {hold['who']}, since {since} until {until}: {hold['what']}"


def going_on(holds):
    """All these holds in one sentence's part, joined with '; '."""
    return "; ".join(hold_line(h) for h in holds)


def what_to_do(holds):
    """What a refused install says after the holds: 'Wait for its end, or ask film; ' and WITH_A_YES; of several: 'Wait for their end, or ask film and lab; ...', each name once."""
    names = []
    seen = set()
    for h in holds:
        if h["who"] not in seen:
            names.append(h["who"])
            seen.add(h["who"])
    who_str = format_name_list(names)
    pronoun = "its" if len(holds) == 1 else "their"
    return f"Wait for {pronoun} end, or ask {who_str}; {WITH_A_YES}"


def _own_hold(where, state, number, who):
    """Find the hold with id `number` in `state["holds"]`. Raise CardError if it does not exist or belongs to someone else."""
    found = next((h for h in state["holds"] if h["id"] == number), None)
    if found is None:
        raise CardError(f"card: there is no hold {number} now: {typed.card(where, 'status')} shows those that stand.", 121)
    if found["who"] != who:
        raise CardError(f"card: hold {number} is {found['who']}'s, not {who}'s: it is as it was.", 121)
    return found


def _do_new_hold(where, state, who, seconds, what_clean, now):
    """Add a new hold to `state` and return the output line."""
    next_id = state.get("next_hold", 1)
    new_hold = {
        "id": next_id,
        "who": who,
        "what": what_clean,
        "since": now,
        "until": now + seconds
    }
    state["holds"].append(new_hold)
    state["next_hold"] = next_id + 1
    return (f"card: hold {next_id}: {who} until {clock_time(new_hold['until'])}: {new_hold['what']}. "
            f"It reserves nothing: jobs run as usual. It ends by itself then; sooner with: "
            f"{typed.card(where, 'hold', '--end', str(next_id), '--who', who)}")


def _do_renew_hold(where, state, number, who, seconds, now):
    """Renew the hold with id `number` owned by `who` and return the output line."""
    found = _own_hold(where, state, number, who)
    found["until"] = now + seconds
    return f"card: hold {number}: {who} until {clock_time(found['until'])}: {found['what']}."


def _do_end_hold(where, state, number, who):
    """End the hold with id `number` owned by `who` and return the output line."""
    found = _own_hold(where, state, number, who)
    state["holds"] = [h for h in state["holds"] if h["id"] != number]
    return f"card: hold {number} ({found['who']}: {found['what']}) is ended."


def command_hold(folder, args, clock):
    """card hold: write a hold, or with --renew or --end change one of the same name's."""
    who, seconds, renew, end, what_clean = _validate_args(args)
    now = clock.now()

    with folder.changing(now) as state:
        current_holds = standing(state, now)
        state["holds"] = current_holds

        if renew is not None:
            line = _do_renew_hold(folder.path, state, renew, who, seconds, now)
        elif end is not None:
            line = _do_end_hold(folder.path, state, end, who)
        else:
            line = _do_new_hold(folder.path, state, who, seconds, what_clean, now)

    print(line)
    if end is None:
        say_if_stopping(folder, state)
    return 0
