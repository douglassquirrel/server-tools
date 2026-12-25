"""card's planned server stop: `card stop-after` and `cancel-stop`, the helper that looks for the stop while it is planned, and card status's line about the plan."""
import os
import shlex
import subprocess
import sys
from pathlib import Path

from servertools.cardbase import (
    CardError,
    clock_time,
    format_name_list,
    is_alive,
    run_setting,
    stop_signal,
)
from servertools.cardstate import end_of, end_plan, label, looking, no_such_job

CARD = Path(__file__).resolve().parents[1] / "card"
LOOK_EVERY = 60          # seconds


def start_helper(path, until, every=LOOK_EVERY):
    """Start the helper that looks for a planned stop until its plan is over; its process number. card looks for the stop at each change to its state, but a reservation that runs out by the clock, or a job whose own card
    was killed, changes nothing, and the rented server would run on. It has a session of its own, so no closed window or ended ssh ends it."""
    words = [sys.executable, str(CARD), "--dir", str(Path(path).resolve()), "look-for-stop", "--until", str(until), "--every", str(every)]
    return subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, cwd="/").pid


def command_look_for_stop(folder, args, clock):
    """card look-for-stop: the helper itself. Every change to card's state looks whether the stop is due, so an empty one does."""
    while clock.now() <= args.until and not stop_signal():
        clock.sleep(args.every)
        try:
            with folder.changing(clock.now()) as state:
                plan = state.get("stop_after")
        except CardError:                # it cannot be read just now: at the next look, perhaps
            continue
        if not plan or plan["shutdown_at"] is not None or plan.get("looker") != os.getpid():
            break
    return 0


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
        try:
            helper = start_helper(folder.path, until)
        except OSError as error:
            raise CardError(f"card: the helper that looks for the stop could not be started ({error.strerror}): no stop is planned", 126) from None
        state["stop_after"] = {"job": args.job, "who": args.who, "given": now, "until": until, "shutdown_at": None, "looker": helper}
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


def plan_line(plan, holds=()):
    """status's line about a planned server stop, with the holds that stand: they keep the server up."""
    if plan["shutdown_at"] is None:
        named = [f"hold {hold['id']} ({hold['who']}, until {clock_time(hold['until'])})" for hold in holds]
        waits = f" It waits for the end of {format_name_list(named)} too." if named else ""
        gone = "" if plan.get("looker") and is_alive(plan["looker"]) else (
            " Its helper is gone, so it comes only when somebody uses card after that: card cancel-stop, then plan it again.")
        return (f"Server stop: after job {plan['job']} ends and the card is empty, until "
                f"{clock_time(plan['until'])} ({plan['who']}).{waits}{gone}")
    return f"Server stop: asked of the server at {clock_time(plan['shutdown_at'])}, after job {plan['job']} ({plan['who']})."
