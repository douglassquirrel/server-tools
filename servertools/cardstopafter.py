"""card's planned server stop: `card stop-after` and `cancel-stop`, and card status's line about the plan (moved
from cardjobs.py unchanged, 12 December 2026, to keep that module short)."""
import shlex

from servertools.cardbase import CardError, clock_time, run_setting
from servertools.cardstate import end_of, end_plan, label, looking, no_such_job


def planned_job(state, number):
    """The job a server stop may be planned after: waiting or running; else a refusal."""
    plan = state.get("stop_after")
    if plan:
        raise CardError(f"card: a server stop is already planned, after job {plan['job']} ({plan['who']}): cancel it "
                        "first with card cancel-stop", 121)
    job = next((other for other in state["jobs"] if other["id"] == number), None)
    if job is None and end_of(state, number):
        raise CardError(f"card: job {number} has already ended: name a job that waits or runs", 121)
    if job is None:
        raise no_such_job(number)
    return job


def command_stop_after(folder, args, clock):
    """card stop-after: plan that the server stops itself once this job has ended and the card is empty."""
    if not folder.conf.get("SHUTDOWN"):
        raise CardError("card: card.conf has no SHUTDOWN: add a line SHUTDOWN=THE COMMAND THAT STOPS THE SERVER "
                        "(such as shutdown -h +10)", 121)
    now = clock.now()
    until = now + args.within
    if args.dry_run:
        job = planned_job(looking(folder, now), args.job)
        print(f"card: would stop the server after {label(job)} ends and the card is empty, until "
              f"{clock_time(until)}, with: {' '.join(shlex.quote(part) for part in folder.conf['SHUTDOWN'])}")
        return 0
    with folder.changing(now) as state:
        job = planned_job(state, args.job)
        state["stop_after"] = {"job": args.job, "who": args.who, "given": now, "until": until, "shutdown_at": None}
    print(f"card: the server will stop after {label(job)} ends and the card is empty, until {clock_time(until)}.")
    return 0


def command_cancel_stop(folder, args, clock):
    """card cancel-stop: end the planned server stop; if SHUTDOWN has already run, call it off."""
    with folder.changing(clock.now()) as state:
        plan = state.get("stop_after")
        if plan and args.who and plan["who"] != args.who:
            raise CardError(f"card: the planned server stop is {plan['who']}'s, not {args.who}'s: it was not "
                            "cancelled.", 121)
        if plan:
            end_plan(state, clock.now(), "cancelled")
    if not plan:
        print("card: no server stop is planned.")
        return 0
    if plan["shutdown_at"] is None:
        print(f"card: the planned server stop after job {plan['job']} is cancelled.")
        return 0
    if not folder.conf.get("SHUTDOWN_CANCEL"):
        raise CardError("card: the server's shutdown has already been asked for, and card.conf has no "
                        "SHUTDOWN_CANCEL: call it off on the server by hand (shutdown -c)", 126)
    code, _lines = run_setting(folder.conf["SHUTDOWN_CANCEL"], "SHUTDOWN_CANCEL")
    if code:
        raise CardError(f"card: SHUTDOWN_CANCEL failed (exit {code}): the server may still stop", 126)
    print(f"card: the planned server stop after job {plan['job']} is cancelled; the server's shutdown was called "
          "off (SHUTDOWN_CANCEL ran).")
    return 0


def plan_line(plan):
    """status's line about a planned server stop."""
    if plan["shutdown_at"] is None:
        return (f"Server stop: after job {plan['job']} ends and the card is empty, until "
                f"{clock_time(plan['until'])} ({plan['who']}).")
    return f"Server stop: asked of the server at {clock_time(plan['shutdown_at'])}, after job {plan['job']} ({plan['who']})."
