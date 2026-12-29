"""The card cleared after a job of `card run --free-after`, so that nothing of what it heard stays in the memory of a service: by the job's own card at its end, by the next job's where that one was killed, or by `card free`; and somebody's word that
it is to be let be. The note that keeps the queue closed meanwhile is cardtoclear.py's. PLAN.md, Settled 354."""
import os

from servertools import cardfree, cardstate, cardtoclear, typed
from servertools.cardbase import CardError, format_name_list, say


def after(folder, job, clock):
    """The job's command has ended, and its card has the queue still: clear the card, and say how that went. The job's own end stays as it is."""
    if not job.get("free_after"):
        return
    try:
        say(f"job {job['id']}: the card is cleared after it, as asked: {_stopped(_clear(folder, clock))}.")
    except CardError as failed:
        say(f"job {job['id']}: the card is NOT cleared after it: {_way_on(folder, failed)}")


def before(folder, number, clock):
    """This waiting job's card has taken it on to clear the card after another job, whose own card was killed."""
    label = folder.load()[cardtoclear.NOTE]["label"]
    try:
        say(f"job {number}: the card is cleared after {label}, as was asked for it: {_stopped(_clear(folder, clock))}.")
    except CardError as failed:
        say(f"job {number}: the card is NOT cleared after {label}: {_way_on(folder, failed)}")


def take(state):
    """Whether this process is to clear the card now: a job that asked for it has ended, nobody is at it, and it was not tried in vain."""
    note = cardtoclear.pending(state)
    if not note or note.get("failed") or _at_it(note):
        return False
    note["by"] = {"pid": os.getpid(), **cardstate.this_boot()}
    return True


def command_free(folder, args, clock):
    """card free: where the card is still to be cleared after a job, that, whoever waits, as nobody can start; else as ever."""
    if args.not_cleared:
        return _let_be(folder, args, clock)
    note = cardtoclear.pending(cardstate.looking(folder, clock.now()))
    if not note:
        return cardfree.command_free(folder, args, clock)
    if args.dry_run:
        print(f"card: would clear the card after {note['label']}: would stop {format_name_list(cardfree.loaded_names(folder)) if cardfree.loaded_names(folder) else 'nothing'}.")
        return 0
    with folder.changing(clock.now()) as state:
        note = cardtoclear.pending(state)
        if note and _at_it(note):
            raise CardError(f"card: {cardtoclear.why_waiting(state)}, by another card just now: wait for its end.", 121)
        if note:
            note.pop("failed", None)
            take(state)
    if note:
        try:
            print(f"card: the card is cleared after {note['label']}: {_stopped(_clear(folder, clock))}.")
        except CardError as failed:
            raise CardError(f"card: the card is NOT cleared after {note['label']}: {failed.message}. No other job starts.", 130) from None
    return cardfree.reserve_after(args, folder, clock) if args.reserve else 0


def _let_be(folder, args, clock):
    """Somebody's word that the queue goes on though the card was not cleared: kept with the job's end, under the name of who gave it."""
    if not args.who or args.reserve:
        raise CardError("card: free: --not-cleared needs --who NAME, whose word it is, and goes without --reserve.", 2)
    now = clock.now()
    with folder.changing(now) as state:
        note = cardtoclear.pending(state)
        if not note:
            raise CardError("card: free: nothing waits to be cleared: nothing was changed.", 121)
        if _at_it(note):
            raise CardError(f"card: free: {cardtoclear.why_waiting(state)}, by another card just now: wait for its end.", 121)
        names, why = sorted(state.get("loaded", {})), note.get("failed", "nobody tried")
        if not args.dry_run:
            for entry in state["ended"]:
                if entry["id"] == note["job"]:
                    entry["not_cleared"] = {"who": args.who, "at": now, "why": why, "services": names}
            del state[cardtoclear.NOTE]
    stays = f"{format_name_list(names)} {'stays as it is' if len(names) == 1 else 'stay as they are'}" if names else "what is on the card stays as it is"
    print(f"card: {'would be let be: ' if args.dry_run else ''}NOT cleared after {note['label']}, by {args.who}'s word: {stays}, and may still hold what the job heard. Other jobs start again.")
    return 0


def _at_it(note):
    """Whether another card process clears it now."""
    return bool(note.get("by")) and cardstate.still_here(note["by"])


def _clear(folder, clock):
    """Stop every loaded service, and take the note away; the names stopped. A CardError with why not, which the note then says."""
    try:
        names = cardfree.empty(folder, clock)
    except CardError as failed:
        why = failed.message.removeprefix("card: ")
        with folder.changing(clock.now()) as state:
            if state.get(cardtoclear.NOTE):
                state[cardtoclear.NOTE]["failed"] = why
                state[cardtoclear.NOTE].pop("by", None)
        raise CardError(why) from None
    with folder.changing(clock.now()) as state:
        state.pop(cardtoclear.NOTE, None)
    return names


def _stopped(names):
    return f"stopped {format_name_list(names)}" if names else "nothing was loaded"


def _way_on(folder, failed):
    return (f"{failed.message}. What it used may still hold what the job heard, and no other job starts: {typed.card(folder.path, 'free')}, once that is mended; "
            "or free --not-cleared --who NAME, which leaves it as it is.")
