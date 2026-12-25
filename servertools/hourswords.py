"""server-hours' words: the report `hourssum.count` gives, as text for a person. PLAN.md, "server-hours"."""

import time

from servertools.cardbase import format_name_list


def hm(seconds):
    """Seconds as hours and minutes, 25h07m; a part of a minute is left out."""
    h = seconds // 3600
    m = (seconds % 3600) // 60
    return f"{h}h{m:02d}m"


def _fmt_time(ts):
    """Format timestamp as YYYY-MM-DD HH:MMZ."""
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts)) + "Z"


def _day_row(name, figures, has_rate):
    """One row of the table of days, from a dict with up, busy, loading, idle and cost."""
    row = [name, hm(figures["up"])]
    if has_rate:
        row.extend([f"{figures['cost']['up']:.2f}", hm(figures["busy"]), f"{figures['cost']['busy']:.2f}",
                    hm(figures["loading"]), f"{figures['cost']['loading']:.2f}",
                    hm(figures["idle"]), f"{figures['cost']['idle']:.2f}"])
    else:
        row.extend([hm(figures["busy"]), hm(figures["loading"]), hm(figures["idle"])])
    return row


def _kinds_table(head, name, kinds, rate, currency):
    """The table of projects or services."""
    has_rate = rate is not None
    headers = [head, "jobs", "busy", "loading"]
    if has_rate:
        headers.append(currency)
    headers.append("of the hours up")
    rows = [headers]
    for k in kinds:
        row = [k[name], str(k["jobs"]), hm(k["busy"]), hm(k["loading"])]
        if has_rate:
            row.append(f"{k['cost']:.2f}")
        pct = round(k["share"] * 100)
        row.append(f"{pct}%")
        rows.append(row)
    return table(rows)


def _days_table(days, total, rate, currency):
    """The table of days with its row total, a list of lines."""
    has_rate = rate is not None
    day_headers = ["day", "up"]
    if has_rate:
        day_headers.extend([currency, "busy", currency, "loading", currency, "idle", currency])
    else:
        day_headers.extend(["busy", "loading", "idle"])

    day_rows = [day_headers]
    for d in days:
        day_rows.append(_day_row(d["day"], d, has_rate))
    day_rows.append(_day_row("total", total, has_rate))
    return table(day_rows)


def _first_line(server, report, currency):
    """The first line, with or without the rate, no newline in it."""
    from_str = _fmt_time(report["from"])
    to_str = _fmt_time(report["to"])
    rate = report["rate"]
    if rate is not None:
        at = f"at {rate:.2f} {currency} for each hour up"
        return f"server-hours: {server}, {from_str} to {to_str}, {at} (days are UTC)"
    return f"server-hours: {server}, {from_str} to {to_str} (days are UTC)"


def _plural(count, one, many):
    """The text for one, or the text for more."""
    return one if count == 1 else many.format(n=count)


def _stopped_note(stopped):
    """The line of the stops."""
    parts = []
    for start, end in stopped:
        s_str = _fmt_time(start)
        e_str = _fmt_time(end)
        length = hm(end - start)
        parts.append(f"{s_str} to {e_str} ({length})")
    return "Stopped, not counted: " + "; ".join(parts) + "."


def _job_notes(report):
    """The lines from the running job to the lines that could not be read, a list."""
    notes = []
    running = report["running"]
    if running:
        names = [f"{job['id']} ({job['who']})" for job in (running, *report.get("running_beside", []))]
        notes.append(f"Job {names[0]} is running: counted to now." if len(names) == 1 else f"Jobs {format_name_list(names)} are running: counted to now.")

    for job in report["unended"]:
        notes.append(
            f"Job {job['id']} ({job['who']}) has no known end, as the server or card stopped while it ran: "
            "none of that time is counted, so it is among the idle hours."
        )

    l_n_k = report["loading_not_kept"]
    if l_n_k > 0:
        one = "1 job has no loading time on record, from before card kept it: its loading counts as idle."
        many = ("{n} jobs have no loading time on record, from before card kept it: their loading counts as idle.")
        notes.append(_plural(l_n_k, one, many))

    service_names = [s["service"] for s in report["services"]]
    if "not kept" in service_names:
        notes.append('"not kept" is the jobs from before card kept a job\'s services.')

    reserved = report["reserved"]
    if reserved != 0:
        notes.append(f"The card was reserved for {hm(reserved)}: while no job ran, that counts as idle.")

    unread = report["unread"]
    if unread > 0:
        one = "1 line of card's log of use could not be read and is left out."
        many = "{n} lines of card's log of use could not be read and are left out."
        notes.append(_plural(unread, one, many))

    return notes


def _notes(report):
    """All the notes in their order, a list."""
    notes = []
    if report["stopped"]:
        notes.append(_stopped_note(report["stopped"]))

    notes.extend(_job_notes(report))

    asked_from = report.get("asked_from")
    if asked_from is not None and asked_from < report["record_begins"]:
        rb = _fmt_time(report["record_begins"])
        notes.append(f"The server's record of its starts begins at {rb}: its hours before that are not known.")

    if report["rate"] is not None:
        notes.append("Not counted: disks, and whatever else the provider bills for. Only its bill says.")
    else:
        notes.append("The server's settings have no hourly_cost: hours only.")

    return notes


def table(rows):
    """Rows of texts as lines: the first column to the left, the others to the right, two spaces between them."""
    if not rows:
        return []
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = []
    for row in rows:
        parts = []
        for i, cell in enumerate(row):
            if i == 0:
                parts.append(cell.ljust(widths[i]))
            else:
                parts.append(cell.rjust(widths[i]))
        line = "  ".join(parts).rstrip()
        lines.append(line)
    return lines


def words(server, report, currency):
    """The report as text, ending in a newline."""
    if not report["days"]:
        rb = _fmt_time(report["record_begins"])
        return f"server-hours: {server} has nothing on record in that time: the record of its starts begins at {rb}.\n"

    lines = [_first_line(server, report, currency), ""]
    lines.extend(_days_table(report["days"], report["total"], report["rate"], currency))
    lines.append("")

    projects = report["projects"]
    services = report["services"]
    if projects:
        lines.extend(_kinds_table("project", "who", projects, report["rate"], currency))
        lines.append("")
    if services:
        lines.extend(_kinds_table("services", "service", services, report["rate"], currency))
        lines.append("")
    if not projects and not services:
        lines.append("card ran no job in that time.")

    lines.extend(_notes(report))
    return "\n".join(lines) + "\n"
