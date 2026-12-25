"""card: a job queued with `card run --give-way DURATION` starts only when no job without the mark runs, waits, or has ended within that time (PLAN.md, "card run --give-way"; Settled 256). card has no
priorities: whoever is lower in the order marks its own jobs. A waiting job that the long-jobs window holds is not waited for, as it cannot start itself. The end of the last job without the mark is kept
in the state as `unmarked`: {"id", "ended"}."""
from servertools.cardbase import CardError, clock_time, parse_duration
from servertools.cardwindow import held

LONGEST = 86400


def parse_give_way(text):
    """The seconds that --give-way names, at most a day; None when the flag was not given."""
    if text is None:
        return None
    seconds = parse_duration(text)
    if seconds > LONGEST:
        raise CardError("card: --give-way: at most 24h", 2)
    return seconds


def note_end(state, job, now):
    """Keep that a job without the mark has ended now, when it had begun."""
    if job.get("give_way") is None and job.get("started") is not None:
        state["unmarked"] = {"id": job["id"], "ended": now}


def kept_back(state, conf, job, now):
    """Why a job that gives way may not start now, in words; None when it may, or has no mark."""
    give_way = job.get("give_way")
    if give_way is None:
        return None
    others = [one for one in state["jobs"] if one.get("give_way") is None]
    for other in others:
        if other["state"] == "running":
            return f"it gives way, and job {other['id']} runs"
    for other in others:
        if other["state"] == "waiting" and held(state, conf, other, now) is None:
            return f"it gives way, and job {other['id']} waits"
    unmarked = state.get("unmarked")
    if unmarked:
        start_from = unmarked["ended"] + give_way
        if now < start_from:
            until = clock_time(start_from)
            ended_at = clock_time(unmarked["ended"])
            return f"it gives way until {until}, as job {unmarked['id']} ended at {ended_at}"
    return None
