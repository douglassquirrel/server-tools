"""cleanroom close: a private drive closed in one of three ways, so that nothing runs on it, its logs are whole, and it is locked before anyone is told to unplug it. What is mounted from the
drive is read from the machine, never from notes of ours, so a session that went badly can be closed too. PLAN.md, Settled 183."""
import contextlib
import io
from time import sleep

from servertools import card, cleanroomchecks, cleanroomquiet, cleanroomsteps, leakcheck
from servertools.cardbase import format_name_list
from servertools.cardstate import label
from servertools.cleanroomchecks import OPENED, at
from servertools.serverreadonly import Failed, Machine
from servertools.stops import hear_stops, ignore_stops, stopping_once

CLOSING = f"{cleanroomsteps.MARKS}/closing"     # programs that know of cleanroom start nothing new while it is there
MEMORY_LOG = f"{cleanroomsteps.MARKS}/audit"
LISTED = 20                                     # files of the machine's that are named when the session changed them
HOLD = "24h"                                    # for how long the card is held at most while its last job ends


class StaysOpen(Exception):
    """The drive is as open as it was: why, in words, and whether somebody stopped the closing by hand."""

    def __init__(self, words, by_hand=False):
        super().__init__(words)
        self.by_hand = by_hand


class NotLocked(Exception):
    """The closing stopped half way: why, in words."""


class _Closing:
    """One closing of the drive that is open."""

    def __init__(self, code, place, say, heard):
        self.code, self.place, self.words, self.heard = code, place, say, heard      # heard: told of each step that is done
        device = f"/dev/mapper/{code}"
        machine = Machine()
        mounts = machine.mounts
        self.mounted = [where for found, where, _, _ in mounts if found == device]
        over = cleanroomchecks.has_overlay(machine, place)
        if over:
            self.mounted += [*(where for _, where, _, _ in mounts if where == cleanroomsteps.LOWER), cleanroomchecks.WORK]
        try:
            settings = cleanroomchecks.read_settings()
        except Failed as failed:
            settings = cleanroomchecks.Settings(None, [])
            say(f"{failed}: so card's jobs were not looked at, and none of its services was stopped")
        self.card_path = settings.card
        self.card = settings.card if over else None
        self.held_card, self.services = False, []

    def say(self, line):
        self.words(line)
        self.heard()

    # What still runs

    def jobs(self):
        return cleanroomchecks.jobs_of(self.card) if self.card else []

    def others(self):
        """The programs, but for our own, that have anything of the drive open, or stand in it."""
        found = {}
        for top in self.mounted:
            for holder in cleanroomchecks.holders(top, writing=False):
                found[holder[0], holder[2]] = holder
        return [holder for _, holder in sorted(found.items()) if not holder[3].startswith(cleanroomchecks.OWN_GROUPS)]

    def _ask_card(self, *argv):
        """Have card do something in its folder on the drive, without its words; its exit code."""
        with cleanroomsteps.as_owner(at(self.card)), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return card.main(["--dir", str(at(self.card)), *argv])

    def hold_card(self):
        """Keep card from starting anything new: what runs is let finish, and the card is then its owner's."""
        if self.card:
            self.held_card = self._ask_card("reserve", HOLD, "--after-current") == 0

    def let_card_go(self):
        """The reservation is kept on the drive: the next session must not begin with it."""
        if self.held_card:
            self._ask_card("release")
            self.held_card = False

    def drop_waiting(self):
        """Take the jobs that wait off the queue."""
        for job in self.jobs():
            if job["state"] == "waiting":
                self._ask_card("stop", str(job["id"]))
                self.say(f"{label(job)} was waiting, and is taken off the queue")

    def stop_services(self):
        if self.card:
            try:
                cleanroomsteps.stop_services(self.card, self.services)
            except cleanroomsteps.ServicesLeft as left:
                self.say(str(left))
            except cleanroomsteps.ServicesUnlistable as failed:
                self.say(f"the card's services could not be listed, so none was stopped by cleanroom: {failed}")

    # The three ways to an empty drive

    def empty(self, way):
        """See that nothing runs on the drive, in the way asked for; a StaysOpen if something does."""
        if way == "plain":
            jobs = self.jobs()
            if jobs:
                words = ", ".join(f"{label(job)} {'runs' if job['state'] == 'running' else 'waits'}" for job in jobs)
                raise StaysOpen(f"{words}: let {'it' if len(jobs) == 1 else 'them'} end, or close with --when-done or --stop-now")
        else:
            cleanroomsteps.write(CLOSING, f"{self.code}\n")
            self.hold_card()
            self.drop_waiting()
        if way == "stop now":
            for job in self.jobs():
                self._ask_card("stop", str(job["id"]))
                self.say(f"{label(job)} is stopped")
        if way == "when done":
            self._wait(self.jobs, lambda jobs: ", ".join(map(label, jobs)))
        self.stop_services()
        if way == "when done":
            self._wait(self.others, cleanroomchecks.in_words)
        held = self.others()
        if held:
            raise StaysOpen(f"in use by {cleanroomchecks.in_words(held)}: end it, and close again")

    def _wait(self, ask, words):
        """Wait until there is nothing left of what is asked for, saying what it is each time that changes."""
        said = None
        while True:
            left = ask()
            if not left:
                return
            if words(left) != said:
                said = words(left)
                self.say(f"waiting for {said} to end; Ctrl-C leaves the drive open")
            sleep(1)
            self.heard()
            if ask == self.jobs:
                self.drop_waiting()

    def give_up(self):
        """Leave the drive open, with work able to go on."""
        self.let_card_go()
        at(CLOSING).unlink(missing_ok=True)

    # Closed

    def shut(self):
        """Stop our own programs, move the log off the drive, unmount and lock it."""
        self.let_card_go()
        self._stop_our_own()
        self._changed()
        for where in reversed(self.mounted[1:]):
            cleanroomsteps.umount(where)
            self.heard()
        cleanroomsteps.umount(self.place)
        self.mounted = []
        cleanroomsteps.lock(self.code)

    def _changed(self):
        """Say which of the machine's own files the session changed or deleted: the drive's version of them hides the machine's until it is taken off the drive."""
        try:
            changed, deleted = cleanroomsteps.changed_in_session(self.place, self.card_path)
        except OSError:
            return
        found = [*(f"{name} (changed)" for name in changed), *(f"{name} (deleted)" for name in deleted)]
        if found:
            more = f", and {len(found) - LISTED} more" if len(found) > LISTED else ""
            self.say(f"the machine's own files that this session changed or deleted (the drive's version hides the machine's until it is taken off the drive): {', '.join(found[:LISTED])}{more}")

    def _stop_our_own(self):
        units = cleanroomsteps.running_programs()
        cleanroomsteps.stop_programs(units)
        stopped = [*(f"the card's service {name}" for name in self.services), *map(cleanroomsteps.program_name, units)]
        if stopped:
            self.say(f"stopped: {', '.join(stopped)}")
        cleanroomsteps.log_to(MEMORY_LOG)
        self.say("the command log is in memory now, until the next start")

    def let_go(self):
        """What can be done for a drive that is no longer there: every step that can be taken, whatever fails."""
        steps = [self._stop_our_own, *(lambda where=where: cleanroomsteps.run("umount", "-l", str(at(where))) for where in reversed(self.mounted)), lambda: cleanroomsteps.lock(self.code)]
        cleanroomsteps.undo(steps[::-1])


def leak_check(codes, say):
    """Say what was written to the machine's own disks while these drives were open; whether nothing was, and that is known."""
    were = f"{format_name_list(codes)} {'was' if len(codes) == 1 else 'were'}"
    try:
        since = at(OPENED).stat().st_mtime
    except OSError as error:
        say(f"leak check: NOT made: {OPENED} cannot be read ({error.strerror}), so it is not known since when to look")
        return False
    try:
        found, unread = leakcheck.written_since(since, [])
    except Exception as error:  # noqa: BLE001 (the drives are locked already: what is left must still be done and said)
        say(f"leak check: NOT made: {error if isinstance(error, leakcheck.Refused) else cleanroomsteps.in_plain_words(error)}")
        return False
    if not found and not unread:
        say(f"leak check: nothing was written to the machine's own disks while {were} open")
        return True
    say(f"leak check: NOT OK: written to the machine's own disks while {were} open:")
    for line in leakcheck.written_lines(found, unread):
        say(line)
    return False


def _marks_away():
    for mark in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, CLOSING):
        at(mark).unlink(missing_ok=True)


def _pulled_out(closing):
    ignore_stops()                       # it is locked as far as it can be, whatever comes
    code = closing.code
    if cleanroomchecks.find_drives(code):
        closing.say(f"{code} was pulled out while it was open, and put back in: nothing that was written after that is on it, and what was written just before may be lost")
    else:
        closing.say(f"{code} was pulled out while it was open: what was written in its last moments may be lost")
    closing.let_go()
    leak_check([code], closing.say)
    _marks_away()
    but = ", but it is still unlocked until the restart" if cleanroomsteps.may_be_unlocked(code) else ""
    closing.say(f"{code} is let go{but}. Restart the machine now, before anything else: sudo reboot; then open {code} again and look at its files")


def _lock_only(code):
    """Lock a drive that is mounted nowhere."""
    ignore_stops()
    try:
        cleanroomsteps.lock(code)
    except Failed as failed:
        raise NotLocked(f"{failed}; {code} is NOT locked yet, it is still unlocked: run cleanroom close again, and do not unplug it") from None


def _close_one(code, place, way, say):
    """Close one drive, or lock it if it is only unlocked; whether it was there to be closed (a drive that was pulled out is let go). A StaysOpen or a NotLocked if it is not closed. Once it is locked, stops are ignored."""
    if place is None:
        _lock_only(code)
        return True
    with cleanroomquiet.Quiet(code) as quiet:
        closing = _Closing(code, place, say, quiet.heard)
        try:
            there = cleanroomchecks.is_there(code)
        except Failed as failed:
            raise StaysOpen(f"{code} stays open: {failed}") from None
        if not there:
            _pulled_out(closing)
            return False
        _empty_and_shut(closing, way)
    return True


def close_drive(way, say):
    """Close every private drive that is open, a session's one or the two of a backup that was cut off; the exit code. A StaysOpen or a NotLocked if one is not closed."""
    with stopping_once():
        try:
            closed, gone = _close_all(way, say)
            return _the_end(closed, gone, say)
        except KeyboardInterrupt:        # between two drives, or before the first
            left = cleanroomchecks.all_open(Machine())
            words = f"{cleanroomchecks.open_in_words(left)}: do not unplug anything, and run cleanroom close again" if left else "no private drive is open"
            raise StaysOpen(f"stopped by hand; {words}") from None


def _close_all(way, say):
    """Close each drive that is open, one after another, also when one before it could not be closed; the codes of those that were closed, and of those that were pulled out. A StaysOpen or a NotLocked that names each that is open still."""
    closed, gone, failed = [], [], {}
    while True:
        left = [drive for drive in cleanroomchecks.all_open(Machine()) if drive[0] not in (*gone, *failed)]
        if not left:
            break
        hear_stops()                     # what the locking of the drive before passed over is heard again for this one
        code = left[0][0]
        try:
            (closed if _close_one(*left[0], way, say) else gone).append(code)
        except (StaysOpen, NotLocked) as why:
            failed[code] = why
            if getattr(why, "by_hand", False):
                break
            continue
        still = [other for other, _ in cleanroomchecks.all_open(Machine()) if other not in gone]
        if code in closed and still:
            say(f"{code} is closed and locked, but {format_name_list(still)} {'is' if len(still) == 1 else 'are'} still open: do not unplug anything yet")
    if failed:
        raise _not_all(failed, gone)
    return closed, gone


def _not_all(failed, gone):
    """The error for the drives that could not be closed, {code: why}, with those that were not begun."""
    rest = [drive for drive in cleanroomchecks.all_open(Machine()) if drive[0] not in (*failed, *gone)]
    words = "; ".join([*map(str, failed.values()), *([cleanroomchecks.open_in_words(rest)] if rest else [])])
    if len(failed) + len(rest) > 1:
        words += ": do not unplug anything"
    return (NotLocked if any(isinstance(why, NotLocked) for why in failed.values()) else StaysOpen)(words)


def _the_end(closed, gone, say):
    """Once no drive of cleanroom's is open: the leak check, and what may be unplugged; the exit code. A StaysOpen that names a drive which somebody opened by hand."""
    if not closed and not gone:
        return _none_was_open(say)
    clean = not closed or leak_check(closed, say)
    _marks_away()
    by_hand = _opened_by_hand()
    if closed:
        one = len(closed) == 1
        locked = f"{format_name_list(closed)} {'is' if one else 'are'} closed and locked"
        say(locked if by_hand else f"{locked}: you can unplug {'it' if one else 'them'}. Restart the machine before any other work: sudo reboot")
    if by_hand:
        raise StaysOpen(by_hand)
    return 0 if clean and not gone else 1


def _opened_by_hand():
    try:
        return cleanroomchecks.opened_by_hand(Machine())
    except Failed as failed:
        return f"whether a private drive is open under another name cannot be told ({failed}): do not unplug anything before the restart"


def _none_was_open(say):
    """No drive is open. If the marks of one are there, its closing was cut off once it was locked, or it was locked by hand: the leak check is made now, and they go."""
    by_hand = cleanroomchecks.opened_by_hand(Machine())
    if by_hand:
        raise StaysOpen(by_hand)
    if not any(at(mark).exists() for mark in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, CLOSING)):
        say("no private drive is open: nothing to do")
        return 0
    code = cleanroomchecks.opened_before() or "the drive"
    ignore_stops()
    say(f"no private drive is open, but {code} was not closed to the end: what was left is done now")
    leak_check([code], say)
    _marks_away()
    say("Restart the machine before any other work: sudo reboot")
    return 1


def _empty_and_shut(closing, way):
    """See that nothing runs on the drive, and lock it; a StaysOpen or a NotLocked if it is not."""
    try:
        closing.empty(way)
        ignore_stops()                   # from here on nothing cuts the closing off
    except (Exception, KeyboardInterrupt) as why:
        closing.give_up()
        by_hand = isinstance(why, KeyboardInterrupt)
        words = "stopped by hand" if by_hand else str(why) if isinstance(why, StaysOpen) else cleanroomsteps.in_plain_words(why)
        if closing.services:
            one = len(closing.services) == 1
            words += f" (the card's service{'' if one else 's'} {', '.join(closing.services)} {'was' if one else 'were'} stopped; card starts {'it' if one else 'them'} when a job needs {'it' if one else 'them'})"
        raise StaysOpen(f"{closing.code} stays open: {words}", by_hand) from why
    try:
        closing.shut()
    except Exception as error:
        where = "open" if closing.mounted else "unlocked"
        raise NotLocked(f"{cleanroomsteps.in_plain_words(error)}; {closing.code} is NOT locked yet, it is still {where}: run cleanroom close again, and do not unplug it") from error
