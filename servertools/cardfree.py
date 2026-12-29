"""card free: stop every loaded service so that the card is empty (film-director-tools' Request 29; PLAN.md "card free")."""
import argparse
import contextlib

from servertools.cardbase import (
    CardError,
    clock_time,
    format_duration,
    format_name_list,
    run_setting,
)
from servertools.cardload import (
    STOP_LIMIT,
    _read_memory,
    is_loaded,
    stop_service,
)
from servertools.cardreserve import command_reserve
from servertools.cardservices import get_services_list, loaded_and_faulty
from servertools.cardstate import (
    active_reservation,
    end_reservation,
    looking,
)

EMPTY = 500                  # MiB in use, at most, on a card that is called free
FREEING = "card free"        # whose the card is while services are being stopped: nobody's name, so no job of anybody's starts meanwhile


@contextlib.contextmanager
def _kept_for_the_freeing(folder, number, clock):
    """The card reserved for the freeing itself while `number` services are stopped, which may take minutes: looked at and reserved under one lock, so that no job comes in between, and let go however the block ends. A CardError if the card is not free any more."""
    now = clock.now()
    with folder.changing(now) as state:
        _refuse_if_busy(state, clock)
        state["reservation"] = {"who": FREEING, "until": now + number * STOP_LIMIT + 60}
        state["reservation_since"] = now

    try:
        yield
    finally:
        with folder.changing(clock.now()) as state:
            res = state.get("reservation")
            if res and res.get("who") == FREEING:
                end_reservation(state, clock.now())
                state["reservation"] = None


def _refuse_wrong_use(folder, args):
    """Refuse --who without --reserve, and a card.conf that names no services."""
    if args.who and not args.reserve:
        raise CardError("card: free: --who needs --reserve: it names who the card is reserved for.", 2)
    if "SERVICES" not in folder.conf:
        raise CardError("card: card.conf has no SERVICES folder, so card knows no service and cannot free the card: add a SERVICES line.", 121)


def _dry_free(folder, args, names, faulty):
    """What a real run would do; a CardError if it would not free the card, as something loaded cannot be stopped."""
    if faulty:
        if names:
            _say_dry_run(argparse.Namespace(reserve=None), folder, names)
        raise CardError(f"card: {'; '.join(faulty)}: the card would not be free", 130)
    return _say_dry_run(args, folder, names)


NOT_KNOWN = "whether the card is free is not known: MEMORY cannot be read."
LETS_GO = 10                 # seconds that a service's memory may take to go once its STOP has ended


def loaded_names(folder):
    """The names of the services that are loaded and that card can stop."""
    return [name for name, _ in _loaded_services(folder, folder.load())[0]]


def empty(folder, clock):
    """Stop every loaded service, with no word on stdout, which is a job's own; the names stopped. A CardError with all that is not as it should be: one that does not stop, one that card cannot stop, memory that is held still."""
    services, faulty = _loaded_services(folder, folder.load())
    wrong = [words.removeprefix("card: ") for words in _stop_all(folder, services, clock, tell=lambda _: None)] + faulty
    held = "" if wrong or not folder.conf.get("MEMORY") else _held_still(folder, clock)
    if wrong or held:
        raise CardError(f"card: {'; '.join(wrong) or held}", 130)
    return [name for name, _ in services]


def _held_still(folder, clock):
    """What memory of the card is in use some seconds after the stops, in words; "" where it is empty."""
    for look in range(LETS_GO + 1):
        used = _read_memory(folder.conf["MEMORY"])[0]
        if used is not None and used <= EMPTY:
            return ""
        if look < LETS_GO:
            clock.sleep(1)
    return NOT_KNOWN.rstrip(".") if used is None else f"{int(used)} MiB are still in use after the stops (more than {EMPTY} MiB)"


def command_free(folder, args, clock):
    """card free [--dry-run] [--reserve DURATION] [--who NAME]: refuse while a job runs or waits or the card is reserved; else stop every loaded service and say so."""
    _refuse_wrong_use(folder, args)
    state = looking(folder, clock.now())
    _refuse_if_busy(state, clock)

    services, faulty = _loaded_services(folder, state)
    names = [name for name, _ in services]

    if not names and not faulty:
        _refuse_if_held(folder)
    if args.dry_run:
        return _dry_free(folder, args, names, faulty)

    if not names and not faulty:
        print("card: nothing is loaded: the card is free.")
        return reserve_after(args, folder, clock) if args.reserve else 0

    _say_memory(folder, "before")
    with _kept_for_the_freeing(folder, len(services), clock):
        failures = _stop_all(folder, services, clock)
    used_after = _say_memory(folder, "after")

    _check_outcome(folder, failures, used_after, names)
    if faulty:
        raise CardError(f"card: {'; '.join(faulty)}: the card is not free{f', though card stopped {format_name_list(names)}' if names else ''}", 130)

    print(f"card: the card is free: stopped {format_name_list(names)}.")
    return reserve_after(args, folder, clock) if args.reserve else 0


def reserve_after(args, folder, clock):
    """Call command_reserve with appropriate namespace."""
    who = args.who or folder.conf.get("OWNER", "?")
    ns = argparse.Namespace(who=who, duration=args.reserve, dry_run=False, wait=False, after_current=False)
    return command_reserve(folder, ns, clock)


def _check_outcome(folder, failures, used_after, names):
    """Raise CardError if stops failed, or memory is still high or cannot be read."""
    if failures:
        msg = " ".join(failures) + " The card may not be empty."
        raise CardError(msg, 130)

    if used_after is None and folder.conf.get("MEMORY"):
        raise CardError(f"card: {format_name_list(names) or 'nothing'} {'were' if len(names) > 1 else 'was'} stopped, but {NOT_KNOWN}", 130)
    if used_after is not None and used_after > EMPTY:
        raise _not_free(folder, f"card: the card is not free: {used_after} MiB are still in use after the stops (more than {EMPTY} MiB).")


def _refuse_if_held(folder):
    """Raise CardError if the card's memory is in use though no service is known to be loaded: one that was taken off the record, or a program that card did not start."""
    command = folder.conf.get("MEMORY")
    used = _read_memory(command)[0] if command else None
    if used is None and command:
        raise CardError(f"card: nothing is loaded that card knows of, and {NOT_KNOWN}", 130)
    if used is not None and used > EMPTY:
        raise _not_free(folder, f"card: nothing is loaded that card knows of, and the card is not free: {used} MiB are in use (more than {EMPTY} MiB).")


def _not_free(folder, words):
    """The error for a card that is not free, with who holds it where HOLDERS says so."""
    holders_cmd = folder.conf.get("HOLDERS")
    if holders_cmd:
        code, lines = run_setting(holders_cmd, "HOLDERS")
        if code == 0 and lines:
            words = "\n".join([words, "Held by:", *lines])
    return CardError(words, 130)


def _stop_all(folder, services, clock, tell=print):
    """Stop each service, remove from record on success, return failure messages."""
    failures = []
    for name, service in services:
        try:
            stop_service(service)
            with folder.changing(clock.now()) as state:
                state.setdefault("loaded", {}).pop(name, None)
            tell(f"card: stopped {name}.")
        except CardError as e:
            failures.append(e.message)
    return failures


def _say_memory(folder, when):
    """Print memory usage line if MEMORY set, return used MiB int or None."""
    cmd = folder.conf.get("MEMORY")
    if not cmd:
        return None
    used, total = _read_memory(cmd)
    if used is None:
        return None
    print(f"card: memory in use {when}: {int(used)} MiB of {int(total)} MiB.")
    return int(used)


def _say_dry_run(args, folder, names):
    """Print dry run message and return 0."""
    if names:
        print(f"card: would stop {format_name_list(names)}.")
    else:
        print("card: nothing is loaded: the card is free.")

    if args.reserve:
        who = args.who or folder.conf.get("OWNER", "?")
        dur = format_duration(args.reserve)
        print(f"card: would reserve the card for {who} for {dur}.")
    return 0


def _loaded_services(folder, state):
    """Return (sorted list of (name, service) for loaded usable services, what is loaded and cannot be stopped, in words)."""
    usable, unusable, error = get_services_list(folder)
    if error:
        raise CardError(error.message, 130)
    record = state.get("loaded", {})
    found = []
    for service in sorted(usable, key=lambda s: s["name"]):
        name = service["name"]
        if is_loaded(name, record, service):
            found.append((name, service))
    return found, loaded_and_faulty(record, usable, unusable)


def _refuse_if_busy(state, clock):
    """Refuse with exit 121 if a job is running/waiting or card is reserved."""
    jobs = state.get("jobs", [])
    for job in jobs:
        status = job.get("state", "")
        if status == "running":
            who = job.get("who", "?")
            raise CardError(f"card: the card is not free: job {job['id']} ({who}) is running: nothing was stopped.", 121)
        elif status == "waiting":
            who = job.get("who", "?")
            raise CardError(f"card: the card is not free: job {job['id']} ({who}) is waiting: nothing was stopped.", 121)

    res = active_reservation(state, clock.now())
    if res:
        until = clock_time(res["until"])
        who = res.get("who", "?")
        raise CardError(f"card: the card is reserved for {who} until {until}: nothing was stopped.", 121)
