"""card's planned server stop: `card stop-after` and `cancel-stop`, the helper that looks for the stop while it is planned, and card status's line about the plan, or about one that is over with nobody told."""
import os
import shlex
import subprocess
import sys
from pathlib import Path

from servertools import cardleft, cardstate, serverjobruns, typed
from servertools.cardbase import (
    CardError,
    clock_time,
    day_time,
    is_alive,
    say,
    stop_signal,
)
from servertools.cardhold import standing
from servertools.cardload import running_user, user_runtime_dir
from servertools.cardowner import SETTLED
from servertools.cardstate import (
    CANCELLED,
    COMES_WITHIN,
    FAILED,
    LAPSED,
    NOT_COME,
    Folder,
    active_reservation,
    being_asked,
    closing_was_cut_off,
    drive_is_closing,
    end_of,
    end_plan,
    helper_lives,
    label,
    looking,
    no_such_job,
    stop_is_due,
)
from servertools.cardstopcommand import run_stop_command
from servertools.cardstopwaits import waits_for

CARD = Path(__file__).resolve().parents[1] / "card"
LOOK_EVERY = 60          # seconds
SOON = 5                 # seconds
REFUSED_WITHIN = 2       # seconds in which systemd-run has ended if it may not make a scope
MAY_STILL_STOP = 138     # the exit of a cancel-stop that took the plan away, and could not call off a stop that may have been asked for


def systemd_runs():
    """Whether systemd is this machine's first process."""
    return Path("/run/systemd/system").is_dir()


def own_scope(conf):
    """The words in front of the helper's command that give it a systemd scope of its own, as SCOPE in card.conf does for a service; none where the machine or the account cannot. In a scope it outlives a server-job in which the
    stop was planned: systemd ends every process of a job's unit, one with a session of its own too."""
    uid = running_user()[0]
    scope = ["--scope", "--quiet", "--collect", "--"]
    if not systemd_runs():
        return []
    if uid == 0:
        return ["systemd-run", *scope]
    return ["env", f"XDG_RUNTIME_DIR={user_runtime_dir(uid)}", "systemd-run", "--user", *scope] if conf.get("SCOPE") == "user" else []


def _start(words):
    return subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, cwd="/")


def start_helper(path, until, every=LOOK_EVERY):
    """Start the helper that looks for a planned stop until its plan is over; its process number, which systemd-run hands on to it. card looks for the stop at each change to its state, but a reservation that runs out by the
    clock, or a job whose own card was killed, changes nothing, and the rented server would run on. It has a session of its own, so no closed window or ended ssh ends it."""
    words = [sys.executable, str(CARD), "--dir", str(Path(path).resolve()), "look-for-stop", "--until", str(until), "--every", str(every)]
    scope = own_scope(Folder(path).conf)
    if scope:
        try:
            helper = _start(scope + words)
            helper.wait(REFUSED_WITHIN)
        except subprocess.TimeoutExpired:
            return helper.pid
        except OSError:                  # no systemd-run here
            pass
        unit = ends_with_unit()
        if _is_a_run(unit):
            raise CardError(f"{_not_from_inside(unit)}, as systemd did not give it a scope of its own. Plan it from outside that run", 121)
    return _start(words).pid


def command_look_for_stop(folder, args, clock):
    """card look-for-stop: the helper itself. It reads, and changes card's state only when the stop is due (every change looks whether it is, so an empty one does), or to see to the limit of a job whose card was killed. A fault that passes, a full disk say, does not end it.
    A stop that it asked for and could not write down it writes as soon as it can: until then nobody else knows that the server goes down."""
    folder.helps = True
    while clock.now() <= (folder.stop_asked[1] + COMES_WITHIN if folder.stop_asked else args.until):
        _wait(clock, SOON if folder.stop_asked else args.every)
        if stop_signal():
            break
        try:
            state = looking(folder, clock.now())
            if folder.stop_asked or (_is_mine(state) and (stop_is_due(state, clock.now()) or cardleft.any_left(state))):
                with folder.changing(clock.now()) as state:
                    cardleft.see_to_ends(state, folder.conf["GRACE"], clock.steady())
        except (CardError, OSError):     # it cannot be read or written just now: at the next look, perhaps
            continue
        if not _is_mine(state):
            break
    return 0


def _wait(clock, seconds):
    """Wait, in short sleeps: Python sleeps on after a signal, and a restart of the machine would wait for this helper. The sleeps are counted, not the clock on the wall: set back by hours, it would have the helper sleep for those hours."""
    left = seconds
    while left > 0 and not stop_signal():
        clock.sleep(min(SOON, left))
        left -= SOON


def _is_mine(state):
    """Whether the plan in this state is the one that this helper looks for, and its stop has yet to be asked for."""
    plan = state.get("stop_after")
    return bool(plan) and plan["shutdown_at"] is None and plan.get("looker") == os.getpid()


def planned_job(folder, state, number):
    """The job a server stop may be planned after: waiting or running; else a refusal."""
    plan = state.get("stop_after")
    if plan:
        raise CardError(f"card: a server stop is already planned, after job {plan['job']} ({plan['who']}): cancel it "
                        f"first: {typed.card(folder.path, 'cancel-stop')}", 121)
    job = next((other for other in state["jobs"] if other["id"] == number), None)
    if job is None and end_of(state, number):
        raise CardError(f"card: job {number} has already ended: name a job that waits or runs", 121)
    if job is None:
        raise no_such_job(folder, number)
    return job


def command_stop_after(folder, args, clock):
    """card stop-after: plan that the server stops itself once this job has ended and the card is empty."""
    if not folder.conf.get("SHUTDOWN"):
        raise CardError("card: card.conf has no SHUTDOWN: add a line SHUTDOWN=THE COMMAND THAT STOPS THE SERVER "
                        "(such as shutdown -h +10)", 121)
    how = _whom_it_runs_as() + _how_long_it_looks(folder)
    now = clock.now()
    until = now + args.within
    if args.dry_run:
        state = looking(folder, now)
        job, more = planned_job(folder, state, args.job), _what_stands(state, now, until) + how
        print(f"card: would stop the server after {label(job)} ends and the card is empty, until "
              f"{clock_time(until)}, with: {' '.join(shlex.quote(part) for part in folder.conf['SHUTDOWN'])}{more}")
        return 0
    with folder.changing(now) as state:
        job, more = planned_job(folder, state, args.job), _what_stands(state, now, until) + how
        try:
            helper = start_helper(folder.path, until)
        except OSError as error:
            raise CardError(f"card: the helper that looks for the stop could not be started ({error.strerror}): no stop is planned", 126) from None
        state["stop_after"] = {"job": args.job, "who": args.who, "given": now, "until": until, "shutdown_at": None, "looker": helper, "boot": cardstate.boot_id()}
        state["stop_over"] = None        # what status told of the plan before
    print(f"card: the server will stop after {label(job)} ends and the card is empty, until {clock_time(until)}.{more}")
    return 0


def _what_stands(state, now, until):
    """A line about what the stop waits for besides the jobs, "" if there is nothing."""
    words = waits_for(until, standing(state, now), active_reservation(state, now), state["reserve_queue"], drive_is_closing(), closing_was_cut_off(), serverjobruns.going())
    return f"\ncard:{words}" if words else ""


def _whom_it_runs_as():
    """A line about whom SHUTDOWN will run as, where root planned the stop on an account's queue; "" otherwise."""
    account = SETTLED["account"]
    if account is None:
        return ""
    return (f"\ncard: SHUTDOWN will run as {account.pw_name}, whose queue this is, not as root: that account must be allowed to stop the server (such as "
            "SHUTDOWN=sudo -n shutdown -h +10, and a sudo rule for it).")


def ends_with_unit(cgroup=Path("/proc/self/cgroup")):
    """The systemd service that this process belongs to, a server-job's say, which ends all that it started; None for a window or an ssh session, and where there is no systemd."""
    try:
        last = cgroup.read_text(encoding="utf-8").strip().rpartition("/")[2]
    except OSError:
        return None
    return last if last.endswith(".service") else None


def _is_a_run(unit):
    return unit is not None and unit.startswith(serverjobruns.PREFIX)


def _not_from_inside(unit):
    return f"card: no stop is planned from inside a run of server-job ({unit}): it would wait for the run's end, and the helper that looks for it ends with the run"


def _how_long_it_looks(folder):
    """A line where the helper will end before its plan; "" otherwise. A refusal where the stop would wait for the very unit that the helper ends with."""
    unit = None if own_scope(folder.conf) else ends_with_unit()
    if unit is None:
        return ""
    if _is_a_run(unit):
        raise CardError(f"{_not_from_inside(unit)}. Plan it from outside that run, or put SCOPE=user in card.conf", 121)
    return (f"\ncard: The helper that looks for the stop ends with {unit}, from which this was typed: after that the stop comes only when somebody uses card. Plan it from outside that job, "
            "or put SCOPE=user in card.conf.")


def command_cancel_stop(folder, args, clock):
    """card cancel-stop: end the planned server stop; if SHUTDOWN has already run, call it off, and only then forget the plan. Where it may have run (it failed half way, or a full disk kept it out of the notes) it is called off too,
    but the plan goes in any case: it would bring the stop that nobody wants. That the server may still stop then is said, with an exit of its own. What status tells of a stop that is over goes too."""
    done = None
    while done is None:
        _wait_for_the_asking(folder, clock)
        with folder.changing(clock.now()) as state:
            plan = state.get("stop_after")
            if not plan or not being_asked(plan, clock.now()):
                done = _cancel(folder, state, plan, args.who, clock)
    asked, left = done
    if not plan:
        print("card: no server stop is planned.")
    elif left:
        why = left if left.startswith("card.conf") else f"SHUTDOWN_CANCEL {left}"
        print(f"card: the plan of the server stop after job {plan['job']} is cancelled, but the server may still stop: it may have been asked to already, and that is not called off ({why}): "
              "make sure on the server with sudo shutdown -c")
        return MAY_STILL_STOP
    elif asked:
        print(f"card: the planned server stop after job {plan['job']} is cancelled, and SHUTDOWN_CANCEL ran, as the server {asked} asked to stop: look that it stays up.")
    else:
        print(f"card: the planned server stop after job {plan['job']} is cancelled.")
    return 0


def _wait_for_the_asking(folder, clock):
    """Wait while some card process runs SHUTDOWN: called off before that has done its work, the stop would come after the cancelling."""
    said = False
    while True:
        plan = looking(folder, clock.now()).get("stop_after")
        if not plan or not being_asked(plan, clock.now()):
            return
        if stop_signal():
            raise CardError("card: stopped by hand: nothing was cancelled, and the server is being asked to stop just now", 126)
        if not said:
            say("SHUTDOWN is running just now: waiting for its end, to call it off")
            said = True
        clock.sleep(1)


def _cancel(folder, state, plan, who, clock):
    """Take the plan out of the state, and call off what was, or may have been, asked for: (whether it had been asked, in words, why it could not be called off or None)."""
    if not plan:
        if not who or (state.get("stop_over") or {}).get("who") == who:
            state["stop_over"] = None
        return "", None
    if who and plan["who"] != who:
        raise CardError(f"card: the planned server stop is {plan['who']}'s, not {who}'s: it was not cancelled.", 121)
    asked, left = "", None
    if plan["shutdown_at"] is not None:
        _call_off(folder)                # an error leaves the state as it was
        asked = "had been"
    elif plan.get("failed") or plan.get("asking") or all(job["id"] != plan["job"] for job in state["jobs"]):
        left, _lines = run_stop_command(folder, "SHUTDOWN_CANCEL")
        asked = "" if left else "may have been"
    end_plan(state, clock.now(), CANCELLED)
    return asked, left


def _call_off(folder):
    """Run SHUTDOWN_CANCEL; a CardError with the way on if it does not work."""
    again = typed.card(folder.path, "cancel-stop")
    if not folder.conf.get("SHUTDOWN_CANCEL"):
        raise CardError("card: the server's shutdown has already been asked for, and card.conf has no SHUTDOWN_CANCEL, so the plan stays: call it off on the server by hand "
                        f"(sudo shutdown -c), add a line SHUTDOWN_CANCEL=shutdown -c to card.conf, then again: {again}", 126)
    why, _lines = run_stop_command(folder, "SHUTDOWN_CANCEL")
    if why:
        why = f"it {why}" if why == "could not start" else why
        raise CardError(f"card: SHUTDOWN_CANCEL failed ({why}): the server may still stop, and the plan stays: call it off on the server by hand (sudo shutdown -c), "
                        f"then again: {again}", 126)


def plan_line(folder, plan, waits=""):
    """status's line about a planned server stop, with the words about what it waits for besides the jobs (waits_for)."""
    if plan["shutdown_at"] is not None:
        return f"Server stop: asked of the server at {clock_time(plan['shutdown_at'])}, after job {plan['job']} ({plan['who']})."
    asking = plan.get("asking")
    if asking and is_alive(asking["pid"]):
        return f"Server stop: being asked of the server since {clock_time(asking['at'])}, after job {plan['job']} ({plan['who']})."
    helped, call_off = helper_lives(plan), typed.card(folder.path, "cancel-stop")
    failed = plan.get("failed")
    if failed:
        again = f"It is tried again until {clock_time(plan['until'])}." if helped else (
            f"Its helper is gone, so it is tried again only when somebody uses card: {call_off}, then plan it again.")
        return f"Server stop: FAILED at {clock_time(failed['at'])} ({failed['why']}), after job {plan['job']} ({plan['who']}): the server is still running. {again}"
    gone = "" if helped else f" Its helper is gone, so it comes only when somebody uses card after that: {call_off}, then plan it again."
    return (f"Server stop: after job {plan['job']} ends and the card is empty, until "
            f"{clock_time(plan['until'])} ({plan['who']}).{waits}{gone}")


def over_line(over):
    """status's line about a planned server stop that is over, though nobody called it off: the rented server may run on, and cost money."""
    after = f"after job {over['job']} ({over['who']})"
    if over["how"].startswith(FAILED):
        return (f"Server stop: FAILED ({over['failed']['why']}, last tried at {clock_time(over['failed']['at'])}), {after}: given up at {day_time(over['ended'])}, "
                "and the server runs on.")
    if over["how"] == LAPSED:
        return f"Server stop: LAPSED at {day_time(over['ended'])}, planned {after}: it did not come in its time, and the server runs on."
    if over["shutdown_at"] is not None:
        end = ", and it did not come: the server runs on." if over["how"] == NOT_COME else "; the machine has started again since."
        return f"Server stop: asked of the server at {day_time(over['shutdown_at'])}, {after}{end}"
    return f"Server stop: OVER, planned {after}: the machine has started again since, so it will not come. Plan it again if it is still wanted."
