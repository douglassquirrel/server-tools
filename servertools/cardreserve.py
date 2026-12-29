"""card's reservations: `card reserve` and `card release`."""
import os
import shlex

from servertools import cardleft, cardshare, cardstate
from servertools.cardbase import (
    POLL,
    CardError,
    clock_time,
    format_duration,
    format_name_list,
    run_setting,
    say,
    stop_signal,
)
from servertools.cardstate import active_reservation, end_reservation, looking, pending_words
from servertools.cardstopping import say_if_stopping


def what_blocks(state, conf, who, entry, now):
    """Why who may not take the card now, in words; None if it may.

    entry is who's own place in the queue of reservations, if it has one.
    """
    held = active_reservation(state, now)
    if held and held["who"] != who:
        if held.get("until") is None:
            return f"it is reserved {pending_words(held)}"
        return f"it is reserved for {held['who']} until {clock_time(held['until'])}"
    queue = state["reserve_queue"]
    ahead = queue[:queue.index(entry)] if entry in queue else (
        [other for other in queue if other["who"] == conf["OWNER"]] if who == conf["OWNER"]
        else queue)
    if ahead:
        return ("1 reservation waits ahead" if len(ahead) == 1
                else f"{len(ahead)} reservations wait ahead")
    return None


def join_queue(state, conf, args, now):
    """Put a reservation in the queue: the owner's ahead of the others', first come first."""
    entry = {"who": args.who, "duration": args.duration, "pid": os.getpid(), "boot": cardstate.boot_id(), "began": cardleft.began(os.getpid()), "added": now}
    queue = state["reserve_queue"]
    place = len(queue)
    if args.who == conf["OWNER"]:
        place = sum(1 for other in queue if other["who"] == conf["OWNER"])
    queue.insert(place, entry)
    return entry


def pending_effect(jobs):
    """What a pending reservation does to the jobs running, in words."""
    last = clock_time(max(job["started"] + job["limit"] for job in jobs))
    return f"it is left to run, and ends by {last} at the latest." if len(jobs) == 1 else f"they are left to run, and end by {last} at the latest."


def waited_for(running, args):
    """The jobs that a reservation with --after-current waits for: those running that are not the holder's own; when there are none it begins now."""
    return [job for job in running if job["who"] != args.who] if args.after_current else []


def once_ended(jobs):
    """'once job 1 (film) ends', or of several."""
    if len(jobs) == 1:
        return f"once job {jobs[0]['id']} ({jobs[0]['who']}) ends"
    return f"once jobs {format_name_list([str(job['id']) + ' (' + job['who'] + ')' for job in jobs])} end"


def take_reservation(state, args, now):
    """Set the reservation in state; returns (the jobs running, those of them that it waits for)."""
    running = cardshare.running_jobs(state)
    pending = waited_for(running, args)
    if pending:
        numbers = [job["id"] for job in pending]
        state["reservation"] = {"who": args.who, "until": None, "after_job": numbers[0], **({"after_jobs": numbers} if len(numbers) > 1 else {}),
                                "duration": args.duration}
    else:
        state["reservation"] = {"who": args.who, "until": now + args.duration}
    return running, pending


def command_reserve(folder, args, clock):
    """card reserve: hold the card for a name (with --wait, once its turn comes), and say what
    happens to the job running."""
    if args.dry_run:
        return dry_reserve(folder, args, clock)
    entry, said = None, None
    while True:
        now = clock.now()
        with folder.changing(now) as state:
            blocked = what_blocks(state, folder.conf, args.who, entry, now)
            if blocked is None:
                if entry in state["reserve_queue"]:
                    state["reserve_queue"].remove(entry)
                if not (state["reservation"] and state["reservation"]["who"] == args.who):
                    state["reservation_since"] = now
                running, pending = take_reservation(state, args, now)
                break
            if not args.wait:
                raise refusal(blocked, args.who)
            if entry is None:
                entry = join_queue(state, folder.conf, args, now)
            if stop_signal():
                state["reserve_queue"].remove(entry)
        if stop_signal():
            raise CardError(f"card: {args.who} is out of the queue for the card, as card itself "
                            f"was stopped ({stop_signal()}).", 124)
        if blocked != said:
            say(f"{args.who} waits for the card: {blocked}.")
            said = blocked
        clock.sleep(POLL)
    if pending:
        print(f"card: reserved for {args.who} for {format_duration(args.duration)} {once_ended(pending)}; {pending_effect(pending)}")
    else:
        print(f"card: reserved for {args.who} until {clock_time(now + args.duration)}. "
              f"{effect_on(running, args.who)}")
    say_if_stopping(folder, state)
    return 0


def refusal(blocked, who):
    """The refusal of a reservation that may not be had now and is not to wait."""
    reason = blocked.replace("it is reserved", "the card is reserved", 1)
    return CardError(f"card: {reason}: it cannot be reserved for {who} as well. Queue with "
                     "--wait, or ask for it to be released.", 121)


def dry_reserve(folder, args, clock):
    """card reserve --dry-run: say what would be done; change nothing."""
    now = clock.now()
    state = looking(folder, now)
    blocked = what_blocks(state, folder.conf, args.who, None, now)
    if blocked and args.wait:
        print(f"card: would wait for the card for {args.who}: {blocked}.")
        return 0
    if blocked:
        raise refusal(blocked, args.who)
    running = cardshare.running_jobs(state)
    pending = waited_for(running, args)
    if pending:
        print(f"card: would reserve for {args.who} for {format_duration(args.duration)} {once_ended(pending)}; "
              f"{'it is' if len(pending) == 1 else 'they are'} left to run.")
    else:
        print(f"card: would reserve for {args.who} until {clock_time(now + args.duration)}. "
              f"{effect_on(running, args.who)}")
    say_if_stopping(folder, state)
    return 0


def effect_on(running, who):
    """What a reservation for who does to the jobs running, in words."""
    return " ".join(_effect_on_one(job, who) for job in running) or "Nothing is running."


def _effect_on_one(job, who):
    if job["stoppable"] and job["who"] != who:
        return (f"Job {job['id']} ({job['who']}) will be stopped and put back at the head of "
                "the queue.")
    return (f"Job {job['id']} ({job['who']}) cannot be stopped: the reservation waits for it to "
            f"end, by {clock_time(job['started'] + job['limit'])} at the latest.")


def command_release(folder, args, clock):
    """card release: end the reservation now; with --free, then empty the card."""
    if args.free and not folder.conf.get("FREE"):
        raise CardError("card: card.conf has no FREE: add a line FREE=THE COMMAND THAT EMPTIES "
                        "THE CARD")
    if args.dry_run:
        held = active_reservation(folder.load(), clock.now())
        print(f"card: would end the reservation for {held['who']}." if held
              else "card: the card is not reserved.")
        if args.free:
            print(f"card: would empty the card: {' '.join(shlex.quote(part) for part in folder.conf['FREE'])}")
        return 0
    with folder.changing(clock.now()) as state:
        held = active_reservation(state, clock.now())
        if held and args.who and held["who"] != args.who:
            raise CardError(f"card: the card is reserved for {held['who']}, not {args.who}: "
                            "nothing released.", 121)
        if held:
            end_reservation(state, clock.now())
        state["reservation"] = None
    print(f"card: the reservation for {held['who']} is ended." if held
          else "card: the card is not reserved.")
    if args.free:
        code, lines = run_setting(folder.conf["FREE"], "FREE")
        for line in lines:
            print(f"card: free: {line}")
        if code:
            raise CardError(f"card: the FREE command failed (exit {code}).", 126)
        print("card: the card is emptied (FREE ran).")
    return 0
