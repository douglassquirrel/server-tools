"""server-hours' sums: the hours up, busy, loading and idle, by day, by project and by service, and what each cost. Pure: no clock, no server.
Each moment is counted once: jobs that ran at once (card's --shares) have equal parts of it. PLAN.md, "server-hours"."""

import time

from servertools import hoursread


def day_spans(begin, end):
    """The days from begin to end, UTC, as (day, from, to), each cut to the two."""
    if end <= begin:
        return []
    spans = []
    t = begin
    while t < end:
        day_start = int(t // 86400) * 86400
        next_day = day_start + 86400
        span_end = min(next_day, end)
        if span_end > t:
            date_str = time.strftime("%Y-%m-%d", time.gmtime(day_start))
            spans.append((date_str, t, span_end))
        t = span_end
    return spans


def seconds_in(begin, end, spans):
    """How many of the seconds from begin to end fall in the spans."""
    if end <= begin:
        return 0
    total = 0
    for s_from, s_to in spans:
        if s_to <= begin or s_from >= end:
            continue
        overlap_start = max(s_from, begin)
        overlap_end = min(s_to, end)
        if overlap_end > overlap_start:
            total += overlap_end - overlap_start
    return total


def _cost(seconds, rate):
    """Cost for seconds at rate per hour, rounded to 2 decimals, or None."""
    if rate is None:
        return None
    return round(seconds / 3600.0 * rate, 2)


def _job_begin(use):
    """The beginning time of a job use, using taken if present."""
    return use.get("taken", use["from"])


def _service_key(use):
    """The service string for grouping: sorted names, 'no service', or 'not kept'."""
    if "uses" not in use:
        return "not kept"
    uses_list = use["uses"]
    if not uses_list:
        return "no service"
    return ", ".join(sorted(uses_list))


def _in_period(use, begin, end):
    """Whether a use has any part in the period from begin to end."""
    start = _job_begin(use)
    return begin < end and start < end and use["to"] > begin


def _busy_loading(use, begin, end, ups):
    """The seconds of one use between begin and end, as (busy, loading): of a time that it had with others, its part."""
    busy = load = 0.0
    for part_from, part_to, among in use.get("parts") or [(_job_begin(use), use["to"], 1)]:
        first, last = max(part_from, begin), min(part_to, end)
        busy += seconds_in(max(use["from"], first), last, ups) / among
        if "taken" in use:
            load += seconds_in(first, min(use["from"], last), ups) / among
    return busy, load


def _with_parts(jobs):
    """The jobs, each that had the card with others given its `parts`: [(from, to, how many had the card then)]."""
    edges = sorted((edge, starts, index) for index, use in enumerate(jobs) if use["to"] > _job_begin(use) for edge, starts in ((_job_begin(use), True), (use["to"], False)))
    parts = [[] for _ in jobs]
    there, last = set(), None
    for edge, starts, index in edges:
        if there and edge > last:
            for other in there:
                parts[other].append((last, edge, len(there)))
        (there.add if starts else there.remove)(index)
        last = edge
    return [{**use, "parts": own} if any(among > 1 for _, _, among in own) else use for use, own in zip(jobs, parts)]


def _figures(begin, end, uses, ups, rate):
    """The dict {"up", "busy", "loading", "idle", "cost"} for the time from begin to end."""
    up = seconds_in(begin, end, ups)
    busy = sum(_busy_loading(u, begin, end, ups)[0] for u in uses)
    load = sum(_busy_loading(u, begin, end, ups)[1] for u in uses)
    r_up = round(up)
    r_busy = round(busy)
    r_load = round(load)
    r_idle = r_up - r_busy - r_load
    cost = None if rate is None else {
        "up": _cost(r_up, rate),
        "busy": _cost(r_busy, rate),
        "loading": _cost(r_load, rate),
        "idle": _cost(r_idle, rate)
    }
    return {"up": r_up, "busy": r_busy, "loading": r_load, "idle": r_idle, "cost": cost}


def _kinds(name, key, uses, period, ups, rate):
    """The sorted list for projects or services; name is "who" or "service"."""
    stats = {}
    for u in uses:
        k = key(u)
        if k not in stats:
            stats[k] = {"ids": set(), "busy": 0.0, "loading": 0.0}
        stats[k]["ids"].add(u["id"])
        b, ld = _busy_loading(u, period[0], period[1], ups)
        stats[k]["busy"] += b
        stats[k]["loading"] += ld

    total_up = seconds_in(period[0], period[1], ups)
    res = []
    for k, v in stats.items():
        share = round((v["busy"] + v["loading"]) / total_up, 4) if total_up > 0 else 0
        c = None if rate is None else round((v["busy"] + v["loading"]) / 3600.0 * rate, 2)
        res.append({name: k, "jobs": len(v["ids"]), "busy": round(v["busy"]),
                    "loading": round(v["loading"]), "cost": c, "share": share})
    res.sort(key=lambda x: (-x["busy"] - x["loading"], x[name]))
    return res


def _stopped(gaps, begin, end):
    """The gaps cut to the period."""
    res = []
    for s_from, s_to in gaps:
        c_from = max(s_from, begin)
        c_to = min(s_to, end)
        if c_to > c_from:
            res.append([c_from, c_to])
    return res


def _period(answer, ups, since, until):
    """The period's (begin, end)."""
    now = answer["now"]
    record_begins = ups[0][0] if ups else now
    p_begin = max(since, record_begins) if since is not None else record_begins
    p_end = min(until, now) if until is not None else now
    return p_begin, p_end


def _days(begin, end, uses, ups, rate):
    """The list of the days."""
    days_report = []
    for day, d_s, d_e in day_spans(begin, end):
        day_uses = [u for u in uses if _in_period(u, d_s, d_e)]
        figs = _figures(d_s, d_e, day_uses, ups, rate)
        days_report.append({"day": day, **figs})
    return days_report


def _reserved(uses, begin, end, ups):
    """The seconds of the reservations, rounded to an int."""
    reserved_sec = 0.0
    for u in uses:
        if u["kind"] == "reservation" and _in_period(u, begin, end):
            reserved_sec += seconds_in(max(u["from"], begin), min(u["to"], end), ups)
    return round(reserved_sec)


def _run_info(running, begin, end):
    if running is not None and _in_period(running, begin, end):
        return {"id": running["id"], "who": running["who"]}
    return None


def _is_lost(use, boots):
    """Whether the end of a job is not known: card marked its line, or the machine started again while it ran."""
    if use.get("kind") != "job":
        return False
    if use.get("lost"):
        return True
    return any(use["from"] < start <= use["to"] for start, _ in boots)


def _unended_info(unended, lost, begin, end):
    """The jobs with no known end that have a part in the period, each once, by number."""
    items = []
    seen = set()
    for use in lost:
        if _in_period(use, begin, end):
            uid = use["id"]
            if uid not in seen:
                seen.add(uid)
                items.append({"id": uid, "who": use["who"]})
    if unended is not None and unended["from"] < end:
        uid = unended["id"]
        if uid not in seen:
            seen.add(uid)
            items.append({"id": uid, "who": unended["who"]})
    items.sort(key=lambda x: x["id"])
    return items


def count(answer, since, until, rate):
    """The report of what `read_answer` gave, for the time from since to until (each None or seconds), at rate an hour
    (or None)."""
    ups, gaps = hoursread.up_spans(answer["boots"], answer["now"])
    begin, end = _period(answer, ups, since, until)
    all_jobs = [use for use in answer["uses"] if use["kind"] == "job"]
    running = answer["running"]
    all_running = ([running] if running is not None else []) + answer.get("running_beside", [])
    all_jobs.extend(all_running)

    lost_uses = [u for u in all_jobs if _is_lost(u, answer["boots"])]
    filtered_jobs = [u for u in all_jobs if not _is_lost(u, answer["boots"])]
    jobs = [u for u in _with_parts(filtered_jobs) if _in_period(u, begin, end)]

    run_info, *beside = [info for info in (_run_info(use, begin, end) for use in all_running if use not in lost_uses) if info] or [None]
    unended = _unended_info(answer["unended"], lost_uses, begin, end)

    return {
        "from": begin, "to": end, "record_begins": ups[0][0] if ups else answer["now"], "rate": rate,
        "days": _days(begin, end, jobs, ups, rate),
        "total": _figures(begin, end, jobs, ups, rate),
        "projects": _kinds("who", lambda use: use["who"], jobs, (begin, end), ups, rate),
        "services": _kinds("service", _service_key, jobs, (begin, end), ups, rate),
        "stopped": _stopped(gaps, begin, end),
        "running": run_info,
        **({"running_beside": beside} if beside else {}),
        "unended": unended,
        "loading_not_kept": len({use["id"] for use in jobs if "taken" not in use}),
        "reserved": _reserved(answer["uses"], begin, end, ups),
        "unread": answer["unread"],
    }
