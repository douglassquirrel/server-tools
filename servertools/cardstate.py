"""card's folder and state.json: the lock, the queue's order, reservations as kept, a job's end, and how card
speaks of a job."""
import contextlib
import fcntl
import json
import math
import os
import shlex
from pathlib import Path

from servertools import (
    cardleft,
    cardowner,
    cardshare,
    cardtoclear,
    plainfile,
    serverjobruns,
    typed,
)
from servertools.cardbase import (
    KEEP_ENDED,
    RUN_CODES,
    CardError,
    clock_time,
    format_duration,
    format_name_list,
    is_alive,
    parse_conf,
    say,
    stop_signal,
)
from servertools.cardgiveway import kept_back, note_end
from servertools.cardhold import standing
from servertools.cardloaded import goes_first, passed_words
from servertools.cardstopcommand import run_stop_command
from servertools.cardwindow import held, size_of
from servertools.drivemarks import CLOSING


def pending_words(reservation):
    """The words for a pending reservation's end: 'for ana for 15m once job 1 ends'."""
    return f"for {reservation['who']} for {format_duration(reservation['duration'])} {_once_words(reservation)}"


def _once_words(reservation):
    jobs = after_jobs(reservation)
    return f"once job {jobs[0]} ends" if len(jobs) == 1 else f"once jobs {format_name_list([str(number) for number in jobs])} end"


def held_words(reservation):
    """Whom a reservation holds the card for, and until when: 'for ana until 09:00Z', or 'for ana once job 7 ends' of one that waits for that."""
    return f"for {reservation['who']} {_once_words(reservation) if reservation['until'] is None else 'until ' + clock_time(reservation['until'])}"


def after_jobs(reservation):
    """The numbers of the jobs whose end a pending reservation waits for."""
    return reservation.get("after_jobs") or [reservation["after_job"]]


def active_reservation(state, now):
    """The reservation still holding the card, or None."""
    reservation = state["reservation"]
    if not reservation:
        return None
    if reservation.get("until") is None:
        return reservation
    if reservation["until"] > now:
        return reservation
    return None


def whose_turn(state, conf, now):
    """The number of the job that may start now, or None."""
    if cardtoclear.pending(state):
        return None
    running = cardshare.running_jobs(state)
    if running and not cardshare.all_share(running):
        return None
    order = in_turn(state, conf, now)
    if not order:
        return None
    job = goes_first(order, state, conf, now) or order[0]
    return job["id"] if not running or _why_not_beside(job, running, active_reservation(state, now)) is None else None


def in_turn(state, conf, now):
    """The waiting jobs that a reservation, the long-jobs window and --give-way let start, in turn order."""
    waiting = [job for job in state["jobs"] if job["state"] == "waiting"]
    reservation = active_reservation(state, now)
    if reservation:
        waiting = [job for job in waiting if job["who"] == reservation["who"]]
    return [job for job in sorted(waiting, key=lambda job: turn_key(job, conf))
            if held(state, conf, job, now) is None and kept_back(state, conf, job, now) is None]


def passed_over(state, conf, job, now):
    """Why the job waits, where a later one goes first for its loaded service; None otherwise."""
    return passed_words(in_turn(state, conf, now), state, conf, job, now)


def _why_not_beside(job, running, reservation):
    """Why a job may not start beside those running, in words; None when it may: all share one service, there is room, and no reservation waits for one of them to end."""
    waited_for = reservation and (reservation.get("until") is None or any(other["who"] != reservation["who"] for other in running))
    if waited_for or not cardshare.all_share([job, *running]):
        return _running_words(running)
    return cardshare.why_not_yet(job, running)


def _running_words(running):
    """The jobs that run, as the reason why another waits."""
    if len(running) == 1:
        left = ", though its card process was killed" if running[0].get("card_gone") else ""
        return f"{label(running[0])} is running, since {clock_time(running[0]['started'])}{left}"
    return f"{format_name_list([label(job) for job in running])} are running, sharing {running[0].get('shares')}"


def turn_key(job, conf):
    """Sort key: put-back jobs, then the owner's, then short ones, then long (by size); first come first."""
    if job["who"] == conf["OWNER"]:
        rank = 0
    elif size_of(job) <= conf["SHORT"]:
        rank = 1
    else:
        rank = 2
    return (not job["requeued"], rank, job["id"])


APPEND = os.O_WRONLY | os.O_APPEND | os.O_CREAT


def open_plain(path, flags):
    """Open one of card's own files, a plain one or none: a descriptor. Never through a link, and never waiting at a pipe: whoever may write in card's folder could put either in its place."""
    try:
        return plainfile.open_plain(path, flags)
    except plainfile.NotPlain:
        raise _not_plain(path) from None
    except IsADirectoryError:
        if flags & (os.O_WRONLY | os.O_RDWR):          # it could not be written: whoever calls card from inside must know that, as of a full disk
            raise
        raise _not_plain(path) from None


def _not_plain(path):
    return CardError(f"card: {path} is not a plain file: a link, a pipe or a folder is in its place: take it away, and card makes its own")


def _is_a_state(found):
    """Whether what state.json holds has the form of card's own: a list of jobs, each with its number and that of its process, a list of those that ended, and the next number. The numbers name files (output/NUMBER.log), so they are
    whole numbers and nothing else."""
    if not isinstance(found, dict) or not isinstance(found.get("jobs"), list) or not isinstance(found.get("ended", []), list):
        return False
    return type(found.get("next", 1)) is int and all(isinstance(job, dict) and type(job.get("id")) is int for job in [*found["jobs"], *found.get("ended", [])]) and all("pid" in job for job in found["jobs"])


class Folder:
    """The state folder: card.conf, which the user writes, and state.json, which card keeps."""

    def __init__(self, path):
        self.path = Path(path)
        conf_path = self.path / "card.conf"
        try:
            if not self.path.is_dir():
                raise CardError(
                    f"card: the folder {self.path} does not exist: make it and put a card.conf in it"
                )
            if not conf_path.is_file():
                raise CardError(
                    f"card: there is no card.conf in {self.path}: write one with a line OWNER=NAME"
                )
            conf_text = cardowner.read_believed(conf_path)
        except PermissionError:
            raise CardError(
                f"card: cannot read {conf_path} (permission denied): {cardowner.way_in(self.path, conf_path)}",
                131,
            ) from None
        except UnicodeDecodeError:
            raise CardError(f"card: {conf_path} cannot be read: it is not text") from None
        except OSError as error:             # a failing disk, say
            raise CardError(f"card: {conf_path} cannot be read ({error.strerror})") from None
        self.conf = parse_conf(conf_text)
        self.conf_path, self.conf_fault = conf_path, None
        self.state_path = self.path / "state.json"
        self.stop_asked = None                # (which plan, when): the server stop that this process asked for
        self.helps = False                    # whether this process is a plan's helper, which stays, and remembers what it could not note

    def reread_conf(self):
        """card.conf as it is now, so that every card run judges by the same settings (Settled 96). A file that has
        turned wrong or gone keeps the settings read last, and is said once for each fault."""
        try:
            conf = parse_conf(cardowner.read_believed(self.conf_path))
        except FileNotFoundError:
            why = "it is not there"
        except (OSError, UnicodeDecodeError):
            why = "it cannot be read"
        except CardError as error:
            why = error.message.removeprefix("card: ")
        else:
            self.conf, self.conf_fault = conf, None
            return
        if why != self.conf_fault:
            say(f"card.conf cannot be used now ({why}); card goes on with the settings it read last.")
            self.conf_fault = why

    def load(self):
        """The state as it is now, with card.conf read again; a fresh state if card has kept none yet."""
        self.reread_conf()
        try:
            if not self.state_path.exists():
                return {"next": 1, "jobs": [], "reservation": None, "ended": [], "reserve_queue": []}
            with open(open_plain(self.state_path, os.O_RDONLY), encoding="utf-8") as kept:
                state = json.load(kept)
            if not _is_a_state(state):
                raise ValueError("JSON, but none of card's")
            state.setdefault("reserve_queue", [])
            for own in ("_uses", "_forgotten"):          # what one change of the state hands on to its writing: never what a file says
                state.pop(own, None)
            return state
        except PermissionError:
            raise CardError(
                f"card: cannot read the queue in {self.path} (permission denied): {cardowner.way_in(self.path, self.state_path)}",
                131,
            ) from None
        except (OSError, ValueError):
            raise CardError(
                f"card: {self.state_path} cannot be read: move it aside, and card will start a "
                "fresh one (the queue and its record are lost)"
            ) from None

    @contextlib.contextmanager
    def changing(self, now):
        """The state, locked against every other card process, written back when the block ends. If a planned server stop is due then, that is noted with it, and SHUTDOWN is run once the lock is let go: it may take a minute, and
        nobody waits for it."""
        with self.locked():
            state = self.load()
            self._note_stop_asked(state)
            clear_gone(state, now)
            clear_unbooted(state, now)
            expire_reservation(state, now)
            settle_plan(state, now)
            yield state
            plan = plan_to_ask(state, now)
            try:
                self._keep(state)                # an OSError goes to the caller: cleanroom must know that nothing was noted, and card's main says it
            except OSError:
                if not plan or not (self.helps or not helper_lives(plan)):
                    raise                        # not noted, so not asked: the plan's helper asks within a minute, and remembers it
        if plan:
            ask_for_the_stop(self, plan, now)

    @contextlib.contextmanager
    def locked(self):
        """No other card process changes the state while the block runs."""
        with contextlib.ExitStack() as stack:
            try:
                lock_file = stack.enter_context(open(open_plain(self.path / "lock", APPEND), "a", encoding="utf-8"))
            except IsADirectoryError:
                raise _not_plain(self.path / "lock") from None
            except PermissionError:
                raise CardError(
                    f"card: cannot write the queue in {self.path} (permission denied): {cardowner.way_in(self.path, self.path / 'lock')}",
                    131,
                ) from None
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            yield

    def _keep(self, state):
        """Write the state, and what goes with it: the log of use, and the outputs that are kept no longer (one that may not be deleted is left)."""
        uses = state.pop("_uses", [])
        forgotten = state.pop("_forgotten", [])
        self._write_state(state)
        if uses:
            self._log_uses(uses)
        for number in forgotten:
            with contextlib.suppress(FileNotFoundError, PermissionError):
                self.output_path(number).unlink()

    def _log_uses(self, uses):
        path = self.path / "usage.log"
        try:
            with open(open_plain(path, APPEND), "a", encoding="utf-8") as log:
                log.write("".join(json.dumps(use) + "\n" for use in uses))
        except PermissionError:
            raise CardError(f"card: {path} cannot be written (permission denied): the change itself is noted, its line in the log of use is not: {cardowner.way_in(self.path, path)}", 131) from None

    def note_how_it_was_asked(self, plan, now, why):
        """Note how the asking for this plan's stop ended: it ran, or why it failed. Nothing where another plan stands by now."""
        with self.locked():
            state = self.load()
            noted = state.get("stop_after")
            if not noted or _which(noted) != _which(plan):
                return
            noted.pop("asking", None)
            noted.pop("failed", None)
            if why:
                noted["failed"] = {"at": now, "why": why}
            else:
                noted["shutdown_at"] = now
            self._keep(state)

    def _note_stop_asked(self, state):
        """The stop that this process asked for and could not write down (a full disk): in the state again before anything is judged by it. Asked twice, each `shutdown -h +10` would put the one before it off."""
        plan = state.get("stop_after")
        if plan and plan["shutdown_at"] is None and self.stop_asked and self.stop_asked[0] == _which(plan):
            plan["shutdown_at"] = self.stop_asked[1]
            plan.pop("failed", None)
            plan.pop("asking", None)

    def _write_state(self, state):
        """Write the new state to state.json atomically."""
        temporary = self.state_path.with_name("state.json.new")
        try:
            with open(open_plain(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC), "w", encoding="utf-8") as new:
                new.write(json.dumps(state, indent=1))
            os.replace(temporary, self.state_path)
        except PermissionError:
            raise CardError(
                f"card: cannot write the queue in {self.path} (permission denied): {cardowner.way_in(self.path, temporary)}",
                131,
            ) from None

    def output_path(self, number):
        """The file that keeps job number's output."""
        return self.path / "output" / f"{number}.log"

    def open_output(self, number):
        """job number's output file, made empty, readable by card's user only, for appending."""
        folder = self.path / "output"
        folder.mkdir(mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        handle = os.open(self.output_path(number), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_APPEND,
                         0o600)
        os.fchmod(handle, 0o600)
        return os.fdopen(handle, "ab", buffering=0)


CANCELLED, LAPSED, RESTARTED, NOT_COME, FAILED = "cancelled", "lapsed", "restarted", "did not come", "failed: "      # how a planned server stop was over; FAILED with why after it
COMES_WITHIN = 3600          # seconds after SHUTDOWN ran: a machine that is still up then was not stopped
ASKED_WITHIN = 90            # seconds in which it is known how SHUTDOWN ended: more than cardstopcommand gives it


def end_plan(state, now, how):
    """The planned server stop is over: kept among the last ten, and cleared. Unless somebody called it off, it is kept as `stop_over` too, which status tells of until the next plan or cancel-stop: nobody was there when it
    ended, and the rented server may run on."""
    over = {**state["stop_after"], "ended": now, "how": how}
    stops = state.setdefault("stops", [])
    stops.append(over)
    del stops[:-KEEP_ENDED]
    state["stop_after"], state["stop_over"] = None, None if how == CANCELLED else over


def before_this_boot(plan, now):
    """Whether the machine has started again since the stop was planned: by the boot the plan keeps, or, where an older card made it, by when the machine started."""
    planned_in, now_in = plan.get("boot"), boot_id()
    if planned_in is not None and now_in is not None:
        return planned_in != now_in
    uptime = machine_uptime()
    return uptime is not None and plan["given"] < now - uptime


def settle_plan(state, now):
    """End a plan that is over by itself: made before the machine last started, past its time, or asked for and not come: somebody called the shutdown off by hand, say, and the server takes jobs again."""
    plan = state.get("stop_after")
    if not plan:
        return
    if before_this_boot(plan, now):
        end_plan(state, now, RESTARTED)
    elif plan["shutdown_at"] is not None:
        if now >= plan["shutdown_at"] + COMES_WITHIN:
            end_plan(state, plan["shutdown_at"] + COMES_WITHIN, NOT_COME)
    elif now >= plan["until"] and not being_asked(plan, now):
        end_plan(state, plan["until"], FAILED + plan["failed"]["why"] if plan.get("failed") else LAPSED)


def stop_is_due(state, now):
    """Whether a planned stop has yet to be asked for and may come now: its job has ended, nothing runs or waits, there is no reservation, none waits to reserve, no hold stands, no private drive is being closed, and it is known that no run of server-job goes."""
    plan = state.get("stop_after")
    return bool(plan) and plan["shutdown_at"] is None and not being_asked(plan, now) and not (
        state["jobs"] or active_reservation(state, now) or state["reserve_queue"] or standing(state, now) or drive_is_closing()) and serverjobruns.going() == []


def drive_is_closing():
    """Whether cleanroom closes a private drive just now. A stop in its midst would leave the drive open and the leak check unmade, and nothing of card's own can hold it back on a drive that is full: the mark is root's, and in memory.
    One that cannot be looked at counts as there."""
    try:
        os.lstat(CLOSING)
    except FileNotFoundError:
        return False
    except OSError:
        pass
    return True


def closing_was_cut_off():
    """Whether the closing that left the mark is known to be at work no more: for the words alone. The stop is held back all the same, as a drive may be open, and it would end the session with no leak check."""
    try:
        _code, number, boot = Path(CLOSING).read_text(encoding="utf-8").split()
        return not still_here({"pid": int(number), "boot": boot})
    except (OSError, ValueError):            # none, or an older release's, which names no process
        return False


def _ask_for_the_stop(folder):
    """Run SHUTDOWN; (why it failed or None, its lines of output). One that did not end in its time may have worked, so it counts as asked: asked again each minute, each `shutdown -h +10` would put the one before it off."""
    why, lines = run_stop_command(folder, "SHUTDOWN")
    if why and why.startswith("did not end"):
        return None, [f"SHUTDOWN {why}, so it is not known whether the server stops: it counts as asked"]
    return (f"SHUTDOWN {why}" if why and not why.startswith("card.conf") else why), lines


def _which(plan):
    """What tells one plan from another."""
    return plan["job"], plan["given"]


def helper_lives(plan):
    """Whether the helper that looks for this plan's stop is there still."""
    return bool(plan.get("looker")) and still_here({"pid": plan["looker"], "boot": plan.get("boot")})


def being_asked(plan, now):
    """Whether some card process runs SHUTDOWN for this plan just now. One that is gone, or that did not come back in its time, is not waited for."""
    asking = plan.get("asking")
    return bool(asking) and is_alive(asking["pid"]) and now < asking["at"] + ASKED_WITHIN


def plan_to_ask(state, now):
    """At every change to card's state: the plan whose stop is due, marked as being asked for, which is to be noted before SHUTDOWN runs: from then on no job is taken; None if none is. A card that is being ended itself asks for
    nothing: a restart of the machine may be what ends it, and the helper asks within a minute if the machine stays up."""
    if not stop_is_due(state, now) or stop_signal():
        return None
    state["stop_after"]["asking"] = {"at": now, "pid": os.getpid()}
    return state["stop_after"]


def ask_for_the_stop(folder, plan, now):
    """Run SHUTDOWN for a plan, with no lock held, and note how that ended. One that fails stays planned, and is tried again at the next change, or by the plan's helper a minute later. One that worked is remembered by this process
    as well (_note_stop_asked)."""
    why, lines = _ask_for_the_stop(folder)
    if why:
        say(f"the planned server stop after job {plan['job']} failed: {why}. The server is still running; it is tried again until {clock_time(plan['until'])}.")
    else:
        folder.stop_asked = _which(plan), now
        say(f"the server is being stopped, as planned after job {plan['job']}: {' '.join(lines) or 'SHUTDOWN ran'}")
    folder.note_how_it_was_asked(plan, now, why)


def note_use(state, use):
    """Keep a line for the log of use; Folder.changing writes it, with the state, under the lock."""
    state.setdefault("_uses", []).append(use)


def job_use(job, now, lost=False):
    """A job's line for the log of use, with the facts it has; `taken` is when card took it off the queue, before its services loaded."""
    line = {"kind": "job", "who": job["who"], "id": job["id"], "from": job["started"], "to": now}
    for key in ("name", "uses", "taken"):
        if key in job:
            line[key] = job[key]
    if lost:
        line["lost"] = True
    return line


def end_reservation(state, now):
    """Log the reservation's use of the card, up to now."""
    held = state["reservation"]
    if state.get("reservation_since") is not None:
        note_use(state, {"kind": "reservation", "who": held["who"],
                         "from": state["reservation_since"], "to": now})
    state["reservation_since"] = None


def expire_reservation(state, now):
    """A reservation that has run out is logged to its end and cleared."""
    held = state["reservation"]
    if held and held.get("until") is not None and held["until"] <= now:
        end_reservation(state, held["until"])
        state["reservation"] = None


def begin_pending_reservation(state, job_id, now):
    """If a reservation is pending after this job, and none of the others that it waits for is still there, it begins now."""
    res = state.get("reservation")
    if not res or res.get("until") is not None or job_id not in after_jobs(res):
        return
    if not any(job["id"] in after_jobs(res) for job in state["jobs"]):
        state["reservation"] = {"who": res["who"], "until": now + res["duration"]}
        state["reservation_since"] = now


def over_expected(entry, took):
    """Words saying the job ran over its expected time, or empty string."""
    expect = entry.get("expect")
    if expect is None or took <= expect:
        return ""
    return f", over its expected {format_duration(expect)}"


def waiting_middle(when, how, ran):
    """The middle of the ending line for a job with no start time: taken off before it started, or while it waited to run again."""
    if how == "card stopped":
        if ran:
            return f"taken off at {when} while it waited to run again, as card itself was stopped"
        return f"taken off at {when} before it started, as card itself was stopped"
    if how == "stopped by card stop":
        if ran:
            return f"taken off at {when} by card stop, while it waited to run again"
        return f"taken off at {when} by card stop, before it started"
    how = {"stopped at limit": "stopped at its limit"}.get(how, how)
    return f"{how} at {when}, with no start time recorded"


def record_end(state, job, now, how, code):
    """Take the job off the queue and keep a line about its end."""
    state["jobs"] = [other for other in state["jobs"] if other["id"] != job["id"]]
    entry = {"id": job["id"], "who": job["who"], "command": job["command"],
             "exit": code, "how": how, "started": job.get("started"), "ended": now,
             "name": job.get("name"), "expect": job.get("expect")}
    if job.get("ran") and job.get("started") is None:
        entry["ran"] = True
    if "user" in job:
        entry["user"] = job["user"]
    state["ended"].append(entry)
    if job.get("started") is not None:
        note_use(state, job_use(job, now, lost=(how == "gone")))
    note_end(state, job, now)
    begin_pending_reservation(state, job["id"], now)
    state.setdefault("_forgotten", []).extend(entry["id"] for entry in state["ended"][:-KEEP_ENDED])
    del state["ended"][:-KEEP_ENDED]


def boot_id(path="/proc/sys/kernel/random/boot_id"):
    """This boot's id, or None if the machine has none."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    stripped = text.strip()
    return stripped if stripped else None


def this_boot():
    """For a note that holds only until the next start: the id of this boot, on a machine that has one."""
    number = boot_id()
    return {"boot": number} if number else {}


def still_here(entry):
    """Whether a job or a waiting reservation is still there: its process lives, is of the boot it was queued in, and is no later one with the same number."""
    if not is_alive(entry["pid"]):
        return False
    if not _of_this_boot(entry):
        return False
    first = cardleft.began(entry["pid"]) if entry.get("began") is not None else None
    return first is None or first == entry["began"]


def _of_this_boot(entry):
    queued_in, now_in = entry.get("boot"), boot_id()
    return queued_in is None or now_in is None or queued_in == now_in


def clear_gone(state, now):
    """Take off the queue every job whose card process has gone, and record it as gone; but one whose command runs on keeps the card, marked `card_gone`, and nothing can put it back any more."""
    for job in list(state["jobs"]):
        if still_here(job):
            continue
        if _of_this_boot(job) and cardleft.runs_on(job):
            job["card_gone"], job["stoppable"] = True, False
        else:
            record_end(state, job, now, job.get("ends_as", "gone"), None)
    state["reserve_queue"] = [entry for entry in state["reserve_queue"] if still_here(entry)]


def machine_uptime(path="/proc/uptime"):
    """The seconds since the machine booted, or None if it cannot be read."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    fields = text.split()
    if not fields:
        return None
    try:
        value = float(fields[0])
    except ValueError:
        return None
    if math.isnan(value) or math.isinf(value) or value < 0:
        return None
    return value


def clear_unbooted(state, now):
    """Remove services loaded before the last boot from the state's loaded record: by the boot that each was loaded in, and only where that is not known (an older card noted none) by the uptime, which a clock that somebody sets leads astray."""
    loaded, uptime, now_in = state.get("loaded"), machine_uptime(), boot_id()
    cardtoclear.drop_from_before(state, now_in)
    for name, info in list((loaded or {}).items()):
        if info.get("boot") and now_in:
            before = info["boot"] != now_in
        else:
            before = uptime is not None and info.get("since") < now - uptime
        if before:
            del loaded[name]


def why_waiting(state, conf, job, now):
    """Why the job may not start now, in words; None when it is its turn."""
    if whose_turn(state, conf, now) == job["id"]:
        return None
    clearing = cardtoclear.why_waiting(state)
    if clearing:
        return clearing
    holding = held(state, conf, job, now)
    if holding:
        return holding
    running = cardshare.running_jobs(state)
    reservation = active_reservation(state, now)
    if running:
        not_beside = _why_not_beside(job, running, reservation)
        if not_beside:
            return not_beside
    if reservation and reservation["who"] != job["who"]:
        if reservation.get("until") is None:
            return f"the card is reserved {pending_words(reservation)}"
        return (f"the card is reserved for {reservation['who']} "
                f"until {clock_time(reservation['until'])}")
    passed = passed_over(state, conf, job, now)
    if passed is not None:
        return passed
    back = kept_back(state, conf, job, now)
    if back is not None:
        return back
    ahead = _ahead_of(state, conf, job, now)
    return f"{ahead} job goes first" if ahead == 1 else f"{ahead} jobs go first"


def _ahead_of(state, conf, job, now):
    """How many jobs are ahead of this one in the queue."""
    count = 0
    for other in state["jobs"]:
        if other["state"] != "waiting":
            continue
        if turn_key(other, conf) >= turn_key(job, conf):
            continue
        if held(state, conf, other, now) is not None:
            continue
        if kept_back(state, conf, other, now) is not None:
            continue
        count += 1
    return count


def describe(job):
    """The job's command, as it could be typed."""
    return " ".join(shlex.quote(part) for part in job["command"])


def label(job):
    """How card speaks of a job: its number, its short name if it has one, and whose it is."""
    name = job.get("name")
    return f'job {job["id"]} "{name}" ({job["who"]})' if name else f"job {job['id']} ({job['who']})"


def looking(folder, now):
    """The state as it is now, gone jobs counted as gone and a planned stop that is over as over, for reading only: nothing is written."""
    state = folder.load()
    clear_gone(state, now)
    clear_unbooted(state, now)
    settle_plan(state, now)
    return state


def ending_line(entry):
    """One line about a job's end; a job that ended before it started has no start time."""
    head = label(entry)
    when = clock_time(entry["ended"])
    if entry["how"] == "gone":
        middle = f"gone at {when}, its card process ended"
    elif entry["how"] == "could not start":
        middle = f"could not start at {when}"
    elif entry.get("started") is None:
        middle = waiting_middle(when, entry["how"], bool(entry.get("ran")))
    else:
        took_seconds = entry["ended"] - entry["started"]
        took = format_duration(took_seconds)
        extra = over_expected(entry, took_seconds)
        middle = {"stopped at limit": f"stopped at its limit at {when} after {took}{extra}",
                  "card stopped": f"stopped with card at {when} after {took}{extra}",
                  "stopped by card stop": f"stopped by card stop at {when} after {took}{extra}",
                  "stopped, idle": f"stopped at {when} after {took}{extra}, being idle with another job waiting"}.get(
                      entry["how"], f"ended at {when} with exit {entry['exit']} after {took}{extra}")
    word = entry.get("not_cleared")
    left = f"; the card was NOT cleared after it ({word['why']}), and was let be by {word['who']}'s word at {clock_time(word['at'])}" if word else ""
    return f"{head} {middle}{left}: {describe(entry)}"


def no_such_job(folder, number):
    return CardError(f"card: there is no job {number}: {typed.card(folder.path, 'status')} lists the jobs waiting, "
                     "running and ended lately.", 125)


def run_code(entry):
    """The exit code card run gave, or would have given, for a job that ended so."""
    return entry["exit"] if entry["how"] == "ended" else RUN_CODES[entry["how"]]


def end_of(state, number):
    """The record of job number's end, or None if it has not ended (or is forgotten)."""
    return next((entry for entry in state["ended"] if entry["id"] == number), None)
