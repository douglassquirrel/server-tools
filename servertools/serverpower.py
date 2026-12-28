"""What vmiao-server and ning-server share: asking AWS or Nebius to start or to stop a server that costs money, waiting for it, and the end of the run.

From the asking on nobody may be told less than is known. A lost answer is no refusal, a look that fails is no end, and whatever ends the run then says that the server may be running, and costing. PLAN.md, Settled 347.

A run (awsserver.Run, nebiusserver.Run) gives: prog, provider, name, args, clock, no_room; describe(), ask_power(verb), would_cut_off(info), let_go().
"""
import contextlib
import sys
from datetime import datetime, timezone
from typing import NamedTuple

from servertools import stops

LOOK_EVERY = 6          # seconds between two looks at a server that starts or stops
WAIT = 600              # and for how long
LOOKS_FOR_LOST = 5      # looks that show whether a start or stop was taken though its answer was lost
AGAIN_AFTER = 60        # an unattended stop is asked again after this long
AGAIN_FOR = 600         # and for this long
ROOM_AFTER = 180        # a start for which there was no room is asked again after this long
ITSELF_FAILED = 184

WANTED = {"start": "running", "stop": "stopped"}
BEFORE = {"start": "stopped", "stop": "running"}
PASSING = {"start": ("pending", "starting"), "stop": ("stopping",)}


class Refused(Exception):
    """A failure of the command's own: its message for stderr and its exit code."""

    def __init__(self, message, code, reason=None, told=False):
        super().__init__(message)
        self.message = message
        self.code = code
        self.reason = reason   # a few words for the record, where the message is too long
        self.told = told       # the message itself says what may be running, and costing


class NoAnswer(Refused):
    """AWS or Nebius gave no answer to a call, or none that says whether it was done; `reason` is what is known of why."""


TAKEN, NO_ROOM, PASSES, REFUSED, LOST = "taken", "no room", "a refusal that passes", "refused", "lost"
SEEN = "seen"


class Answer(NamedTuple):
    """What came of asking to start or to stop: its kind, its words for the record, and the refusal to end with, if it is one."""
    kind: str
    words: str = ""
    refusal: Refused = None


class Record:
    """The day's record of what the command asked and did: appended only, a UTC time on each line."""

    def __init__(self, run):
        self.run = run
        self.path = run.settings["log"] / f"{run.files}-{utc(run.clock.now(), '%Y-%m-%d')}.log"
        self.failed = False
        run.record = self

    def line(self, words):
        """One line; nothing is asked without one, but once a start or a stop was asked for, a record that takes none is said and gone on without."""
        stamp = utc(self.run.clock.now(), "%Y-%m-%dT%H:%M:%SZ")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as record:
                record.write(f"{stamp} {self.run.name} {self.run.args.verb}: {words}\n")
        except OSError as error:
            what = f"{self.run.prog}: the record {self.path} cannot be written ({error.strerror or error}): "
            if self.run.asked is None:
                raise Refused(what + "check the log folder in the settings; nothing further was done", 179) from None
            if not self.failed:
                print(what + "going on without it", file=sys.stderr)
            self.failed = True


def utc(seconds, form):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime(form)


def say(record, words, shown=None):
    """A step: printed (as `shown`, if given) and recorded."""
    print(shown if shown is not None else words, flush=True)
    record.line(words)


def what_is_open(run):
    """What a run that ends now leaves open, in words, or None. run.taken is None while it is not known whether the asking was taken, False for a stop that was refused, and SEEN once the server was seen to have stopped."""
    if run.asked is None:
        return None
    look = f"look with  {run.prog} state"
    return {("start", None): f"it is not known whether {run.name} starts: it may be running, and costing: {look}",
            ("start", True): f"{run.name} was asked to start: it may be running, and costing: {look}",
            ("stop", None): f"it is not known whether {run.name} stops: it may still be running, and costing: {look}",
            ("stop", True): f"{run.name} was asked to stop, and was not seen to: it may still be running, and costing: {look}",
            ("stop", False): f"{run.name} was not stopped: it runs on, and costs"}.get((run.asked, run.taken))


def ask(run, record, verb):
    """Ask once to start or to stop the server; the Answer, recorded, and what it leaves open noted in the run."""
    before = run.asked, run.taken
    run.asked, run.taken = verb, None          # from here on, whatever happens
    try:
        answer = run.ask_power(verb)
    except Refused:          # the provider's program could not be started: nothing was asked
        run.asked, run.taken = before
        raise
    asked = f"asked {run.provider} to {verb} it"
    if answer.kind == TAKEN:
        run.taken = True
        say(record, f"{asked}: done", f"asked {run.provider} to {verb} {run.name}")
        return answer
    record.line({NO_ROOM: f"{asked}: {run.no_room} ({answer.words})", LOST: f"{asked}: no answer that says whether it was taken ({answer.words})"}.get(
        answer.kind, f"{asked}: refused {answer.words}"))
    if answer.kind != LOST and before != (verb, None):          # an earlier asking whose answer was lost may have been taken all the same
        run.asked, run.taken = (verb, False) if verb == "stop" else (None, None)
    return answer


def the_end_of(run, verb, answer):
    """What a run ends with whose asking was not taken, or not to anybody's knowledge."""
    return answer.refusal or NoAnswer(f"{run.prog}: {run.provider} did not answer when it was asked to {verb} {run.name} ({answer.words})", 174)


def seen_to(run, record, verb):
    """Whether the server is seen to start or to stop, though the answer to the asking was lost."""
    for _ in range(LOOKS_FOR_LOST):
        run.clock.sleep(LOOK_EVERY)
        with contextlib.suppress(Refused):
            state = run.describe()["state"]
            if state == WANTED[verb] or state in PASSING[verb]:
                run.taken = True
                say(record, f"{run.provider} did not answer, and {run.name} is {state}: going on")
                return True
    return False


def ask_start(run, record):
    """Ask to start the server; while there is no room for it, again every 3 minutes until --retry-minutes."""
    end = run.clock.now() + 60 * run.args.retry_minutes
    while True:
        answer = ask(run, record, "start")
        if answer.kind == TAKEN or (answer.kind == LOST and seen_to(run, record, "start")):
            return
        if answer.kind != NO_ROOM or run.clock.now() + ROOM_AFTER > end:
            raise the_end_of(run, "start", answer)
        print(f"{utc(run.clock.now(), '%H:%MZ')} {run.provider} has {run.no_room} for {run.name} yet: asking again in 3 minutes", flush=True)
        run.clock.sleep(ROOM_AFTER)


def ask_stop(run, record):
    """Ask to stop the server. An unattended stop, whose one OK is used and where nobody is there, is asked again each minute for ten, where no answer came or the refusal is one that passes."""
    end = run.clock.now() + (AGAIN_FOR if run.args.unattended else 0)
    while True:
        answer = ask(run, record, "stop")
        if answer.kind == TAKEN or (answer.kind == LOST and seen_to(run, record, "stop")):
            return
        if answer.kind == REFUSED or not wait_to_ask_again(run, end):
            raise the_end_of(run, "stop", answer)
        if run.taken:          # seen meanwhile
            return


def wait_to_ask_again(run, end):
    """Wait until an unattended stop may be asked for again: whether there is time left for it. Work that began meanwhile is not cut off; what cannot be told now is looked at a minute later."""
    while run.clock.now() + AGAIN_AFTER <= end:
        print(f"{utc(run.clock.now(), '%H:%MZ')} {run.name} is not stopped yet: asking {run.provider} again in a minute", flush=True)
        run.clock.sleep(AGAIN_AFTER)
        try:
            info = run.describe()
        except Refused:
            continue          # what runs there cannot be told: nothing is asked before it can
        if info["state"] == WANTED["stop"] or info["state"] in PASSING["stop"]:
            run.taken = True
            return True
        known, cut_off = run.would_cut_off(info)
        if known and cut_off:
            raise Refused(f"{run.prog}: an unattended stop would cut off {cut_off}, which began while it was asked: not asked again; the OK given ahead is used", 181)
        if known:
            return True
    return False


def wait_for(run, record, verb):
    """Look every 6 s, for up to 10 minutes, until the server runs (with an address) or is stopped; how it is then. A look that fails is passed over."""
    end, info, why, said = run.clock.now() + WAIT, None, None, False
    while True:
        run.clock.sleep(LOOK_EVERY)
        try:
            info = run.describe()
        except Refused as refused:
            info, why = None, refused.reason or refused.message.partition(": ")[2]
            if not said:
                say(record, f"{run.provider} could not be asked how {run.name} is ({why}): asking again")
            said = True
        state = info and info["state"]
        if state == WANTED[verb] and (verb == "stop" or info["address"]):
            if verb == "stop":
                run.taken = SEEN
            return info
        if state == BEFORE[verb] and run.clock.now() < end - WAIT + LOOKS_FOR_LOST * LOOK_EVERY:
            continue          # a look may lag behind the asking
        if info and state != WANTED[verb] and state not in PASSING[verb]:
            record.line(f"the server went {state}")
            raise Refused(f"{run.prog}: {run.name} is {state}, which was not expected: tell Squirrel", 176)
        if run.clock.now() >= end:
            break
    if info is None:
        record.line(f"not known how it is after 10 minutes ({why})")
        raise Refused(f"{run.prog}: {run.provider} could not be asked how {run.name} is, 10 minutes after it was asked to {verb} it: {why}", 176)
    if state == WANTED["start"] == WANTED[verb]:
        record.line("runs, with no public address after 10 minutes")
        raise Refused(f"{run.prog}: {run.name} runs, and costs, but had no public address after 10 minutes: look with  {run.prog} state", 176, told=True)
    words = "pending (starting)" if state == "pending" else state
    cost = "it may cost money once it runs" if verb == "start" else "it costs money until it has stopped"
    record.line(f"still {words} after 10 minutes")
    raise Refused(f"{run.prog}: {run.name} is still {words} after 10 minutes: look with  {run.prog} state; {cost}", 176, told=True)


def carry_out(prog, provider, verbs, args, new_run):
    """Run the verb of these arguments; its exit code. However it ends, refused, by Ctrl-C, by a closed window (SIGHUP), told to end (SIGTERM) or by an error of its own, what was asked for and not seen is said, and the run lets go of what it holds."""
    run, told = None, False
    with stops.ending_in_words(), stops.screen_may_go() if args.verb in WANTED else contextlib.nullcontext():
        try:
            run = new_run()
            return verbs[args.verb](run)
        except Refused as refused:
            words, code, told = refused.message, refused.code, refused.told
        except KeyboardInterrupt:
            words, code = f"{prog}: stopped before the end: what was asked of {provider} may still go on: look with  {prog} state", 130
        except Exception as error:
            if run is None or run.asked is None:
                raise
            words, code = f"{prog}: it failed itself ({type(error).__name__}: {error})", ITSELF_FAILED
        finally:
            stops.hear_no_more()
            if run is not None:
                run.let_go()
        left_open = None if run is None or told else what_is_open(run)
        with contextlib.suppress(OSError):          # a window that is gone hears nothing; the record does
            print(words, file=sys.stderr, flush=True)
            if left_open:
                print(f"{prog}: {left_open}", file=sys.stderr, flush=True)
        if left_open:
            run.record.line(f"ended ({code}): {left_open}")
    return code
