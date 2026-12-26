"""card: a short job for a service that is loaded goes before the short job whose turn it is, where that one would stop the service (model-bench-tools' Request 60; PLAN.md,
"card: a short job for the loaded model before one that throws it out"). The job passed over keeps on itself how often and since when (`passed`: {"times", "since", "by"}), and is
taken once it has been passed over TIMES times or for SECONDS, so that none waits for ever: with N short jobs before it, at most N times that. The owner's jobs, jobs put back, long
ones and those that give way neither pass nor are passed over, and among the jobs of one service the order stays."""
from servertools.cardbase import clock_time, format_name_list
from servertools.cardwindow import is_long

TIMES, SECONDS = 3, 300


def _plain_short(job, conf):
    """A project's short job, not put back and not giving way: the only kind that passes another or is passed over."""
    return job["who"] != conf["OWNER"] and not job["requeued"] and not is_long(job, conf) and job.get("give_way") is None


def _stops(job, loaded):
    """The loaded services that this job's start would stop: all that it neither uses nor keeps."""
    return loaded - set(job.get("uses", [])) - set(job.get("keeps", []))


def _within_limit(job, now):
    passed = job.get("passed")
    return passed is None or (passed["times"] < TIMES and now - passed["since"] < SECONDS)


def goes_first(order, state, conf, now):
    """The job that goes before the first of these waiting jobs (in turn order), as all it uses is loaded and the first would stop some of it; None when the first goes."""
    if not order:
        return None
    first, loaded = order[0], set(state.get("loaded", {}))
    stopped = _stops(first, loaded)
    if not stopped or not _plain_short(first, conf) or not _within_limit(first, now):
        return None
    for job in order[1:]:
        uses = set(job.get("uses", []))
        if _plain_short(job, conf) and uses and uses <= loaded and uses & stopped:
            return job
    return None


def note_start(state, conf, job, now):
    """The job starts now: where it goes before the one whose turn it was, keep that on that one."""
    from servertools.cardstate import in_turn  # cardstate imports this module

    order = in_turn(state, conf, now)
    other = goes_first(order, state, conf, now)
    if other is None or other["id"] != job["id"]:
        return
    passed = order[0].get("passed") or {"times": 0, "since": now, "by": []}
    order[0]["passed"] = {"times": passed["times"] + 1, "since": passed["since"], "by": [*passed["by"], job["id"]]}


def passed_words(order, state, conf, job, now):
    """Why this job waits, where a later one goes first for its loaded service, in words; None otherwise."""
    other = goes_first(order, state, conf, now) if order and order[0]["id"] == job["id"] else None
    if other is None:
        return None
    services = sorted(set(other.get("uses", [])) & _stops(job, set(state.get("loaded", {}))))
    one = len(services) == 1
    head = (f"job {other['id']} goes first, as it uses {format_name_list(services)}, which {'is' if one else 'are'} loaded, "
            f"and this job would stop {'it' if one else 'them'}: ")
    passed = job.get("passed")
    if passed is None:
        return head + f"a job is passed over so {TIMES} times at most, or for {SECONDS // 60} minutes"
    times = "1 time" if passed["times"] == 1 else f"{passed['times']} times"
    return (head + f"passed over {times} since {clock_time(passed['since'])}, it goes at the latest after {TIMES - passed['times']} more "
            f"or at {clock_time(passed['since'] + SECONDS)}")
