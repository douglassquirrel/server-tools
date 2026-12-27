"""card: a short job for a service that is loaded goes before the short job whose turn it is, where that one would stop the service (model-bench-tools' Request 60; PLAN.md,
"card: a short job for the loaded model before one that throws it out"). Only while nothing runs: a job that could join what runs is never held for one that needs the card alone,
and no sharer starts past a job that cannot share. No job passes where its start would stop a service that the first one uses. The job passed over keeps on itself since when it gives
way, how often and for which jobs and services (`passed`: {"times", "since", "by", "for"}); its own look notes the time, so that a passing job that never starts cannot hold it. No
other job starts before it once TIMES have, or SECONDS after the first time: it then waits at most for the end of the last that started. The owner's jobs, jobs put back, long ones
and those that give way neither pass nor are passed over, and among the jobs of one service the order stays."""
from servertools import cardshare
from servertools.cardbase import clock_time, format_name_list
from servertools.cardwindow import is_long

TIMES, SECONDS = 3, 300


def answering(state):
    """The names of the loaded services, but for those that did not answer when they were last asked (cardgone marks them): a job that uses one of those has to start it anew."""
    return {name for name, entry in state.get("loaded", {}).items() if not entry.get("silent")}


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
    """The job that goes before the first of these waiting jobs (in turn order), with nothing running: all it uses is loaded, the first would stop some of it, and it
    stops nothing that the first uses; None when the first goes."""
    if not order or cardshare.running_jobs(state):
        return None
    first, loaded = order[0], answering(state)
    stopped = _stops(first, loaded)
    if not stopped or first.get("no_wait") or not _plain_short(first, conf) or not _within_limit(first, now):          # who will not wait was queued only as it could start at once
        return None
    for job in order[1:]:
        uses = set(job.get("uses", []))
        if _plain_short(job, conf) and uses and uses <= loaded and uses & stopped and not _stops(job, loaded) & set(first.get("uses", [])):
            return job
    return None


def _for(first, other, state):
    """The loaded services for which the other job goes before the first."""
    return sorted(set(other.get("uses", [])) & _stops(first, answering(state)))


def note_waiting(state, conf, job, now):
    """The job looks, and gives way to a later one: the first time, it keeps the time, from which its limit is counted whether or not that one ever starts."""
    from servertools.cardstate import in_turn  # cardstate imports this module

    order = in_turn(state, conf, now)
    other = goes_first(order, state, conf, now) if order and order[0]["id"] == job["id"] else None
    if other is not None and job.get("passed") is None:
        job["passed"] = {"times": 0, "since": now, "by": [], "for": _for(job, other, state)}


def note_start(state, conf, job, now):
    """The job starts now: where it goes before the one whose turn it was, keep that on that one."""
    from servertools.cardstate import in_turn  # cardstate imports this module

    order = in_turn(state, conf, now)
    other = goes_first(order, state, conf, now)
    if other is None or other["id"] != job["id"]:
        return
    passed = order[0].get("passed") or {"times": 0, "since": now, "by": [], "for": []}
    services = sorted({*passed.get("for", []), *_for(order[0], job, state)})
    order[0]["passed"] = {"times": passed["times"] + 1, "since": passed["since"], "by": [*passed["by"], job["id"]], "for": services}


def passed_words(order, state, conf, job, now):
    """Why this job waits, where a later one goes first for its loaded service, or that it was passed over before, in words; None otherwise."""
    other = goes_first(order, state, conf, now) if order and order[0]["id"] == job["id"] else None
    passed = job.get("passed")
    if other is None:
        return _passed_before(passed) if passed and passed["times"] else None
    services = _for(job, other, state)
    one = len(services) == 1
    head = (f"job {other['id']} goes first, as it uses {format_name_list(services)}, which {'is' if one else 'are'} loaded, "
            f"and this job would stop {'it' if one else 'them'}: ")
    if passed is None:
        return head + f"no other job starts before it more than {TIMES} times, nor {SECONDS // 60} minutes after the first"
    since, last = clock_time(passed["since"]), clock_time(passed["since"] + SECONDS)
    if not passed["times"]:
        return head + f"giving way since {since}, no other job starts before it more than {TIMES} times, nor after {last}"
    times = "1 time" if passed["times"] == 1 else f"{passed['times']} times"
    return head + f"passed over {times} since {since}, no other job starts before it after {TIMES - passed['times']} more, nor after {last}"


def _passed_before(passed):
    """That the job was passed over, where none goes before it now."""
    jobs = format_name_list([str(number) for number in passed["by"]])
    services = f", for the loaded {format_name_list(passed['for'])}" if passed.get("for") else ""
    times = "1 time" if passed["times"] == 1 else f"{passed['times']} times"
    return f"passed over {times} since {clock_time(passed['since'])} ({'job' if len(passed['by']) == 1 else 'jobs'} {jobs}){services}"
