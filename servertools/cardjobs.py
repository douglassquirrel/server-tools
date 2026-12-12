"""card's jobs: `card run` from queue to end, and `card stop`, `stop-after` and `cancel-stop`."""
import os
import shlex
import signal
import subprocess
import threading

from servertools.cardbase import (
    KEPT,
    NAME_LONGEST,
    POLL,
    RUN_CODES,
    CardError,
    clock_time,
    format_duration,
    keep,
    run_setting,
    say,
    stop_signal,
    to_caller,
)
from servertools.cardload import start_used, stop_unused
from servertools.cardservices import check_services, get_services_list, services_part
from servertools.cardstate import (
    active_reservation,
    describe,
    end_of,
    end_plan,
    ending_line,
    label,
    looking,
    no_such_job,
    record_end,
    why_waiting,
)
from servertools.cardwindow import gives_way_to, job_size


def new_job(state, args, now):
    """A job for `card run`'s arguments, numbered next."""
    return {"id": state["next"], "who": args.who, "command": args.command, "limit": args.limit,
            "expect": getattr(args, "expect", None),
            "stoppable": args.stoppable, "added": now, "state": "waiting", "pid": os.getpid(),
            "started": None, "requeued": False, "name": args.name,
            "uses": dedupe(args.uses), "keeps": dedupe(args.keeps)}


def dedupe(names):
    """The names given, each once, in the order first given."""
    seen = []
    for name in names or []:
        if name not in seen:
            seen.append(name)
    return seen


def check_name(name):
    """A job's short name as given (Settled 47); a CardError if it is not 1 to 40 characters on one line."""
    if not name.strip() or len(name) > NAME_LONGEST or any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise CardError(f"card: --name: give the job a short name, 1 to {NAME_LONGEST} characters on one line, "
                        'such as "edit-video test"', 2)
    return name


def size_now(folder, job, state):
    """The job's size: its expected time, else its limit, plus the WAIT of each service it uses that is not loaded."""
    base = job.get("expect") if job.get("expect") is not None else job["limit"]
    if not job["uses"]:
        return base
    usable, _unusable, _error = get_services_list(folder)
    return job_size(base, job["uses"], {service["name"]: service["wait"] for service in usable},
                    state.get("loaded", {}))


def queue(folder, args, clock):
    """Put the job in the queue; with --no-wait, refuse instead if it cannot start now."""
    with folder.changing(clock.now()) as state:
        job = new_job(state, args, clock.now())
        job["size"] = size_now(folder, job, state)
        state["next"] += 1
        state["jobs"].append(job)
        reason = why_waiting(state, folder.conf, job, clock.now())
        if args.no_wait and reason:
            state["jobs"].remove(job)
            raise CardError(f"card: job {job['id']} cannot start now: {reason}. "
                            "It was not queued.", 121)
    return job


def wait_turn(folder, number, clock):
    """Wait until it is the job's turn, saying why it waits when that changes; mark it running."""
    said = None
    while True:
        with folder.changing(clock.now()) as state:
            job = next((other for other in state["jobs"] if other["id"] == number), None)
            if job is None:
                say(f"job {number} was taken off the queue by card stop before it started.")
                raise CardError("", RUN_CODES["stopped by card stop"])
            reason = why_waiting(state, folder.conf, job, clock.now())
            if reason is None:
                job["state"], job["started"] = "running", clock.now()
                return job
            if stop_signal():
                record_end(state, job, clock.now(), "card stopped", None)
        if stop_signal():
            raise CardError(f"card: job {number} was taken off the queue before it started, "
                            f"as card itself was stopped ({stop_signal()}).", 124)
        if reason != said:
            say(f"job {number} waits: {reason}.")
            said = reason
        clock.sleep(POLL)


def exit_code(code):
    """A child's return code as a shell gives it: 128 and the signal for one killed by a signal."""
    return 128 - code if code < 0 else code


def signal_group(child, signal_number):
    """Send the signal to the child's process group, which card made; gone already is fine."""
    try:
        os.killpg(child.pid, signal_number)
    except (ProcessLookupError, PermissionError):
        pass


def stop(child, number, grace, clock):
    """Ask the job to stop (SIGTERM), kill it (SIGKILL) if it has not after grace; its exit code."""
    signal_group(child, signal.SIGTERM)
    asked = clock.now()
    while clock.now() - asked < grace:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return exit_code(code)
    signal_group(child, signal.SIGKILL)
    say(f"job {number} did not stop within {format_duration(grace)} of being asked, "
        "so it was killed.")
    return exit_code(child.wait())


def command_run(folder, args, clock):
    """card run: queue the job, wait its turn, run it, record its end."""
    check_services(folder, dedupe(args.uses), dedupe(args.keeps))
    if args.dry_run:
        state = looking(folder, clock.now())
        job = new_job(state, args, clock.now())
        job["size"] = size_now(folder, job, state)
        state["jobs"].append(job)
        reason = why_waiting(state, folder.conf, job, clock.now())
        stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
        expect_part = f", expected {format_duration(job['expect'])}" if job.get("expect") is not None else ""
        part = services_part(job)
        tail = f"; {part}" if part else ""
        print(f"card: would queue job {job['id']} for {job['who']}: {describe(job)} "
              f"(limit {format_duration(job['limit'])}{expect_part}, {stopping}{tail}); "
              + (f"it would wait: {reason}." if reason else "nothing ahead of it."))
        return 0
    job = queue(folder, args, clock)
    with folder.open_output(job["id"]) as kept:
        KEPT["file"] = kept
        try:
            return run_queued(folder, job, clock)
        finally:
            with KEPT["lock"]:
                KEPT["file"] = None


def set_job_start(folder, job, clock):
    """Set the job's start time to now in the given dict and in the state."""
    now = clock.now()
    job["started"] = now
    with folder.changing(now) as state:
        for other in state["jobs"]:
            if other["id"] == job["id"]:
                other["started"] = now
                break


def empty_card(folder, job, clock):
    """Stop unused services and start used ones before the job runs. Raise CardError(130) on failure, recording end."""
    try:
        stop_unused(folder, job, clock)
        start_used(folder, job, clock)
    except CardError:
        with folder.changing(clock.now()) as state:
            record_end(state, job, clock.now(), "ended", 130)
        raise
    set_job_start(folder, job, clock)


def run_queued(folder, job, clock):
    """card run, once its job is queued: wait its turn, run it, record its end; run's exit code."""
    number = job["id"]
    say(f"{label(job)} is queued.")
    if not job["stoppable"]:
        say(f"job {number} cannot be stopped: a reservation will wait for it to end, "
            f"at most {format_duration(job['limit'])}.")
    while True:
        job = wait_turn(folder, number, clock)
        empty_card(folder, job, clock)
        say(f"job {number} starts: {describe(job)}")
        child = start(folder, job, clock)
        outcome, code = watch(folder, job, child, clock)
        end_leftovers(child, number, folder.conf["GRACE"], clock)
        finish_copying(child)
        if outcome == "gave way":
            put_back(folder, number, clock, requeued=False)
            say(f"job {number} is stopped for job {job['gave_way_to']}, a short job, outside the long-jobs window; "
                "it will start again when no short job waits.")
            continue
        if outcome != "reserved":
            break
        reservation = put_back(folder, number, clock)
        say(f"job {number} is stopped for {reservation['who']}'s reservation until "
            f"{clock_time(reservation['until'])}; it will start again after it.")
    with folder.changing(clock.now()) as state:
        record_end(state, job, clock.now(), outcome, code)
    if outcome == "stopped at limit":
        say(f"job {number} was stopped at its limit of {format_duration(job['limit'])}.")
    elif outcome == "card stopped":
        say(f"job {number} was stopped and taken off the queue, as card itself was stopped "
            f"({stop_signal()}).")
    elif outcome == "stopped by card stop":
        say(f"job {number} was stopped by card stop.")
    else:
        say(f"job {number} ended with exit {code} after "
            f"{format_duration(clock.now() - job['started'])}.")
        return code
    return RUN_CODES[outcome]


def start(folder, job, clock):
    """The job's command, started in a process group of its own, its output copied to card's own
    and kept; exit 123 if it cannot start."""
    try:
        child = subprocess.Popen(job["command"], start_new_session=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
    except OSError as error:
        with folder.changing(clock.now()) as state:
            record_end(state, job, clock.now(), "could not start", None)
        reason = "no such program" if isinstance(error, FileNotFoundError) else error.strerror
        say(f"job {job['id']} could not start '{job['command'][0]}': {reason}. Check the "
            "command's name and path.")
        raise CardError("", 123) from None
    child.copiers = [threading.Thread(target=copy_output, args=(pipe, fd), daemon=True)
                     for pipe, fd in ((child.stdout, 1), (child.stderr, 2))]
    for copier in child.copiers:
        copier.start()
    return child


def copy_output(pipe, fd):
    """Copy one of the job's outputs, as it comes, to the kept output and to card's own fd."""
    with pipe:
        for data in iter(lambda: os.read(pipe.fileno(), 65536), b""):
            keep(data)
            to_caller(fd, data)


def finish_copying(child, seconds=10):
    """Let the copying catch up once the job has ended; a process the job left behind holding its
    output open is not waited for longer than seconds."""
    for copier in child.copiers:
        copier.join(seconds)


def group_alive(pid):
    """Whether any process is in the group led by pid, ignoring zombies."""
    try:
        done = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "pgid=", "-o", "stat="],
                              capture_output=True, text=True, check=False)
    except OSError:
        return False
    if done.returncode != 0:
        return False
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and int(parts[1]) == pid and not parts[2].startswith("Z"):
            return True
    return False


def end_leftovers(child, number, grace, clock):
    """End any processes left in the job's group; say so if there were any."""
    if not group_alive(child.pid):
        return
    signal_group(child, signal.SIGTERM)
    asked = clock.now()
    while clock.now() - asked < grace:
        if not group_alive(child.pid):
            break
        clock.sleep(POLL)
    else:
        if group_alive(child.pid):
            signal_group(child, signal.SIGKILL)
    say(f"job {number} left processes running in its process group; card ended them.")


def watch(folder, job, child, clock):
    """Wait for the job to end, stopping it at its limit, for card stop or for a reservation;
    (outcome, code)."""
    grace = folder.conf["GRACE"]
    while True:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return "ended", exit_code(code)
        if stop_signal():
            return "card stopped", stop(child, job["id"], grace, clock)
        if clock.now() - job["started"] >= job["limit"]:
            return "stopped at limit", stop(child, job["id"], grace, clock)
        state = folder.load()
        if any(other["id"] == job["id"] and other.get("stop") for other in state["jobs"]):
            return "stopped by card stop", stop(child, job["id"], grace, clock)
        reservation = active_reservation(state, clock.now())
        if job["stoppable"] and reservation and reservation["who"] != job["who"] and reservation.get("until") is not None:
            return "reserved", stop(child, job["id"], grace, clock)
        job["gave_way_to"] = gives_way_to(state, folder.conf, job, clock.now())
        if job["gave_way_to"] is not None:
            return "gave way", stop(child, job["id"], grace, clock)


def put_back(folder, number, clock, requeued=True):
    """Put a stopped job back in the queue: at its head after a reservation (the reservation is returned), or among
    the long jobs after giving way to a short one by day."""
    with folder.changing(clock.now()) as state:
        job = next(other for other in state["jobs"] if other["id"] == number)
        job["state"], job["started"], job["requeued"] = "waiting", None, requeued
        return active_reservation(state, clock.now())


def command_stop(folder, args, clock):
    """card stop: take a waiting job off the queue, or have its card run stop a running one."""
    with folder.changing(clock.now()) as state:
        job = next((other for other in state["jobs"] if other["id"] == args.job), None)
        if job is None and end_of(state, args.job):
            raise CardError(f"card: job {args.job} has already ended: nothing to stop. "
                            f"{ending_line(end_of(state, args.job))}", 125)
        if job is None:
            raise no_such_job(args.job)
        if args.who and job["who"] != args.who:
            raise CardError(f"card: job {args.job} is {job['who']}'s, not {args.who}'s: it was not "
                            "stopped.", 121)
        if job["state"] == "waiting":
            record_end(state, job, clock.now(), "stopped by card stop", None)
        else:
            job["stop"] = True
    if job["state"] == "running":
        say(f"{label(job)} is being stopped.")
    while True:
        entry = end_of(looking(folder, clock.now()), args.job)
        if entry:
            print(ending_line(entry))
            return 0
        clock.sleep(POLL)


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
