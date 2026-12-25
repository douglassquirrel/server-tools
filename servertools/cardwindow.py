"""card's long-jobs window (bernstein's Request 61): which long jobs are held, a job's size, and the window's line.

LONG_WINDOW in card.conf gives the window's hours in UTC, as minutes of the day (start, end); it may cross midnight.
`card window open|close` sets state["window"] = {"open", "until", "who"}, which counts instead of the hours until
"until", the window's next edge by its hours. A long job is one whose size is over SHORT."""
from servertools.cardbase import CardError, clock_time, format_duration

DAY = 86400


def size_of(job):
    """The job's size; a job queued before sizes were kept counts its limit."""
    return job.get("size", job["limit"])


def is_long(job, conf):
    return size_of(job) > conf["SHORT"]


def job_size(limit, uses, waits, loaded):
    """The limit, plus the WAIT of each service used that is not loaded."""
    return limit + sum(waits.get(name, 0) for name in uses if name not in loaded)


def open_by_hours(conf, now):
    """Whether the window's hours include now."""
    start, end = (minute * 60 for minute in conf["LONG_WINDOW"])
    second = now % DAY
    if start < end:
        return start <= second < end
    return second >= start or second < end


def next_edge(conf, now):
    """The next moment after now at which the window opens or shuts by its hours."""
    day = now - now % DAY
    edges = sorted(day + offset * DAY + minute * 60 for offset in (0, 1) for minute in conf["LONG_WINDOW"])
    return next(edge for edge in edges if edge > now)


def set_by_hand(state, now):
    """The window as opened or shut by `card window`, while that still counts; else None."""
    setting = state.get("window")
    return setting if setting and setting["until"] > now else None


def is_open(state, conf, now):
    hand = set_by_hand(state, now)
    return hand["open"] if hand else open_by_hours(conf, now)


def hours_words(conf):
    """The window's hours as people read them: 00:00Z to 06:30Z."""
    return " to ".join(f"{minute // 60:02d}:{minute % 60:02d}Z" for minute in conf["LONG_WINDOW"])


def may_be_held(job, conf):
    """Whether the window can hold this job at all: a project's long job that cannot be stopped."""
    return ("LONG_WINDOW" in conf and job["who"] != conf["OWNER"] and not job["stoppable"]
            and is_long(job, conf))


def held(state, conf, job, now):
    """Why the window holds this job now, in words; None when it does not."""
    if not may_be_held(job, conf):
        return None
    hand = set_by_hand(state, now)
    if hand and hand["open"]:
        return None
    if hand or not open_by_hours(conf, now):
        return f"held for the long-jobs window, {hours_words(conf)}"
    shuts = next_edge(conf, now)
    if now + size_of(job) > shuts:
        return f"held: it would not end before the long-jobs window shuts at {clock_time(shuts)}"
    return None


def window_line(state, conf, now):
    """card status's line about the window; None without LONG_WINDOW."""
    if "LONG_WINDOW" not in conf:
        return None
    head = f"Long-jobs window: {hours_words(conf)}, "
    hand = set_by_hand(state, now)
    if hand:
        how = ("open: opened", "shut: shut")[not hand["open"]]
        return f"{head}{how} by {hand['who']} until {clock_time(hand['until'])}, then by its hours."
    edge = format_duration(next_edge(conf, now) - now)
    if open_by_hours(conf, now):
        return f"{head}open (shuts in {edge})."
    return f"{head}shut (opens in {edge})."


def _may_give_way(job, conf):
    """Whether a running job is of the kind that gives way by day: a project's long one that can be stopped."""
    return job["who"] != conf["OWNER"] and job["stoppable"] and is_long(job, conf)


def gives_way_to(state, conf, job, now):
    """The number of the short job a running long one gives way to, outside the window; None if it goes on."""
    if "LONG_WINDOW" not in conf or not _may_give_way(job, conf) or is_open(state, conf, now):
        return None
    from servertools.cardstate import turn_key, whose_turn  # cardstate imports this module

    ready = [{key: fact for key, fact in other.items() if key != "preparing"} for other in state["jobs"]]
    if whose_turn({**state, "jobs": ready}, conf, now) is not None:
        return None     # it can start beside those that run: now, or once they have the service ready
    givers = sorted((other for other in ready if other["id"] == job["id"] or other["state"] == "running" and _may_give_way(other, conf)), key=lambda other: turn_key(other, conf))
    for stopped in ({givers[-1]["id"]}, {other["id"] for other in givers}):      # one place may be enough
        jobs = [dict(other, state="waiting", requeued=False) if other["id"] in stopped else other for other in ready]
        turn = whose_turn({**state, "jobs": jobs}, conf, now)
        first = next((other for other in jobs if other["id"] == turn), None)
        if first is not None and first["id"] not in stopped and not is_long(first, conf):
            return turn if job["id"] in stopped else None
    return None


def window_facts(state, conf, now):
    """The window for card status --json; None without LONG_WINDOW."""
    if "LONG_WINDOW" not in conf:
        return None
    hand = set_by_hand(state, now)
    return {"hours": hours_words(conf), "open": is_open(state, conf, now),
            "next_edge": hand["until"] if hand else next_edge(conf, now), "set_by": hand["who"] if hand else None}


def command_window(folder, args, clock):
    """card window open|close: the owner opens or shuts the window until its next edge by its hours."""
    conf = folder.conf
    if "LONG_WINDOW" not in conf:
        raise CardError("card: card.conf has no LONG_WINDOW: add a line LONG_WINDOW=HH:MM-HH:MM (UTC), such as "
                        "00:00-06:30.", 121)
    if args.who != conf["OWNER"]:
        raise CardError(f"card: only {conf['OWNER']}, the card's owner, may open or shut the long-jobs window: it is "
                        "unchanged.", 121)
    now = clock.now()
    with folder.changing(now) as state:
        state["window"] = {"open": args.how == "open", "until": next_edge(conf, now), "who": args.who}
        line = window_line(state, conf, now)
    print(line)
    return 0
