"""cleanroom close: a private drive closed in one of three ways, so that nothing runs on it, its logs are whole, and it is locked before anyone is told to unplug it. What is mounted from the
drive is read from the machine, never from notes of ours, so a session that went badly can be closed too. PLAN.md, Settled 183."""
import contextlib
import io
import os
from time import sleep

from servertools import card, cleanroomchecks, cleanroomquiet, cleanroomsteps, leakcheck
from servertools.cardstate import label
from servertools.cleanroomchecks import OPENED, at
from servertools.serverreadonly import Failed, Machine

CLOSING = f"{cleanroomsteps.MARKS}/closing"     # programs that know of cleanroom start nothing new while it is there
MEMORY_LOG = f"{cleanroomsteps.MARKS}/audit"
LISTED = 20                                     # files of the machine's that are named when the session changed them
HOLD = "24h"                                    # for how long the card is held at most while its last job ends


class StaysOpen(Exception):
    """The drive is as open as it was: why, in words."""


class NotLocked(Exception):
    """The closing stopped half way: why, in words."""


class _Closing:
    """One closing of the drive that is open."""

    def __init__(self, code, place, say, heard):
        self.code, self.place, self.words, self.heard = code, place, say, heard      # heard: told of each step that is done
        device = f"/dev/mapper/{code}"
        mounts = Machine().mounts
        self.mounted = [where for found, where, _, _ in mounts if found == device]
        over = any(where == cleanroomchecks.WORK and found == "overlay" and any(option.startswith(f"upperdir={place}/") for option in options) for found, where, _, options in mounts)
        if over:
            self.mounted += [*(where for _, where, _, _ in mounts if where == cleanroomsteps.LOWER), cleanroomchecks.WORK]
        try:
            settings = cleanroomchecks.read_settings()
        except Failed:
            settings = cleanroomchecks.Settings(None, [])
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
        for step in steps:
            with contextlib.suppress(Failed, OSError):
                step()

    def written(self):
        """Say what was written to the machine's own disks while the drive was open; whether nothing was."""
        try:
            since = at(OPENED).stat().st_mtime
        except OSError:
            return True
        found, unread = leakcheck.written_since(since, [])
        if not found and not unread:
            self.say(f"leak check: nothing was written to the machine's own disks while {self.code} was open")
            return True
        self.say(f"leak check: NOT OK: written to the machine's own disks while {self.code} was open:")
        for line in leakcheck.written_lines(found, unread):
            self.say(line)
        return False


def _was_unlocked():
    """The code of a drive that is unlocked though it is mounted nowhere; None if there is none."""
    try:
        return next((name for name in sorted(os.listdir(at("/dev/mapper"))) if cleanroomchecks.CODE.fullmatch(name)), None)
    except OSError:
        return None


def _end(code, say):
    """The last words, and the marks away."""
    for mark in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, CLOSING):
        at(mark).unlink(missing_ok=True)
    say(f"{code} is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot")


def _pulled_out(closing):
    closing.say(f"{closing.code} was pulled out while it was open: what was written in its last moments may be lost")
    closing.let_go()
    for mark in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, CLOSING):
        at(mark).unlink(missing_ok=True)
    closing.say(f"{closing.code} is let go. Restart the machine now, before anything else: sudo reboot; then open {closing.code} again and look at its files")
    return 1


def close_drive(way, say):
    """Close the private drive that is open; the exit code. A StaysOpen or a NotLocked if it is not closed."""
    now = cleanroomchecks.open_now(Machine())
    if not now:
        code = _was_unlocked()
        if not code:
            say("no private drive is open: nothing to do")
            return 0
        try:
            cleanroomsteps.lock(code)
        except Failed as failed:
            raise NotLocked(f"{failed}; {code} is NOT locked yet, it is still unlocked: run cleanroom close again, and do not unplug it") from None
        _end(code, say)
        return 0
    with cleanroomquiet.Quiet(now[0]) as quiet:
        closing = _Closing(*now, say, quiet.heard)
        if not cleanroomchecks.find_drives(closing.code):
            return _pulled_out(closing)
        _empty_and_shut(closing, way)
    clean = closing.written()
    _end(closing.code, say)
    return 0 if clean else 1


def _empty_and_shut(closing, way):
    """See that nothing runs on the drive, and lock it; a StaysOpen or a NotLocked if it is not."""
    try:
        closing.empty(way)
    except (StaysOpen, Failed, KeyboardInterrupt) as why:
        closing.give_up()
        words = "stopped by hand" if isinstance(why, KeyboardInterrupt) else str(why)
        if closing.services:
            one = len(closing.services) == 1
            words += f" (the card's service{'' if one else 's'} {', '.join(closing.services)} {'was' if one else 'were'} stopped; card starts {'it' if one else 'them'} when a job needs {'it' if one else 'them'})"
        raise StaysOpen(f"{closing.code} stays open: {words}") from None
    try:
        closing.shut()
    except Failed as failed:
        where = "open" if closing.mounted else "unlocked"
        raise NotLocked(f"{failed}; {closing.code} is NOT locked yet, it is still {where}: run cleanroom close again, and do not unplug it") from None
