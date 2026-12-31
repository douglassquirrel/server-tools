"""cleanroom close: a private drive closed in one of three ways, so that nothing runs on it, its logs are whole, and it is locked before anyone is told to unplug it. What is mounted from the
drive is read from the machine, never from notes of ours, so a session that went badly can be closed too. PLAN.md, Settled 183."""
import contextlib
import os
from time import monotonic, sleep

from servertools import (
    cardapart,
    cardstate,
    cleanroomchecks,
    cleanroomlog,
    cleanroomquiet,
    cleanroomservices,
    cleanroomsteps,
    cleanroomstopwords,
    leakcheck,
    typed,
    workbackup,
)
from servertools.cardbase import format_name_list
from servertools.cardstate import label
from servertools.cleanroomchecks import at
from servertools.drivemarks import BACKING, CLOSING, OPENED
from servertools.serverreadonly import Failed, Machine
from servertools.stops import (
    hear_stops,
    holding_stops,
    ignore_stops,
    stopping_once,
)

LISTED = 20                                     # files of the machine's that are named when the session changed them
HOLD = "24h"                                    # for how long the card is held at most while its last job ends
LOCK_TRIES = 10                                 # looks at card's lock, a second apart, by the one process that is asked; card itself holds it for a moment
CARD_IN_ALL = 600                               # seconds that card's answers may take in one closing, the stops of its services apart
QUICK = 5                                       # seconds within which the look at its jobs, made each second while one runs, is no time that card takes
NOT_ASKED = "so card's jobs were not looked at, and none of its services was stopped"
SOME_STOPPED = "not every service of card's may be stopped"
OFF = "shut the machine down: once it is off, the drive is locked"
OR_OFF = f"; if it says the same again, {OFF}"          # after a fault that may come back each time
AGAIN = f"and close again, or {OFF}"                    # after a program that has to be ended: not everybody at the screen can
# how the closing of one drive ended; UNASKED: card was not asked, or not to the end, so its services may still run
WELL, UNSURE, UNASKED, GONE, HELD = "closed", "closed, but not all is known to be well", "closed, without card", "pulled out", "pulled out, and unlocked still"
PULLED_OUT = (GONE, HELD)
MARKS_STAY = "the marks of an open drive stay until it is locked, or the restart, so that nothing starts beside it"
RUN_ON = "ard's services may still run with what they read: restart the machine now, before anybody uses it"


FLAGS = {"plain": (), "when done": ("--when-done",), "stop now": ("--stop-now",)}


class StaysOpen(Exception):
    """The drive is as open as it was: why, in words; whether somebody stopped the closing by hand; and whether it was not looked at if a stop of the machine is planned, which is said last, once for all drives."""

    def __init__(self, words, by_hand=False, not_looked=False):
        super().__init__(words)
        self.by_hand, self.not_looked = by_hand, not_looked


class NotLocked(Exception):
    """The closing stopped half way: why, in words."""


class _PulledOut(Exception):
    """The drive is there no more."""


def _mounts_of(code, place):
    """Where a drive is mounted, in the order it was, with the overlay whose layer lies on it."""
    machine = Machine()
    found = [where for device, where, _, _ in machine.mounts if device == f"/dev/mapper/{code}"]
    if cleanroomchecks.has_overlay(machine, place):
        found += [*(where for _, where, _, _ in machine.mounts if where == cleanroomsteps.LOWER), cleanroomchecks.WORK]
    return found


class _Closing:
    """One closing of the drive that is open."""

    def __init__(self, code, place, say, quiet):
        self.code, self.place, self.words, self.quiet = code, place, say, quiet      # quiet: told of each step that is done
        self.heard = quiet.heard
        self.mounted = _mounts_of(code, place)
        over = cleanroomchecks.WORK in self.mounted
        self.card_unasked = False                                    # its services may run on then, with what they read in memory
        try:
            settings = cleanroomchecks.read_settings()
        except Failed as failed:
            settings = cleanroomchecks.Settings(None, [])
            self.card_unasked = True
            say(f"{failed}: {NOT_ASKED}")
        if over and not settings.card and not self.card_unasked:
            self.card_unasked = True
            say(f"{cleanroomchecks.NO_CARD}: {NOT_ASKED}")
        self.card_path = settings.card
        self.card = settings.card if over else None
        self.card_time = CARD_IN_ALL
        self.held_card, self.services, self.stopping = None, [], []   # held_card: how sure it is that the card is reserved, in words; None: it is not. stopping: the service whose STOP had begun
        self.notes_failed, self.passed = False, set()                # passed: the numbers of jobs that wait, and that card cannot take off its queue
        self.stop_stands = self.stop_not_known = False               # a planned stop of the machine that could not be called off for want of room for card's notes; card did not say whether one is planned
        self.called_off = None                                       # the planned stop that card was asked to call off: after which job, whose, and why it could not, "" if it was
        self.services_stopped = not over                             # card's are all known to be stopped; without the drive's layer it is a backup, which stopped them itself, or a closing before this one kept what it knew (note_card)
        self.programs_stopped = self.log_moved = self.unwritten = False          # unwritten: not all that was written reached the drive
        self.log_whole = True
        self.below, self.only_stand = [], set()                      # as last looked at: who stands below the drive's layer, and is passed over; the numbers of those that only stand on the drive

    def say(self, line):
        self.words(line)
        self.heard()

    def gone(self):
        """Whether the drive is there no more. If that cannot be told it counts as there: the last look, for drives under other names, asks the same program, and then says that nothing may be unplugged."""
        try:
            return not cleanroomchecks.is_there(self.code)
        except Failed:
            return False

    # What still runs

    def _ask(self, question, *more, free=0):
        """Ask card something, as long as its answers have not taken their time in all: each is a process of the account's, which may be slow on purpose, and at the end nobody can stop us by hand. free: seconds that are not counted."""
        if self.card_time <= 0:
            raise cardapart.CardUnusable(f"card is not asked any more, as its answers took over {CARD_IN_ALL // 60} minutes in all")
        begun = monotonic()
        try:
            return question(self.card, *more)
        finally:
            self.card_time -= max(0, monotonic() - begun - free)

    def jobs(self):
        """The jobs that run or wait; none where card is not asked any more, which says nothing of them: self.card is None then."""
        try:
            return [job for job in self._ask(cardapart.jobs_of, free=QUICK) if job["id"] not in self.passed] if self.card else []
        except cardapart.CardUnusable as failed:
            self._without_card(failed)
            return []

    def _without_card(self, why):
        """Card is not asked any more: a card.conf or a state.json that cannot be used, or a card that gives no answer, keeps no drive open. Whatever still uses the drive does, whoever started it."""
        self.card, self.card_unasked = None, True
        under_way = "".join(f"; {name} {cleanroomsteps.MAY_BE_STOPPED}" for name in self.stopping)
        self.say(f"{why}: {SOME_STOPPED if self.services or self.stopping else NOT_ASKED}{under_way}")

    def others(self):
        """The programs, but for our own, that have anything of the drive open, or stand in it. Who stood in the work disk before the opening stands below the drive's layer: the shell that `open` was typed in, say."""
        self.below = [holder for holder in cleanroomchecks.standing(cleanroomchecks.WORK) if cleanroomchecks.stands_below(holder)] if cleanroomchecks.WORK in self.mounted else []
        stand = [holder for top in self.mounted for holder in cleanroomchecks.standing(top) if holder not in self.below]
        busy = [holder for top in self.mounted for holder in (*cleanroomchecks.with_files_open(top, writing=False), *cleanroomchecks.running_from(top))]
        self.only_stand = {holder[0] for holder in stand} - {holder[0] for holder in busy}
        found = {(holder[0], holder[2]): holder for holder in (*busy, *stand)}
        return [holder for _, holder in sorted(found.items()) if not holder[3].startswith(cleanroomchecks.OWN_GROUPS)]

    def _in_words(self, held):
        """These programs and what they hold, and for each that only stands there how it leaves."""
        return "; ".join(cleanroomchecks.in_words([holder]) + (cleanroomchecks.way_out(holder) if holder[0] in self.only_stand else "") for holder in held)

    def _not_from_within(self, way):
        """A StaysOpen where our own line stands on the drive, as where somebody types ./cleanroom in the release's folder in the midst of a session: the unmounting would fail, and --when-done would wait for us ourselves."""
        ours = cleanroomchecks.own_line()
        here = [holder for top in self.mounted for holder in cleanroomchecks.standing(top) if holder[0] in ours and not (top == cleanroomchecks.WORK and cleanroomchecks.stands_below(holder))]
        line = typed.line("cleanroom", "close", *FLAGS[way])
        if here and {holder[0] for holder in here} <= cleanroomchecks.moved_by_cd(ours):
            raise StaysOpen(f"this shell stands on the drive ({here[0][2]}): type cd / first, and then {line}")
        if here:
            outermost_first = sorted(here, key=lambda holder: -ours.index(holder[0]))
            raise StaysOpen(f"what this was typed in stands on the drive, and cd / would move one shell alone: {cleanroomchecks.in_words(outermost_first)}: type exit until only the first of them is left, and cd / there; "
                            f"end it if it is no shell (tmux: exit in each of its windows); and then, in a shell outside {cleanroomchecks.WORK}, {line}, or {OFF}")

    # Card's own notes never decide whether a drive is locked: on a full drive none can be written

    def _not_written(self, error):
        if not self.notes_failed:
            self.notes_failed = True
            self.say(f"card's notes on {self.code} could not be written ({error})")

    def _card_can_be_asked(self):
        """Whether card's lock is free within some seconds. A card process that stands still (paused by hand, say) may hold it for good: it is said then who does, instead of waiting until card's time is over."""
        return self._ask(cardapart.lock_is_free, LOCK_TRIES)

    def _card_answers(self):
        """Whether card can be asked now. Where another keeps its lock it is not asked any more, as where its card.conf cannot be used. Whoever keeps the lock has a file of the drive open, so `others` finds it."""
        try:
            if self.card and not self._card_can_be_asked():
                held = [f"{name} ({number})" for number, name, _, _ in cleanroomchecks.with_files_open(f"{self.card}/lock", writing=False)]
                who = "another program" if not held else held[0] if len(held) == 1 else f"one of {format_name_list(held)}"
                self._without_card(f"card cannot be asked, as {who} keeps its lock")
        except cardapart.CardUnusable as failed:
            self._without_card(failed)
        return self.card is not None

    def _ask_to_stop(self, job):
        """Have card stop a job, or take it off its queue, without waiting for that; whether it could be asked."""
        if not self._card_answers():
            return False
        try:
            self._ask(cardapart.ask_stop, job["id"])
        except cardapart.CardUnusable as failed:
            self._without_card(failed)
            return False
        except cardapart.Unwritten as error:
            there = any(other["id"] == job["id"] for other in self.jobs())           # else it has ended by itself meanwhile
            if there:
                self._not_written(error)
            return not there and self.card is not None           # where card gave no answer to that, nobody knows
        return True

    def hold_card(self):
        """Keep card from starting anything new: what runs is let finish, and the card is then its owner's."""
        if not self._card_answers():
            return
        self.held_card = "is still"          # before it is asked: a stop may come when it is done and nobody has said so
        try:
            if not self._ask(cardapart.reserve, HOLD):
                self.held_card = None
                self.say("card did not let itself be reserved for this closing (somebody else has reserved it, it seems): a job of theirs may still start")
        except cardapart.Unwritten as error:
            self.held_card = None
            self._not_written(error)
        except cardapart.CardUnusable as failed:
            self.held_card = "may still be"
            self._without_card(failed)

    def let_card_go(self):
        """The reservation is kept on the drive: the next session must not begin with it."""
        if not self.held_card:
            return
        held, self.held_card = self.held_card, None
        try:
            if self.card and not self.stop_stands and self._card_can_be_asked() and self._ask(cardapart.release):
                return
        except cardapart.Unwritten as error:
            self._not_written(error)
        except cardapart.CardUnusable as failed:         # where nothing is heard any more: it is not waited for longer than its time
            self.say(str(failed))
            held = "may still be"
        first = f"{typed.card(self.card_path, 'cancel-stop')} first, or the machine's planned stop comes at once; then " if self.stop_stands else ""
        self.say(f"the card {held} reserved on {self.code}, for 24 hours at most: {first}{typed.card(self.card_path, 'release')} frees it")

    def drop_waiting(self):
        """Take the jobs that wait off the queue."""
        for job in self.jobs():
            if job["state"] == "waiting" and self._ask_to_stop(job):
                self.say(f"{label(job)} was waiting, and is taken off the queue")
            elif not self.card:
                return                   # it is not asked any more, which is said: there may be thousands of these
            elif job["state"] == "waiting":
                self.passed.add(job["id"])
                self.say(f"{label(job)} was waiting, and card cannot take it off its queue: it is passed over")

    def stop_jobs(self):
        """Stop the jobs that run, and wait for their end: with a wait of our own, which hears a stop."""
        jobs = self.jobs()
        for job in jobs:
            if not self._ask_to_stop(job):
                raise StaysOpen(f"{label(job)} runs, and card cannot ask it to stop: end it by hand, {AGAIN}")
        self._wait(self.jobs, lambda left: ", ".join(map(label, left)), f"; if it does not end within some minutes, {OFF}")
        for job in jobs:                 # no answer is not the answer that none runs
            self.say(f"{label(job)} is stopped" if self.card else f"whether {label(job)} has ended is not known")

    def call_stop_off(self):
        """Call off a stop of the machine that was planned in this session (card stop-after): with no job left it comes as soon as the closing is over, and if the drive stays open then, with the drive open. A plan that could not be taken away is
        held back by our mark (cardstate.drive_is_closing), and by the reservation, which is kept then."""
        if not self.card and not self.card_unasked:
            return
        unwritten, planned = None, self._planned()
        self.stop_not_known = not self.card
        if not planned:                      # none can come that is planned from now on: our mark holds it back, and where the drive stays open it is asked for again
            return
        number, who = planned
        self.say(f"the machine's stop that is planned after job {number} ({who}) is being called off: Ctrl-C is heard once card has answered (three minutes at most)")
        with holding_stops():                # once card is asked to call it off, a Ctrl-C waits for its answer, for which it has a limit of time: else nobody knows whether the plan is gone
            try:
                self.called_off = self._ask(cardapart.call_stop_off)
            except cardapart.Unwritten as error:
                self.stop_stands = True
                self._not_written(error)
                unwritten = error
            except cardapart.CardUnusable as failed:
                self._without_card(failed)
            self.stop_not_known = not self.card
            if self.called_off:
                number, who, why = self.called_off
                how = (f"could not be called off, so the machine may go off in the midst of the closing: {why}" if why else
                       "is called off, as it would have come in the midst of the closing: stop the machine yourself once the drive is unplugged, if it is wanted still")
                self.say(f"the machine's stop that was planned after job {number} ({who}) {how}")
        if unwritten:
            self._name_the_stop(unwritten)

    def _planned(self):
        """The stop that is planned, as card says; None if none is, or card is not asked any more."""
        try:
            return self._ask(cardapart.planned_stop) if self._card_answers() else None
        except cardapart.CardUnusable as failed:
            self._without_card(failed)
            return None

    def _name_the_stop(self, error):
        """Say which stop stands, as card could not write that it is called off. A plan may be there or not, for all that a full drive tells: so it is asked for."""
        planned = self._planned()
        if planned:
            number, who = planned
            self.say(f"the machine's stop that is planned after job {number} ({who}) could not be called off, as card's notes cannot be written ({error}): it is held back until the closing is over. "
                     f"If the drive stays open, it may come at any moment from then on: make room, and type {typed.card(self.card, 'cancel-stop')}. If the server was asked to stop already, call that off now, in another window: sudo shutdown -c")

    def stop_services(self):
        if self._card_answers():
            try:
                cardapart.stop_services(self.card, self.services, self.stopping)
                self.services_stopped = True
            except cardapart.Unwritten as stopped:           # all are stopped, and that could not be noted
                self.services_stopped = True
                self.say(str(stopped))
            except cardapart.ServicesLeft as left:
                self.card_unasked = True
                self.say(str(left))
            except cardapart.ServicesUnlistable as failed:
                self.card_unasked = True
                self.say(f"the card's services could not be listed, so none was stopped by cleanroom: {failed}")
            except cardapart.CardUnusable as failed:
                self._without_card(failed)

    # The three ways to an empty drive

    def empty(self, way):
        """See that nothing runs on the drive, in the way asked for; a StaysOpen if something does."""
        self._not_from_within(way)
        if way == "plain":                   # what refuses it is looked for before the mark: who sees the mark ends its own work, and that would be for nothing
            self._no_job()
            self._no_others_than_services()
        self._mark()
        if way == "plain":
            self._no_job()                   # one that began meanwhile
        else:
            self.hold_card()
            self.drop_waiting()
        if way == "stop now":
            self.stop_jobs()
        if way == "when done":
            self._wait(self.jobs, lambda jobs: ", ".join(map(label, jobs)))
        self.call_stop_off()
        self.stop_services()
        if way == "when done":
            self._wait(self.others, self._in_words, which=lambda held: sorted({(number, name) for number, name, _, _ in held}))     # a program that opens one file after another is said once
        self._nothing_open(self.others())

    def _no_job(self):
        jobs = self.jobs()
        if jobs:
            words = ", ".join(f"{label(job)} {'runs' if job['state'] == 'running' else 'waits'}" for job in jobs)
            raise StaysOpen(f"{words}: let {'it' if len(jobs) == 1 else 'them'} end, or close with --when-done or --stop-now")

    def _nothing_open(self, held, more=""):
        if held:
            raise StaysOpen(f"in use by {self._in_words(held)}: end it, {AGAIN}{more}")

    def _no_others_than_services(self):
        """A StaysOpen if a program has anything of the drive open that is no service of card's: those are stopped later. Where card is not asked none is stopped, so any program refuses it. A service that runs in no group of its own cannot be told from others: with SCOPE in card.conf that is not usual, and
        whatever is found refuses it; without SCOPE no service has one, so the closing goes on, and what that may end is said."""
        if not self.card:
            self._nothing_open(self.others())
            return
        if not cleanroomservices.none_of_cards(self.others()):
            return
        try:
            scoped, running = self._ask(cardapart.running_services)
        except cardapart.CardUnusable as failed:
            self._without_card(failed)
            self._nothing_open(self.others())
            return
        mixed = sorted(set(running) - cleanroomservices.with_groups())
        if mixed and not scoped:
            self.say(cleanroomservices.cannot_be_told(mixed))
            return
        self._nothing_open(cleanroomservices.none_of_cards(self.others()), cleanroomservices.if_a_services(mixed) if mixed else "")          # looked at again: card may have taken its time

    def _mark(self):
        """Mark that the drive is being closed, and by which process, for the words where one was cut off; that it could not be marked keeps no drive open."""
        try:
            cleanroomsteps.write(CLOSING, f"{self.code}\n{os.getpid()} {cardstate.boot_id()}\n")
        except Failed as failed:
            self.say(f"{failed}: programs that look for it may start something new, and a stop of the machine that is planned may come in the midst of the closing")

    def _wait(self, ask, words, way_on="", which=None):
        """Wait until there is nothing left of what is asked for, saying what it is each time that changes (which: what counts as a change; by default the words), and the way on
        if it never ends; a _PulledOut if the drive goes meanwhile."""
        said = None
        while True:
            left = ask()
            if not left:
                return
            if (which or words)(left) != said:
                said = (which or words)(left)
                self.say(f"waiting for {words(left)} to end; Ctrl-C leaves the drive open{way_on}")
            sleep(1)
            self.heard()
            if self.gone():
                raise _PulledOut
            if ask == self.jobs:
                self.drop_waiting()

    def give_up(self):
        """Leave the drive open, with work able to go on; what is to be said last of a planned stop of the machine, "" if there is nothing. It raises nothing: that the drive is open must still be said."""
        may_come = self._stop_that_may_come()
        steps = [self.let_card_go, lambda: at(CLOSING).unlink(missing_ok=True)]
        if may_come:
            steps.append(lambda: self.say(may_come))          # the first of them, as the last is done first: without the mark and the reservation the stop may come there and then
        left = cleanroomsteps.undo(steps)
        if left:
            self.say(f"not all could be put back: {'; '.join(left)}")
        return may_come or (cleanroomstopwords.called_off(*self.called_off) if self.called_off else "")

    def without_overlay(self):
        """Whether card's queue in force is the machine's own, as the drive's is not laid over it: that one is not asked."""
        return bool(self.card_path) and cleanroomchecks.WORK not in self.mounted

    def stop_asked_for(self):
        """What is to be said of a stop of the machine where the closing went on and did not end well: only one that was asked for already can come then, as the mark is there still; "" if none can."""
        if self.called_off and self.called_off[2]:
            return cleanroomstopwords.called_off(*self.called_off)
        return cleanroomstopwords.NOT_KNOWN_CLOSED if self.stop_not_known else ""

    def _stop_that_may_come(self):
        """What a person must know of a stop of the machine that may come, now that the drive stays open: one that could not be called off, and one that stands, or may be planned; "" if none may. It is asked for though one was called off: that may be long ago, and nothing keeps a new plan away."""
        if not self.card and not self.card_unasked:
            return ""
        old = self.called_off if self.called_off and self.called_off[2] else None
        words = [cleanroomstopwords.called_off(*old)] if old else []
        planned = None
        try:
            if self.card:
                planned = self._ask(cardapart.planned_stop)
        except Exception as error:  # noqa: BLE001
            self._without_card(cleanroomsteps.in_plain_words(error))
        if not self.card:
            words.append(cleanroomstopwords.not_known(self.card_path))
        elif planned and not (old and planned == old[:2]):          # that one is named already, with the line for a stop that was asked for
            words.append(cleanroomstopwords.stands(planned, self.card, self.notes_failed))
        return ". ".join(words)

    # Closed

    def shut(self):
        """Write all out, stop our own programs, move the log off the drive, write out what came since, unmount and lock it; a _PulledOut if it is gone by then."""
        self._write_out()                # first: the steps after it may take minutes, and whoever switched the machine off meanwhile would lose the work
        self.let_card_go()
        self._stop_programs()
        if not self.log_moved:
            self.log_whole = cleanroomlog.is_whole(self.say)
        self._move_log()
        self._changed()
        self._write_out()
        if cleanroomchecks.WORK in self.mounted:
            cleanroomsteps.note_card(self.card_unasked)          # with the drive's layer off /data/work a closing that has to be made again finds no session, and no card to ask
        while len(self.mounted) > 1:
            cleanroomsteps.umount(self.mounted[-1])
            self.mounted.pop()           # at once: under the overlay is the machine's own /data/work, which `let_go` must not take away
            self.heard()
        cleanroomsteps.umount(self.place)
        self.mounted = []
        if self.gone():
            raise _PulledOut
        cleanroomsteps.lock(self.code)

    def _write_out(self):
        """What did not reach the drive is said, and does not keep it open: trying again would not bring it there."""
        try:
            with self.quiet.writing():
                cleanroomsteps.write_out(self.place)
        except Failed as failed:
            if self.gone():
                raise _PulledOut from None
            if self.unwritten:
                return
            self.unwritten = True
            self.say(cleanroomsteps.not_reached(self.code, failed))

    def _changed(self):
        """Say which of the machine's own files the session changed or deleted: the drive's version of them hides the machine's until it is taken off the drive. It only tells, so no fault of it keeps the drive open."""
        try:
            changed, deleted = cleanroomsteps.changed_in_session(self.place, self.card_path)
        except Exception as error:  # noqa: BLE001
            self.say(f"which of the machine's own files this session changed cannot be told: {cleanroomsteps.in_plain_words(error)}")
            return
        found = [*(f"{name} (changed)" for name in changed), *(f"{name} (deleted)" for name in deleted)]
        if found:
            more = f", and {len(found) - LISTED} more" if len(found) > LISTED else ""
            self.say(f"the machine's own files that this session changed or deleted (the drive's version hides the machine's until it is taken off the drive): {', '.join(found[:LISTED])}{more}")

    def _stop_programs(self):
        """Stop the programs of server-boot's, unless that is done."""
        if self.programs_stopped:
            return
        units = cleanroomsteps.running_programs()
        cleanroomsteps.stop_programs(units)
        self.programs_stopped = True
        stopped = [*(f"the card's service {name}" for name in self.services), *map(cleanroomsteps.program_name, units)]
        if stopped:
            self.say(f"stopped: {', '.join(stopped)}")

    def _move_log(self):
        """Move the command log off the drive, unless that is done."""
        if self.log_moved:
            return
        cleanroomsteps.log_to_memory(self.say)
        self.log_moved = True

    def let_go(self):
        """What can be done for a drive that is no longer there: every step that can be taken, whatever fails; what could not be done, in words."""
        steps = [self.let_card_go, self._stop_programs, self._move_log, *(lambda where=where: cleanroomsteps.let_go_of(where) for where in reversed(self.mounted)), lambda: cleanroomsteps.lock(self.code)]
        return cleanroomsteps.undo(steps[::-1])


def leak_check(codes, say):
    """Say what was written to the machine's own disks while these drives were open; whether nothing was, and that is known."""
    were = f"{format_name_list(codes)} {'was' if len(codes) == 1 else 'were'}"
    try:
        since = at(OPENED).stat().st_mtime
    except OSError as error:
        say(f"leak check: NOT made: {OPENED} cannot be read ({error.strerror}), so it is not known since when to look")
        return False
    if all(line.endswith(cleanroomchecks.SINCE_WHEN) for line in cleanroomchecks.opened_marks()):
        say(f"leak check: NOT made: nobody noted when {were} opened (by hand?), so it is not known since when to look")
        return False
    try:
        private = [place for _, place in cleanroomchecks.all_open(Machine()) if place]          # one that would not be let go is no disk of the machine's own
        found, unread = leakcheck.written_since(since, private)
        notes, unknown = leakcheck.not_told(private)
    except Exception as error:  # noqa: BLE001 (the drives are locked already: what is left must still be done and said)
        say(f"leak check: NOT made: {error if isinstance(error, leakcheck.Refused) else cleanroomsteps.in_plain_words(error)}")
        return False
    if not (found or unread or unknown):
        say("; but ".join([f"leak check: nothing was written to the machine's own disks while {were} open", *notes]))
        return True
    if found or unread:
        say(f"leak check: NOT OK: written to the machine's own disks while {were} open:")
    else:
        say(f"leak check: NOT OK: nothing was written to the disks that were looked at while {were} open, but not all were:")
    for line in [*leakcheck.written_lines(found, unread), *unknown, *(f"to note: {note}" for note in notes)]:
        say(line)
    return False


LEFT_BEHIND = (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, BACKING, CLOSING)       # the marks that are there until the leak check is made


def marks_away():
    for mark in LEFT_BEHIND:
        at(mark).unlink(missing_ok=True)


def _pulled_out(closing):
    """Let go of a drive that is there no more; how that ended: GONE, or HELD where it is unlocked still, as with a program that has a file of it open. Its marks are _the_end's to take away."""
    ignore_stops()                     # it is locked as far as it can be, whatever comes
    closing.quiet.is_gone()
    code = closing.code
    cleanroomsteps.note_unwritten(code)          # each close until the restart says both again: it may find the drive locked, or lock it, and nothing else tells it that this is not well
    if not closing.services_stopped:
        cleanroomsteps.note_card(True)
    if cleanroomchecks.find_drives(code):
        closing.say(f"{code} was pulled out while it was open, and put back in: nothing that was written after that is on it, and what was written just before may be lost")
    else:
        closing.say(f"{code} was pulled out while it was open: what was written in its last moments may be lost")
    cleanroomlog.say_if_not_looked(closing.say)
    left = closing.let_go()
    held =cleanroomsteps.may_be_unlocked(code)
    leak_check([code], closing.say)
    of_the_stop = closing.stop_asked_for()
    if of_the_stop:
        closing.say(of_the_stop)
    if left or held:
        closing.say("; ".join([f"not all could be let go: {'; '.join(left)}"] * bool(left) + [MARKS_STAY] * held))
    but = ", but it is still unlocked until the restart" if held else ", but not all of it, as said above" if left else ""
    closing.say(f"{code} is let go{but}. Restart the machine now, before anything else: sudo reboot; then open {code} again and look at its files")
    return HELD if held else GONE


def _not_locked(why, code, mounted, of_the_stop=""):
    """The error for a drive that is not locked, with a way on for a fault that comes back each time, and what is known of a planned stop of the machine."""
    lost = ", and not all that was written is on it" if cleanroomsteps.was_unwritten(code) else ""
    last = f". {of_the_stop[0].upper()}{of_the_stop[1:]}" if of_the_stop else ""
    return NotLocked(f"{why}; {code} is NOT locked yet, it is still {'open' if mounted else 'unlocked'}{lost}: close it again ({typed.line('cleanroom', 'close')}), and do not unplug it; if it says the same again: "
                     f"{cleanroomchecks.by_hand(code, mounted)}; or shut the machine down: once it is off, the drive is locked{last}")


def _passed_over(below):
    """Who was not counted, for the words of an unmounting that failed all the same."""
    return f" (passed over, as they stand on the machine's own disk below the drive: {cleanroomchecks.in_words(below)})" if below else ""


def _lock_only(code):
    """Lock a drive that is mounted nowhere."""
    ignore_stops()
    try:
        cleanroomsteps.lock(code)
    except Failed as failed:
        raise _not_locked(failed, code, [], cleanroomstopwords.NOT_LOOKED) from None


def _say_lost(code, say):
    """Said by each close until the restart: the kernel tells of it only once."""
    say(f"NOT all that was written reached {code}: cleanroom found that before, since the machine was started: look at its files when it is open again")


def _close_one(code, place, way, say):
    """Close one drive, or lock it if it is only unlocked; how that ended: WELL, UNSURE, UNASKED, or GONE or HELD for one that was pulled out, which is let go. A StaysOpen or a NotLocked if it is not closed. Once it is locked, stops are ignored."""
    lost = cleanroomsteps.was_unwritten(code)
    if lost:
        _say_lost(code, say)
    if place is None:
        _lock_only(code)
        whole = cleanroomlog.was_whole(say)
        return UNASKED if cleanroomsteps.card_was_unasked() else UNSURE if lost or not whole else WELL
    with cleanroomquiet.Quiet(code) as quiet:
        quiet.until_written_out()
        closing = _Closing(code, place, say, quiet)
        closing.unwritten = lost
        try:
            there = cleanroomchecks.is_there(code)
        except Failed as failed:
            there = True
            closing.say(f"whether {code} is still plugged in cannot be told ({failed}): it is closed as if it were")
        try:
            if not there:
                raise _PulledOut
            _empty_and_shut(closing, way)
        except _PulledOut:
            return _pulled_out(closing)
    return UNASKED if closing.card_unasked or cleanroomsteps.card_was_unasked() else UNSURE if closing.unwritten or not closing.log_whole else WELL


def _close_whatever_comes(code, place, way, say):
    """How the closing of one drive ended, and None; or None, and the StaysOpen or NotLocked that says why it is not closed. A fault of our own at one drive must not keep another open, nor hide that this one is."""
    try:
        return _close_one(code, place, way, say), None
    except (StaysOpen, NotLocked) as why:
        return None, why
    except Exception as error:  # noqa: BLE001
        words = cleanroomsteps.in_plain_words(error)
        if code in dict(cleanroomchecks.all_open(Machine())):
            return None, StaysOpen(f"{code} stays open: {words}{OR_OFF}", not_looked=True)
        say(f"{code}: {words}")
        return UNSURE, None


def close_drive(way, say):
    """Close every private drive that is open, a session's one or the two of a backup that was cut off; the exit code. A StaysOpen or a NotLocked if one is not closed."""
    with stopping_once():
        try:
            return _the_end(_close_all(way, say), say)
        except KeyboardInterrupt:        # between two drives, or before the first
            left = cleanroomchecks.all_open(Machine())
            words = f"{cleanroomchecks.open_in_words(left)}: do not unplug anything, and close again: {typed.line('cleanroom', 'close')}. {cleanroomstopwords.NOT_LOOKED}" if left else "no private drive is open"
            raise StaysOpen(f"stopped by hand; {words}") from None


def _close_all(way, say):
    """Close each drive that is open, one after another, also when one before it could not be closed; {code: how it ended}. A StaysOpen or a NotLocked that names each that is open still."""
    ended, failed = {}, {}
    while True:
        gone = [code for code, how in ended.items() if how in PULLED_OUT]
        left = [drive for drive in cleanroomchecks.all_open(Machine()) if drive[0] not in (*gone, *failed)]
        if not left:
            break
        hear_stops()                     # what the locking of the drive before passed over is heard again for this one
        code = left[0][0]
        how, why = _close_whatever_comes(*left[0], way, say)
        if why:
            failed[code] = why
            if getattr(why, "by_hand", False):
                break
            continue
        ended[code] = how
        _note_opened(code)
        still = [other for other, _ in cleanroomchecks.all_open(Machine()) if ended.get(other) not in PULLED_OUT]
        if how not in PULLED_OUT and still:
            say(f"{code} is closed and locked, but {format_name_list(still)} {'is' if len(still) == 1 else 'are'} still open: do not unplug anything yet")
    if failed:
        raise _not_all(failed, gone)
    return ended


def _not_all(failed, gone):
    """The error for the drives that could not be closed, {code: why}, with those that were not begun."""
    rest = [drive for drive in cleanroomchecks.all_open(Machine()) if drive[0] not in (*failed, *gone)]
    words = "; ".join([*map(str, failed.values()), *([cleanroomchecks.open_in_words(rest)] if rest else [])])
    if len(failed) + len(rest) > 1:
        words += ": do not unplug anything"
    if any(getattr(why, "not_looked", False) for why in failed.values()):
        words += f". {cleanroomstopwords.NOT_LOOKED}"
    return (NotLocked if any(isinstance(why, NotLocked) for why in failed.values()) else StaysOpen)(words)


def _the_end(ended, say):
    """Once no drive of cleanroom's can be closed any more, {code: how it ended}: the leak check, and what may be unplugged; the exit code. The marks go only where none is unlocked still. A StaysOpen that names a drive which somebody opened by hand."""
    if not ended:
        return _none_was_open(say)
    closed = [code for code, how in ended.items() if how not in PULLED_OUT]
    clean = not closed or leak_check(closed, say)
    by_hand = _opened_by_hand()
    if HELD not in ended.values() and not by_hand:
        marks_away()
    if closed:
        say(closed_words(closed, by_hand, UNASKED in ended.values()))
    if by_hand:
        raise StaysOpen(f"{by_hand}. {cleanroomstopwords.NOT_LOOKED}")
    return 0 if clean and all(how == WELL for how in ended.values()) else 1


def _note_opened(code):
    """Another drive waits for the restart after one that somebody opened by hand, under its own code, too, whatever becomes of the others that are open. The leak check goes by the time of this mark, so a mark that is there keeps its time. If it
    cannot be written, the last word still says to restart."""
    lines = cleanroomchecks.opened_marks()
    if workbackup.CODE.fullmatch(code) or code in [line.removesuffix(cleanroomchecks.SINCE_WHEN) for line in lines]:
        return
    with contextlib.suppress(Failed, OSError):
        since = at(OPENED).stat() if lines else None
        cleanroomsteps.write(OPENED, "".join(f"{line}\n" for line in [*lines, f"{code}{cleanroomchecks.SINCE_WHEN}"]))
        if since:
            os.utime(at(OPENED), ns=(since.st_atime_ns, since.st_mtime_ns))


def closed_words(closed, by_hand, unasked):
    """The last word on the drives that were closed, and what to do now. Where not all reached a drive it is no word that all is well: after the restart nothing else tells of it, and a backup would copy half a file over a good one.
    unasked: card was not asked, or not to the end: what its services hold in memory is there until the restart."""
    one, lost = len(closed) == 1, [code for code in closed if cleanroomsteps.was_unwritten(code)]
    locked = f"{format_name_list(closed)} {'is' if one else 'are'} closed and locked"
    if lost:
        locked += f", but NOT all that was written reached {'it' if one else format_name_list(lost)}"
    if by_hand:
        return locked
    if lost:
        restart = f"c{RUN_ON}" if unasked else "restart the machine before any other work"
        return f"{locked}: {restart} (sudo reboot), then look at {'its' if len(lost) == 1 else 'their'} files again, before any backup"
    return f"{locked}: you can unplug {'it' if one else 'them'}. {f'C{RUN_ON}' if unasked else 'Restart the machine before any other work'}: sudo reboot"


def _opened_by_hand():
    try:
        return cleanroomchecks.opened_by_hand(Machine())
    except Failed as failed:
        return f"whether a private drive is open under another name cannot be told ({failed}): do not unplug anything before the restart"


def _none_was_open(say):
    """No drive is open. If the marks of one are there, its closing was cut off once it was locked, or it was locked by hand: the leak check is made now, and they go."""
    by_hand = cleanroomchecks.opened_by_hand(Machine())
    if by_hand:
        raise StaysOpen(f"{by_hand}. {cleanroomstopwords.NOT_LOOKED}")
    lost = cleanroomsteps.unwritten()
    for code in lost:
        _say_lost(code, say)
    whole = cleanroomlog.was_whole(say)
    unasked = cleanroomsteps.card_was_unasked()
    restart = f"C{RUN_ON}: sudo reboot" if unasked else "Restart the machine before any other work: sudo reboot"
    if not any(at(mark).exists() for mark in LEFT_BEHIND):
        if whole and not lost and not unasked:
            say("no private drive is open: nothing to do")
            return 0
        say("no private drive is open")
        say(restart)
        return 1
    code = cleanroomchecks.opened_before() or "the drive"
    ignore_stops()
    say(f"no private drive is open, but {code} was not closed to the end: what was left is done now")
    leak_check([code], say)
    marks_away()
    say(restart)
    return 1


def _empty_and_shut(closing, way):
    """See that nothing runs on the drive, and lock it; a StaysOpen or a NotLocked if it is not, a _PulledOut if it is there no more."""
    try:
        closing.empty(way)
        ignore_stops()                   # from here on nothing cuts the closing off
    except (Exception, KeyboardInterrupt) as why:
        ignore_stops()                   # what gives the drive back is not cut off either
        if isinstance(why, _PulledOut) or closing.gone():
            raise _PulledOut from why
        of_the_stop = closing.give_up()
        by_hand = isinstance(why, KeyboardInterrupt)
        words = "stopped by hand" if by_hand else str(why) if isinstance(why, StaysOpen) else cleanroomsteps.in_plain_words(why) + OR_OFF
        if closing.services:
            one = len(closing.services) == 1
            words += f" (the card's service{'' if one else 's'} {', '.join(closing.services)} {'was' if one else 'were'} stopped; card starts {'it' if one else 'them'} when a job needs {'it' if one else 'them'})"
        words += "".join(f" ({name} {cleanroomsteps.MAY_BE_STOPPED})" for name in closing.stopping)
        words += f". {of_the_stop}" if of_the_stop else ""
        raise StaysOpen(f"{closing.code} stays open: {words}", by_hand, closing.without_overlay()) from why
    try:
        closing.shut()
    except Exception as error:
        if isinstance(error, _PulledOut) or closing.gone():
            raise _PulledOut from error
        raise _not_locked(cleanroomsteps.in_plain_words(error) + _passed_over(closing.below), closing.code, _mounts_of(closing.code, closing.place), closing.stop_asked_for()) from error
    if closing.stop_not_known:
        closing.say(cleanroomstopwords.NOT_KNOWN_CLOSED)
