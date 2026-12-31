"""card's jobs: `card run` from queue to end, and `card stop` (`stop-after` and `cancel-stop` are in cardstopafter.py)."""
import contextlib
import os
import pwd
import signal
import subprocess
import threading
import time

from servertools import (
    cardclear,
    cardleft,
    cardshare,
    cardstate,
    cardtoclear,
    cardworkdisk,
    typed,
)
from servertools.cardbase import (
    KEPT,
    NAME_LONGEST,
    POLL,
    RUN_CODES,
    CardError,
    clock_time,
    format_duration,
    keep,
    say,
    stop_signal,
    to_caller,
)
from servertools.cardgone import forget_gone_services, forget_silent_services
from servertools.cardidle import gives_card_to
from servertools.cardjoin import join
from servertools.cardleft import ends_after_kill, group_alive
from servertools.cardload import GaveWay, running_user, start_used, stop_unused
from servertools.cardloaded import answering, note_start, note_waiting
from servertools.cardservices import (
    check_services,
    get_services_list,
    services_part,
    share_most,
)
from servertools.cardstate import (
    active_reservation,
    describe,
    end_of,
    ending_line,
    label,
    looking,
    no_such_job,
    note_use,
    record_end,
    why_waiting,
)
from servertools.cardstopping import being_stopped
from servertools.cardwindow import gives_way_to, job_size


def new_job(state, args, now):
    """A job for `card run`'s arguments, numbered next."""
    _, user = running_user()
    return {"id": state["next"], "who": args.who, "user": user, "command": args.command, "limit": args.limit,
            "expect": getattr(args, "expect", None),
            "stoppable": args.stoppable, "added": now, "state": "waiting", "pid": os.getpid(),
            "boot": cardstate.boot_id(), "began": cardleft.began(os.getpid()),
            "started": None, "requeued": False, "name": args.name,
            "uses": dedupe(args.uses), "keeps": dedupe(args.keeps),
            "no_output": bool(getattr(args, "no_output", False)),
            **({"no_wait": True} if getattr(args, "no_wait", False) else {}),
            **({"shares": args.shares, "share_most": args.share_most} if getattr(args, "shares", None) else {}),
            **({"idle_check": args.idle_check} if getattr(args, "idle_check", None) else {}),
            **({"give_way": args.give_way} if getattr(args, "give_way", None) else {}),
            **({"free_after": True} if getattr(args, "free_after", False) else {})}


def queue_owner(path):
    """The owner of the folder `path` as `(uid, name)`."""
    uid = os.stat(path).st_uid
    try:
        name = pwd.getpwuid(uid).pw_name
    except KeyError:
        name = None
    return uid, name


def refuse_root_run(where):
    """Refuse if root calls `card run` against a queue, the folder `where`, owned by another user."""
    if os.geteuid() != 0:
        return
    uid, name = queue_owner(where)
    if uid == 0:
        return
    who = name if name is not None else f"user {uid}"
    target = name if name is not None else f"#{uid}"
    mac = name if name is not None else str(uid)
    msg_part1 = f"card: card was started by root, but the queue in {where} belongs to {who}: "
    msg_part2 = f"a job started by root runs as root and leaves root's files in {who}'s folders. "
    msg_part3 = f"Run card as {who}: {typed.card_as(target, where, 'run')} ... "
    msg_part4 = f"(from the Mac: server-card --run-as {mac} run ...). Nothing was queued."
    raise CardError(msg_part1 + msg_part2 + msg_part3 + msg_part4, 134)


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
    """The job's size: its expected time, else its limit, plus, for each service it uses that is not loaded, its last
    start's measured time, else its WAIT."""
    base = job.get("expect") if job.get("expect") is not None else job["limit"]
    if not job["uses"]:
        return base
    usable, _unusable, _error = get_services_list(folder)
    starts = state.get("starts", {})
    waits = {service["name"]: starts.get(service["name"], service["wait"]) for service in usable}
    return job_size(base, job["uses"], waits, answering(state))


def _dry_run_words(job, reason, running):
    """The words a dry run prints about the job's properties and waiting status, with these jobs running."""
    stopping = "can be stopped" if job["stoppable"] else "cannot be stopped"
    expect_part = f", expected {format_duration(job['expect'])}" if job.get("expect") is not None else ""
    give_way_part = ""
    if job.get("give_way"):
        give_way_part = f", gives way for {format_duration(job['give_way'])}"
    part = services_part(job)
    tail = f"{f', {cardtoclear.AFTER_IT}' if job.get('free_after') else ''}{f'; {part}' if part else ''}"
    if reason:
        wait_text = f"it would wait: {reason}."
    else:
        wait_text = f"it would start beside {cardshare.job_numbers(running)}." if running else "nothing ahead of it."
    return (f"(limit {format_duration(job['limit'])}{expect_part}, {stopping}{give_way_part}{tail}); " + wait_text)


def check_work_disk(folder):
    """Refuse the job if WORK_DISK is set but not mounted."""
    place = folder.conf.get("WORK_DISK")
    if place and not cardworkdisk.work_disk_mounted(place):
        raise CardError(cardworkdisk.refusal(place), 130)


def refuse_while_stopping(folder, state):
    """Refuse a job once the server's stop has been asked for: it would be cut off some minutes after its start."""
    stopping = being_stopped(folder, state)
    if stopping:
        raise CardError(f"card: {stopping}. The job was not queued.", 121)


def queue(folder, args, clock):
    """Put the job in the queue; with --no-wait, refuse instead if it cannot start now."""
    check_work_disk(folder)
    with folder.changing(clock.now()) as state:
        refuse_while_stopping(folder, state)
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


def _started(state, conf, job, now):
    """It is the job's turn: it runs from now, and a job it goes before keeps that; the job."""
    note_start(state, conf, job, now)
    job["state"], job["started"], job["taken"] = "running", now, now
    if job.get("shares"):
        job["preparing"] = True
    return job


def _taken_off(state, number):
    """Say that somebody's `card stop` took the waiting job off the queue; the error that ends its card."""
    ran = (end_of(state, number) or {}).get("ran")
    say(f"job {number} was taken off the queue by card stop {'while it waited to run again' if ran else 'before it started'}.")
    return CardError("", RUN_CODES["stopped by card stop"])


def wait_turn(folder, number, clock):
    """Wait until it is the job's turn, saying why it waits when that changes; mark it running."""
    said = None
    while True:
        with folder.changing(clock.now()) as state:
            cardleft.see_to_ends(state, folder.conf["GRACE"], clock.steady())
            job = next((other for other in state["jobs"] if other["id"] == number), None)
            if job is None:
                raise _taken_off(state, number)
            reason = why_waiting(state, folder.conf, job, clock.now())
            if reason is None:
                return _started(state, folder.conf, job, clock.now())
            note_waiting(state, folder.conf, job, clock.now())
            clears = not stop_signal() and cardclear.take(state)
            if stop_signal():
                record_end(state, job, clock.now(), "card stopped", None)
        if stop_signal():
            had_run = bool(job.get("ran"))
            msg = _wait_turn_stop_message(number, had_run, stop_signal())
            raise CardError(msg, 124)
        if clears:
            cardclear.before(folder, number, clock)
            continue
        if reason != said:
            say(f"job {number} waits: {reason}.")
            said = reason
        clock.sleep(POLL)


def _wait_turn_stop_message(number, had_run, signal_name):
    """The message for a job taken off while waiting."""
    if had_run:
        phrase = "while it waited to run again"
    else:
        phrase = "before it started"
    return f"card: job {number} was taken off the queue {phrase}, as card itself was stopped ({signal_name})."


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
    asked = clock.steady()
    while clock.steady() - asked < grace:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return exit_code(code)
    signal_group(child, signal.SIGKILL)
    say(f"job {number} did not stop within {format_duration(grace)} of being asked, "
        "so it was killed.")
    return exit_code(child.wait())


def command_run(folder, args, clock):
    """card run: queue the job, wait its turn, run it, record its end."""
    check_services(folder, dedupe(args.uses), dedupe(args.keeps), "shares" if args.shares else "uses")
    if args.free_after and "SERVICES" not in folder.conf:
        raise CardError("card: --free-after: card.conf has no SERVICES folder, so card knows no service and could clear nothing after the job: add a SERVICES line. The job was not queued.", 121)
    if args.shares:
        args.share_most = share_most(folder, args.shares)
    if args.dry_run:
        state = looking(folder, clock.now())
        refuse_while_stopping(folder, state)
        job = new_job(state, args, clock.now())
        job["size"] = size_now(folder, job, state)
        state["jobs"].append(job)
        reason = why_waiting(state, folder.conf, job, clock.now())
        words = _dry_run_words(job, reason, cardshare.running_jobs(state))
        print(f"card: would queue job {job['id']} for {job['who']}: {describe(job)} {words}")
        return 0
    refuse_root_run(folder.path)
    job = queue(folder, args, clock)
    with folder.open_output(job["id"]) as kept:
        KEPT["file"] = kept
        try:
            return run_queued(folder, job, clock)
        finally:
            with KEPT["lock"]:
                KEPT["file"] = None


def set_job_start(folder, job, clock):
    """Set the job's start time to now in the given dict and in the state, where it is no longer getting ready."""
    now = clock.now()
    job["started"] = now
    with folder.changing(now) as state:
        for other in state["jobs"]:
            if other["id"] == job["id"]:
                other["started"] = now
                other.pop("preparing", None)
                break
        cardtoclear.leave(state, job, label(job), now, cardstate.this_boot())


def empty_card(folder, job, clock):
    """Stop unused services and start used ones before the job runs, but for one that joins others. Raise CardError(130) on failure, recording end."""
    try:
        if not join(folder, job, clock):
            stop_unused(folder, job, clock)
            start_used(folder, job, clock)
    except CardError:
        with folder.changing(clock.now()) as state:
            record_end(state, job, clock.now(), "ended", 130)
        raise
    set_job_start(folder, job, clock)


def gave_way(folder, number, to, clock, ran):
    """Put back a job that gave way to short job `to`, by day, and say so."""
    put_back(folder, number, clock, requeued=False, ran=ran)
    say(f"job {number} is stopped for job {to}, a short job, outside the long-jobs window; it will start again when "
        "no short job waits.")


def card_ready(folder, job, clock):
    """empty_card; False when the job gave way while a service it uses was starting (Settled 97): then put back."""
    try:
        empty_card(folder, job, clock)
    except GaveWay as giving:
        gave_way(folder, job["id"], giving.to, clock, ran=False)
        return False
    return True


@contextlib.contextmanager
def its_code_stands(folder, number):
    """For what is noted once a job has ended: a note that cannot be written is said, and no more. card would else end as for a job that it refused (120, 131), and its caller would throw away what the job made."""
    try:
        yield
    except CardError as error:
        say(f"job {number} has ended, and not all of that could be noted: {error.message.removeprefix('card: ')}")
    except OSError as error:
        say(f"job {number} has ended, and that may not be noted: the queue in {folder.path} cannot be written ({error.strerror}): look at that disk before the next job")


def run_queued(folder, job, clock):
    """card run, once its job is queued: wait its turn, run it, record its end; run's exit code."""
    number = job["id"]
    say(f"{label(job)} is queued.")
    if not job["stoppable"]:
        say(f"job {number} cannot be stopped: a reservation will wait for it to end, "
            f"at most {format_duration(job['limit'])}.")
    forget_silent_services(folder, job, clock)
    while True:
        job = wait_turn(folder, number, clock)
        try:
            check_work_disk(folder)
        except CardError:
            with folder.changing(clock.now()) as state:
                record_end(state, job, clock.now(), "could not start", None)
            raise
        if not card_ready(folder, job, clock):
            continue
        say(f"job {number} starts: {describe(job)}")
        child = start(folder, job, clock)
        try:
            _note_group(folder, job, child, clock)
            outcome, code = watch(folder, job, child, clock)
        except BaseException:            # a fault of our own: nobody would keep the job's limit any more, and the next job would start beside it
            stop(child, number, folder.conf["GRACE"], clock)
            raise
        end_leftovers(child, number, folder.conf["GRACE"], clock)
        finish_copying(child)
        with its_code_stands(folder, number):
            cardclear.after(folder, job, clock)          # while the job has the card still
        if outcome == "gave way":
            gave_way(folder, number, job["gave_way_to"], clock, ran=True)
            continue
        if outcome != "reserved":
            break
        reservation = put_back(folder, number, clock)
        say(f"job {number} is stopped for {reservation['who']}'s reservation until "
            f"{clock_time(reservation['until'])}; it will start again after it.")
    with its_code_stands(folder, number):
        forget_gone_services(folder, job, clock)
    ended = clock.now()                  # before the state is changed: a planned server stop may be asked for with that, and take a minute
    with its_code_stands(folder, number), folder.changing(ended) as state:
        record_end(state, job, ended, outcome, code)
    if outcome == "stopped at limit":
        say(f"job {number} was stopped at its limit of {format_duration(job['limit'])}.")
    elif outcome == "card stopped":
        say(f"job {number} was stopped and taken off the queue, as card itself was stopped "
            f"({stop_signal()}).")
    elif outcome == "stopped by card stop":
        say(f"job {number} was stopped by card stop.")
    elif outcome == "stopped, idle":
        say(f"job {number} was idle and job {job['idle_for']} waits: it was stopped, and is not put back.")
    else:
        say(f"job {number} ended with exit {code} after "
            f"{format_duration(ended - job['started'])}.")
        return code
    return RUN_CODES[outcome]


def _note_group(folder, job, child, clock):
    """So that the job counts as running while its command does, should this card be killed outright. It is noted after the command has started, as it has no number before: a kill in between is not covered."""
    try:
        with folder.changing(clock.now()) as state:
            for other in state["jobs"]:
                if other["id"] == job["id"]:
                    cardleft.note(other, child.pid, clock.steady())
    except (CardError, OSError) as error:
        why = error.message.removeprefix("card: ") if isinstance(error, CardError) else error.strerror
        say(f"job {job['id']} goes on; that it runs could not be noted ({why}): should its card process be killed, the next job would start beside it")



def start(folder, job, clock):
    """The job's command, started in a process group of its own, its output copied to card's own
    and kept; exit 123 if it cannot start."""
    try:
        if job.get("no_output"):
            child = subprocess.Popen(job["command"], start_new_session=True, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            child.copiers = []
        else:
            child = start_with_pipes(job)
    except OSError as error:
        with folder.changing(clock.now()) as state:
            cardtoclear.drop(state, job["id"])
            record_end(state, job, clock.now(), "could not start", None)
        reason = "no such program" if isinstance(error, FileNotFoundError) else error.strerror
        say(f"job {job['id']} could not start '{job['command'][0]}': {reason}. Check the "
            "command's name and path.")
        raise CardError("", 123) from None
    return child


def start_with_pipes(job):
    """Start the job with pipes and copier threads."""
    child = subprocess.Popen(job["command"], start_new_session=True, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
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


def end_leftovers(child, number, grace, clock):
    """End any processes left in the job's group; say so if there were any."""
    if not group_alive(child.pid):
        return
    signal_group(child, signal.SIGTERM)
    asked = clock.steady()
    while clock.steady() - asked < grace:
        if not group_alive(child.pid):
            break
        clock.sleep(POLL)
    else:
        signal_group(child, signal.SIGKILL)
        if not ends_after_kill(child.pid):
            say(f"job {number} left processes running in its process group, and they run on after a kill (kill -9): they may keep the card's memory. Their group is {child.pid}: ps -eo pid,pgid,stat,args shows them, and nvidia-smi what they hold.")
            return
    say(f"job {number} left processes running in its process group; card ended them.")


def watch(folder, job, child, clock):
    """Wait for the job to end, stopping it at its limit, for card stop, for a reservation, for a short job by day, or,
    idle, for any job that waits; (outcome, code). A look at the queue that fails tells nothing new: it is said once, and the next second looks again, while the limit and a stop of card itself are kept without it."""
    grace, begun, told = folder.conf["GRACE"], clock.steady(), False
    while True:
        code = clock.wait_for(child, POLL)
        if code is not None:
            return "ended", exit_code(code)
        if stop_signal():
            return "card stopped", stop(child, job["id"], grace, clock)
        if clock.steady() - begun >= job["limit"]:
            return "stopped at limit", stop(child, job["id"], grace, clock)
        try:
            outcome, told = _asked_to_end(folder, job, clock), False
        except (CardError, OSError) as error:
            if not told:
                why = error.message.removeprefix("card: ") if isinstance(error, CardError) else error.strerror
                say(f"job {job['id']} goes on, with its limit, though the queue cannot be looked at just now ({why})")
            outcome, told = None, True
        if outcome:
            return outcome, stop(child, job["id"], grace, clock)


def _asked_to_end(folder, job, clock):
    """How the running job is to end by what the queue says now; None if it goes on. For whom it gives way or was idle is kept in the job."""
    state = folder.load()
    if any(other["id"] == job["id"] and other.get("stop") for other in state["jobs"]):
        return "stopped by card stop"
    reservation = active_reservation(state, clock.now())
    if job["stoppable"] and reservation and reservation["who"] != job["who"] and reservation.get("until") is not None:
        return "reserved"
    job["gave_way_to"] = gives_way_to(state, folder.conf, job, clock.now())
    if job["gave_way_to"] is not None:
        return "gave way"
    job["idle_for"] = gives_card_to(folder, state, job, clock)
    return None if job["idle_for"] is None else "stopped, idle"


def put_back(folder, number, clock, requeued=True, ran=True):
    """Put a stopped job back in the queue: at its head after a reservation (the reservation is returned), or among
    the long jobs after giving way to a short one by day. Logs any time it had run."""
    now = clock.now()
    with folder.changing(now) as state:
        job = next(other for other in state["jobs"] if other["id"] == number)
        if job["started"] is not None:
            note_use(state, cardstate.job_use(job, now))
        job["state"], job["started"], job["requeued"] = "waiting", None, requeued
        job.pop("preparing", None)
        job.pop("group", None)
        if ran:
            job["ran"] = True
        return active_reservation(state, now)


def ask_stop(folder, number, now, who=None, steady=None):
    """Take a waiting job off the queue, or have its card run stop a running one, or ask it itself where its card was killed, without waiting for its end; the job. A CardError if there is no such job, or it is not who's, or this account may not end it."""
    with folder.changing(now) as state:
        job = next((other for other in state["jobs"] if other["id"] == number), None)
        if job is None and end_of(state, number):
            raise CardError(f"card: job {number} has already ended: nothing to stop. "
                            f"{ending_line(end_of(state, number))}", 125)
        if job is None:
            raise no_such_job(folder, number)
        if who and job["who"] != who:
            raise CardError(f"card: job {number} is {job['who']}'s, not {who}'s: it was not "
                            "stopped.", 121)
        if job["state"] == "waiting":
            record_end(state, job, now, "stopped by card stop", None)
        else:
            if job.get("card_gone") and "asked" not in job:
                cardleft.ask_to_end(job, time.monotonic() if steady is None else steady, "stopped by card stop")
            job["stop"] = True
    return job


def command_stop(folder, args, clock):
    """card stop: take a waiting job off the queue, or have its card run stop a running one, and wait for its end."""
    job = ask_stop(folder, args.job, clock.now(), args.who, clock.steady())
    if job["state"] == "running":
        say(f"{label(job)} is being stopped.")
    left = False
    while True:
        state = looking(folder, clock.now())
        left = left or any(other["id"] == args.job and other.get("card_gone") for other in state["jobs"])
        if left:                         # nobody else ends it, or notes its end
            with folder.changing(clock.now()) as state:
                cardleft.see_to_ends(state, folder.conf["GRACE"], clock.steady())
        entry = end_of(state, args.job)
        if entry:
            print(ending_line(entry))
            return 0
        clock.sleep(POLL)
