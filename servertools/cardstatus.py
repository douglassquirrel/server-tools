"""card's reports: `card status`, `card wait` and `card usage`."""
import calendar
import json
import sys
import time
from pathlib import Path

from servertools import cardowner, cardshare, cardtoclear, serverjobruns, typed
from servertools.cardbase import POLL, CardError, clock_time, format_duration, run_setting, say
from servertools.cardhold import hold_line, standing
from servertools.cardservices import services_part
from servertools.cardstate import (
    active_reservation,
    closing_was_cut_off,
    describe,
    drive_is_closing,
    end_of,
    ending_line,
    label,
    looking,
    no_such_job,
    passed_over,
    pending_words,
    run_code,
    turn_key,
)
from servertools.cardstopafter import over_line, plan_line
from servertools.cardstopwaits import waits_for
from servertools.cardwindow import held as held_why
from servertools.cardwindow import is_long, window_facts, window_line

INSTALLED = Path(__file__).resolve().parent.parent / "INSTALLED"


def with_short(out, conf):
    """Add 'short' to the output dict and to each running/waiting job."""
    out["short"] = conf["SHORT"]
    if out["running"]:
        out["running"] = dict(out["running"], short=not is_long(out["running"], conf))
    if "running_beside" in out:
        out["running_beside"] = [dict(job, short=not is_long(job, conf)) for job in out["running_beside"]]
    out["waiting"] = [dict(job, short=not is_long(job, conf)) for job in out["waiting"]]


def installed_now():
    """Read INSTALLED. Returns None if missing, or a dict with keys 'what', 'when', and optionally 'problem'."""
    if not INSTALLED.exists():
        return None
    try:
        text = INSTALLED.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {"what": None, "when": None, "problem": "INSTALLED cannot be read"}
    if not text.strip():
        return {"what": None, "when": None, "problem": "INSTALLED is empty"}
    lines = text.splitlines()
    what = lines[0].strip() if lines else ""
    when = lines[1].strip() if len(lines) > 1 else None
    return {"what": what, "when": when}


def installed_line(inst):
    """The 'Installed: ...' line for the text report."""
    if "problem" in inst:
        return f"Installed: not known ({inst['problem']})."
    elif inst["when"]:
        return f"Installed: {inst['what']} ({inst['when']})."
    else:
        return f"Installed: {inst['what']}."


def memory_now(conf):
    """The card's memory in use, as the MEMORY command says it; None without one."""
    if not conf.get("MEMORY"):
        return None
    try:
        code, lines = run_setting(conf["MEMORY"], "MEMORY")
    except CardError:
        return "cannot be read (it could not start)."
    if code:
        return f"cannot be read (exit {code})."
    return lines[0].strip() if lines else "cannot be read (it said nothing)."


def job_line(job):
    """The facts about a job waiting or running, after its number and who."""
    stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
    part = services_part(job)
    tail = f"{f', {cardtoclear.AFTER_IT}' if job.get('free_after') else ''}{f'; {part}' if part else ''}"
    expect = job.get("expect")
    expect_part = f", expected {format_duration(expect)}" if expect is not None else ""
    return f"limit {format_duration(job['limit'])}{expect_part}, {stopping}{tail}: {describe(job)}"


def loaded_line(record):
    """The 'Loaded: ...' line from the record of services on the card."""
    if not record:
        return "Loaded: nothing."
    parts = []
    for name in sorted(record):
        entry = record[name]
        since = clock_time(entry["since"])
        job, silent = entry.get("job"), ", which does not answer" if entry.get("silent") else ""
        if job is None:
            parts.append(f"{name} since {since} (not started by card){silent}")
        else:
            parts.append(f"{name} since {since} (job {job}){silent}")
    return "Loaded: " + "; ".join(parts) + "."


def _stop_line(folder, state, holds, held):
    """The line about a planned server stop, or one that is over with nobody told; None if there is nothing to tell."""
    if state.get("stop_after"):
        return plan_line(folder, state["stop_after"], waits_for(state["stop_after"]["until"], holds, held, state["reserve_queue"], drive_is_closing(), closing_was_cut_off(), serverjobruns.going()))
    return over_line(state["stop_over"]) if state.get("stop_over") else None


def command_status(folder, args, clock):
    """card status: what is reserved, what runs, what waits, what has ended. Reads only."""
    now = clock.now()
    state = looking(folder, now)
    held = active_reservation(state, now)
    running = cardshare.running_jobs(state)
    waiting = sorted((job for job in state["jobs"] if job["state"] == "waiting"),
                     key=lambda job: turn_key(job, folder.conf))
    has_services = bool(folder.conf.get("SERVICES"))
    inst = installed_now()
    holds = standing(state, now)
    stop_line = _stop_line(folder, state, holds, held)
    if args.json:
        out = {"reservation": held, "running": running[0] if running else None,
               "waiting": waiting, "ended": state["ended"][-10:],
               "reservations_waiting": [{"who": entry["who"], "duration": entry["duration"]}
                                        for entry in state["reserve_queue"]],
               "memory": memory_now(folder.conf), "stop_after": state.get("stop_after"),
               "stop_over": state.get("stop_over"), "stop_line": stop_line, "holds": holds}
        if len(running) > 1:
            out["running_beside"] = running[1:]
        if inst is not None:
            out["installed"] = inst
        if "LONG_WINDOW" in folder.conf:
            out["long_window"] = window_facts(state, folder.conf, now)
            out["waiting"] = [dict(job, held=held_why(state, folder.conf, job, now)) for job in waiting]
        out["waiting"] = [dict(job, passed_over=passed_over(state, folder.conf, job, now)) for job in out["waiting"]]
        with_short(out, folder.conf)
        if has_services:
            out["loaded"] = state.get("loaded", {})
        if cardtoclear.pending(state):
            out["to_clear"] = cardtoclear.pending(state)
        print(json.dumps(out))
        return 0
    if inst is not None:
        print(installed_line(inst))
    memory = memory_now(folder.conf)
    if memory is not None:
        print(f"Memory in use: {memory}")
    if has_services:
        print(loaded_line(state.get("loaded", {})))
    if cardtoclear.pending(state):
        print(cardtoclear.status_line(state, folder.path))
    for hold in holds:
        print(f"Work going on: {hold_line(hold)}")
    if held:
        if held.get("until") is None:
            print(f"Reserved: {pending_words(held)}.")
        else:
            print(f"Reserved: for {held['who']} until {clock_time(held['until'])}.")
    else:
        print("Reserved: no.")
    if state["reserve_queue"]:
        turns = ", ".join(f"{entry['who']} ({format_duration(entry['duration'])})"
                          for entry in state["reserve_queue"])
        print(f"Reservations waiting, in turn order: {turns}.")
    if stop_line:
        print(stop_line)
    window = window_line(state, folder.conf, now)
    if window:
        print(window)
    for job in running:
        print(f"Running: {label(job)} since {clock_time(job['started'])}, "
              f"{job_line(job)}")
        if job.get("card_gone"):
            print(f"  Its card process was killed, and its command runs on. Its limit is kept only while another job waits, or a server stop is planned: {typed.card(folder.path, 'stop', str(job['id']))} ends it.")
    if not running:
        print("Running: nothing.")
    print("Waiting, in turn order:" if waiting else "Waiting: nothing.")
    for job in waiting:
        why = held_why(state, folder.conf, job, now) or passed_over(state, folder.conf, job, now)
        print(f"  {label(job)}, {why}; {job_line(job)}" if why else f"  {label(job)}, {job_line(job)}")
    print("Ended lately:" if state["ended"] else "Ended lately: nothing.")
    for entry in state["ended"][-10:]:
        print(f"  {ending_line(entry)}")
    return 0


def command_wait(folder, args, clock):
    """card wait: return when the job has ended, saying how, with the code card run gave it;
    with --output, its kept output first."""
    while True:
        state = looking(folder, clock.now())
        entry = end_of(state, args.job)
        if entry:
            break
        if not any(job["id"] == args.job for job in state["jobs"]):
            raise no_such_job(folder, args.job)
        clock.sleep(POLL)
    if not args.output:
        print(ending_line(entry))
        return run_code(entry)
    data = kept_output(folder, args.job)
    if data is not None:
        sys.stdout.flush()
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    else:
        say(f"job {args.job} kept no output.")
    print(ending_line(entry), file=sys.stderr)
    return run_code(entry)


def command_log(folder, args, clock):
    """card log: print the kept output of a job on stdout, whether it waits, runs or has ended; never wait for it."""
    state = looking(folder, clock.now())
    if not any(job["id"] == args.job for job in state["jobs"]) and not end_of(state, args.job):
        raise no_such_job(folder, args.job)
    data = kept_output(folder, args.job)
    if data is not None:
        sys.stdout.flush()
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    else:
        say(f"job {args.job} kept no output.")
    return 0


def kept_output(folder, number):
    """The bytes of the job's kept output, or None when it is not there."""
    path = folder.output_path(number)
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        why = "permission denied" if isinstance(error, PermissionError) else error.strerror
        raise CardError(f"card: cannot read job {number}'s kept output, {path} ({why}): {cardowner.way_in(folder.path, path)}", 131) from None


def sum_uses(uses, since):
    """Sum card's log of use by name, counting each job once however often it ran."""
    by = {}
    seen_jobs = set()
    for use in uses:
        if use.get("lost"):
            continue
        start = use["from"] if since is None else max(use["from"], since)
        if use["to"] <= start:
            continue
        sums = by.setdefault(use["who"], {"jobs": 0, "job_count": 0, "reserved": 0, "reservation_count": 0})
        time_key, count_key = (("jobs", "job_count") if use["kind"] == "job" else ("reserved", "reservation_count"))
        sums[time_key] += use["to"] - start
        if count_key == "reservation_count":
            sums[count_key] += 1
        else:
            key = (use["who"], use["id"])
            if key not in seen_jobs:
                seen_jobs.add(key)
                sums[count_key] += 1
    return by


def lost_jobs(uses, since):
    """The lost uses as a list of {"id": ..., "who": ...}, each job once, in the order of the log."""
    out = []
    seen_ids = set()
    for use in uses:
        if not use.get("lost"):
            continue
        if since is not None and use["to"] <= since:
            continue
        jid = use["id"]
        if jid in seen_ids:
            continue
        seen_ids.add(jid)
        out.append({"id": jid, "who": use["who"]})
    return out


def _say_lost(lost):
    """The line that names the lost jobs; nothing when there is none."""
    if lost:
        whose = "its" if len(lost) == 1 else "their"
        print(f"Not counted, as {whose} end is not known: " + ", ".join(f"job {job['id']} ({job['who']})" for job in lost))


def _since(args):
    """Read --since from args, raising CardError if invalid."""
    if args.since is None:
        return None
    try:
        return calendar.timegm(time.strptime(args.since, "%Y-%m-%d"))
    except ValueError:
        raise CardError(f"card: --since '{args.since}' is not a date: give it as YYYY-MM-DD, "
                        "such as 2026-12-07", 2) from None


def command_usage(folder, args, clock):
    """card usage: the card's finished use, summed by name, from the log of use. Reads only."""
    since = _since(args)
    path = folder.path / "usage.log"
    uses = ([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if path.exists() else [])
    by = sum_uses(uses, since)
    lost = lost_jobs(uses, since)
    if args.json:
        print(json.dumps({"since": args.since, "by": by, "lost": lost}))
        return 0
    if not by:
        print("No use of the card recorded yet.")
        _say_lost(lost)
        return 0
    print(f"Use of the card{f' since {args.since}' if args.since else ''}, finished jobs and "
          "reservations:")
    for who in sorted(by):
        sums = by[who]
        print(f"  {who}: jobs {format_duration(sums['jobs'])} ({sums['job_count']}), reserved "
              f"{format_duration(sums['reserved'])} ({sums['reservation_count']})")
    _say_lost(lost)
    return 0
