"""cleanroom open: a private drive opened, with the logs on it, /data/work read-only, and an overlay on /data/work whose layer is a folder of the drive, so that all that programs write under /data/work lands on the drive. Each step leaves its way back; when one fails, all that was
done is undone, last first, and the drive is locked; once programs were started beside the drive it ends as a closing does. PLAN.md, Settled 183 and 351."""
import contextlib

from servertools import (
    cardapart,
    cleanroombackup,
    cleanroomchecks,
    cleanroomlayer,
    cleanroomlog,
    cleanroomquiet,
    cleanroomroom,
    cleanroomsteps,
    cleanroomtop,
    typed,
)
from servertools.cleanroomchecks import OPENED, WORK, at
from servertools.cleanroomclose import closed_words, leak_check, marks_away
from servertools.serverreadonly import Failed
from servertools.stops import ignore_stops, stopping_once


class NotOpened(Exception):
    """The drive was not opened: why, in words, and the exit code."""

    def __init__(self, words, code):
        super().__init__(words)
        self.code = code


class _Opening:
    """One opening: what was done so far, and how to undo it."""

    def __init__(self, code, settings, say, lost=False, pages_stopped=False):
        self.code, self.settings, self.say, self.lost, self.pages_stopped = code, settings, say, lost, pages_stopped
        self.place = cleanroomchecks.place_of(code)
        self.held = f"{self.place}/cleanroom"
        self.back, self.services, self.stopping, self.units = [], [], [], []      # services, stopping: the card's that were stopped, and the one whose STOP had begun
        self.once_locked, self.stopped = cleanroomsteps.OnceLocked(), []          # stopped: the programs of server-boot's that were
        self.was_backup, self.hides = None, False
        self.queues, self.not_its = None, []                   # the account whose queue card's is, and the files of it on the drive that are not that account's
        self.asked = self.unlocked = self.locked = False       # asked: cryptsetup was started, and how it ended is not known
        self.given, self.quiet = False, None                   # given: programs were started beside the drive, and may have read of it

    def unlock(self, device):
        """Have cryptsetup unlock the drive; whether it did. Its way back is known before it begins: a stop may come when it is done and nobody has said so."""
        self.back.append(self._lock)
        self.asked = True
        self.unlocked = cleanroomsteps.unlock(device, self.code)
        self.asked = not self.unlocked          # where cryptsetup failed the way back looks whether the drive is unlocked all the same
        return self.unlocked

    def _lock(self):
        if self.asked:
            self.unlocked = cleanroomsteps.is_unlocked(self.code)
            self.asked = False           # it is known now
        if self.unlocked:
            cleanroomsteps.lock(self.code)
            self.locked = True

    def step(self, back, work, *args):
        """Do a step whose way back is known before it begins: half of it may be done when it fails."""
        self.back.append(back)
        return work(*args)

    def open(self):
        """Every step, once the drive is unlocked."""
        self._nobody_came()
        self._mount()
        self._stop()
        self._move_logs()
        self._close_work()
        self._still_empty()
        self._overlay()
        self._mark()
        self._no_page()
        if self.was_backup:
            self._main_now()

    def _nobody_came(self):
        """Before the mount: who asked for the mark while the passphrase was typed found it, and who began before it, or asks for none, stands in the work disk."""
        came = cleanroomchecks.came_meanwhile(self.settings.card)
        if came:
            raise Failed(came)

    def put_back(self):
        """Undo what was done, last first; what could not be undone, in words. While the drive is not locked its marks stay and nothing starts: every call from the Mac and every everyday page goes by them.
        Where programs were given the drive the machine's own things wait for the restart, as after a closing: a page that starts now would find what one beside the drive left in memory or in /tmp."""
        left = cleanroomsteps.undo(self.back)
        return left if self.stays_marked() or self.given else left + self.once_locked.put_back()

    def stays_marked(self):
        """Whether the drive is unlocked, or that is not known."""
        return (self.asked or self.unlocked) and not self.locked

    def _unmount(self):
        """The way back of the mount. What programs wrote is written out first, as unmounting says nothing of a drive that failed."""
        if self.given:
            try:
                with self.quiet.writing():
                    cleanroomsteps.write_out(self.place)
            except Failed as failed:
                self.say(cleanroomsteps.not_reached(self.code, failed))
        cleanroomsteps.umount_from_no_layer(self.code, self.place)

    def _mount(self):
        self.step(self._unmount, cleanroomsteps.mount, self.code, self.place, "ro,nosuid,nodev")
        self._not_a_backup()
        cleanroomsteps.check_filesystem(self.code, self.place)
        why = cleanroomtop.why_not_roots_alone(self.code, self.place)
        if why:
            raise Failed(why)
        cleanroomsteps.remount(self.place, "rw")
        named = cleanroomsteps.own_folder(self.code, self.place, self.was_backup)
        self.say(f"unlocked, and mounted at {self.place}")
        try:
            free, total = cleanroomsteps.free_space(self.place)
            self.say(f"{self.code} has {free / 2**30:.1f} GiB free of {total / 2**30:.1f} GiB")
            if free < cleanroomroom.KEEP_FREE:
                self.say(f"note: once {self.code} is full the command log stops, and nothing more is saved: {cleanroomroom.KEEP_FREE_WORDS}")
        except OSError as error:
            self.say(f"the free space of {self.code} could not be read: {error.strerror}")
        if named == "first":
            self.say("the first time that this drive is opened here: its folder cleanroom was made")
        elif named:
            self.say(f"this drive's name was never kept on it (it was pulled out, or the machine lost its power, soon after it was first opened): {self.code} is written on it again; "
                     "look whether all the files of that session are there")

    def _not_a_backup(self):
        """A drive that carries a backup's mark is not opened, before anything is written on it or started: the main drive is the one to use."""
        code = self.code
        try:
            pair = cleanroombackup.read_mark(self.place)
        except Failed as failed:
            raise Failed(f"{code} carries a mark that cannot be read ({failed}): a drive that may be a backup is not opened; ask whoever made it") from None
        if pair is None:
            return
        if pair == cleanroombackup.CUT_OFF:
            if not self.lost:
                raise Failed(f"{code} carries an empty backup mark: a first backup onto it was cut off: open its main drive instead, and run that backup again with --adopt "
                             f"(if the main drive is lost or broken: {typed.line('cleanroom', 'open', code, '--the-main-drive-is-lost')})")
        elif pair.backup != code:
            raise Failed(f"{code} carries the backup mark of another pair, {pair.main} and {pair.backup}: it is not opened; ask whoever made it")
        elif not self.lost:
            raise Failed(f"{code} is the backup of {pair.main}: open {pair.main}, the main drive, instead (if the main drive is lost or broken: {typed.line('cleanroom', 'open', code, '--the-main-drive-is-lost')})")
        self.was_backup = pair

    def _main_now(self):
        """A backup opened because its main drive is lost: its mark goes into its own folder, and it is the main drive from now on."""
        pair = self.was_backup
        cleanroomsteps.write(f"{self.held}/was-a-backup", cleanroombackup.mark_text(*pair))
        cleanroomsteps.at(f"{self.place}/{cleanroombackup.MARK}").unlink()
        self.say(f"{self.code} was the backup of {pair.main or 'another drive'} and is the main drive now: it needs a backup of its own ({typed.line('cleanroom', 'backup', self.code, 'NEWCODE', '--adopt')})")

    def _stop(self):
        running = cleanroomsteps.running_programs()
        self.units = sorted({*running, *cleanroomsteps.programs_before(), *cleanroomsteps.conditional_programs()})
        if running:
            self.stopped = running
            self.once_locked.programs.append(lambda: cleanroomsteps.start_as_before(running))
            cleanroomsteps.stop_programs(running)
        if self.settings.card:
            cardapart.stop_services(self.settings.card, self.services, self.stopping)
        stopped = [*map(cleanroomsteps.program_name, running), *(f"the card's service {name}" for name in self.services)]
        if stopped:
            self.say(f"stopped for now: {', '.join(stopped)}")

    def _move_logs(self):
        self.once_locked.move_logs(self.back, f"{self.held}/log/audit", self.say)
        self.say("the command log is on the drive now, and the journal in memory")

    def _close_work(self):
        cleanroomchecks.refuse_who_is_left()
        if self.settings.card:
            self.queues, self.not_its = cleanroomsteps.bring_card_conf(self.settings.card, self.place)
        self.once_locked.close_work()
        cleanroomchecks.refuse_who_is_left()          # once more: from now on card can note no job, and so start no service, but until just now it could
        self.say(f"{WORK} is read-only until the next start")

    def _still_empty(self):
        """Once more, now that nothing can be written on the machine's own disk: the passphrase may have taken minutes."""
        wrong = cleanroomchecks.not_empty(self.settings.empty)
        if wrong:
            raise Failed(f"a folder that must be empty on the machine's own disk is not: {wrong}")

    def _no_page(self):
        """Once more, now that the mark is there, from which moment the pages' own commands refuse to start them; and again once the programs were started: one between two tries of systemd left no trace of what it is before."""
        running = cleanroomchecks.running_pages(self.settings.pages, cleanroomchecks.LAST)
        if running:
            raise Failed(f"a page that must not run while a private drive is open runs: {running}")

    def _overlay(self):
        """The machine's own /data/work below, bound read-only; the drive's layer on top, so that all that is written under /data/work lands on the drive."""
        self.step(cleanroomsteps.release_lower, cleanroomsteps.lower_bind)
        layer = at(f"{self.place}/cleanroom/work-upper")
        hidden = cleanroomlayer.hidden(layer, at(WORK), self.settings.card)
        self.hides = bool(hidden)
        for line in (*cleanroomlayer.sayings(cleanroomlayer.look(layer, at(WORK))), *hidden):
            self.say(line)
        self.step(cleanroomsteps.release_overlay, cleanroomsteps.mount_overlay, self.place)
        self.say(f"from now on everything written under {WORK} lands on the drive")
        if self.not_its:
            self.say(f"the card's folder on {self.code} holds files that are not {self.queues}'s ({', '.join(self.not_its)}), so card may take no job: sudo chown -R {self.queues} {self.settings.card}, now that the drive is open")
        if [folder for folder in self.settings.folders if folder != self.settings.card]:
            self.say(f"the FOLDER lines of {cleanroomchecks.SETTINGS} are not used any more: they can be taken out")

    def mark_opened(self):
        """Before the passphrase: if we are killed at it, or half way, another drive must still wait for a restart, and a copy that begins meanwhile finds it."""
        before = cleanroomchecks.opened_before()
        self.once_locked.marks.append(lambda: self._unmark(before))
        cleanroomsteps.write(OPENED, f"{self.code}\n")

    def _mark(self):
        """The marks for programs, and the moment from which the leak check counts: only now can a program see the drive."""
        cleanroomsteps.write(OPENED, f"{self.code}\n")
        cleanroomsteps.write(cleanroomsteps.OPEN, f"{self.code}\n")
        if self.units:
            cleanroomsteps.write(cleanroomsteps.PROGRAMS, "".join(f"{unit}\n" for unit in self.units))
        if self.place.startswith("/mnt/client/"):
            cleanroomsteps.write(cleanroomsteps.CLIENT, f"{self.code}\n")

    @staticmethod
    def _unmark(before):
        """The marks that say that a drive is open are there no more; those of a drive that was opened before stay."""
        for path in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, *([] if before else [OPENED, cleanroomsteps.PROGRAMS])):
            at(path).unlink(missing_ok=True)

    def start_again(self):
        """Start the programs that ran, with what they say on the drive, unless they are to stay stopped; those that did not start, with why."""
        if not self.units:
            return []
        before = cleanroomsteps.outputs(self.units)
        self.step(lambda: cleanroomsteps.put_outputs(before), cleanroomsteps.output_to, self.units, f"{self.held}/boot")
        if self.pages_stopped:
            may = [unit for unit in self.units if unit not in [page.unit for page in self.settings.pages]]
            self.say(f"left stopped, as told: {', '.join(map(cleanroomsteps.program_name, self.units))}{'; to start one: ' + typed.line('server-boot', '--here', 'start', '--who', 'WHO', '--name', 'NAME') if may else ''}")
            return []
        self.back.append(lambda: cleanroomsteps.stop_programs(self.units))
        left = [unit for unit in cleanroomsteps.programs_to_leave() if unit in self.units]
        started = [unit for unit in self.units if unit not in left]
        self.given = bool(started)
        wrong = cleanroomsteps.start_programs(started)
        if left:
            self.say(f"left stopped while the drive is open: {', '.join(map(cleanroomsteps.program_name, left))}")
        well = [cleanroomsteps.program_name(unit) for unit in started if unit not in wrong]
        if well:
            self.say(f"started again, with {'its' if len(well) == 1 else 'their'} output on the drive: {', '.join(well)}")
        self._no_page()
        tried = [unit for unit in wrong if cleanroomsteps.runs_or_will(unit)]
        free = [cleanroomsteps.program_name(unit) for unit in started if (unit not in wrong or unit in tried) and unit not in cleanroomsteps.conditional_programs()]
        if free:
            self.say(f"beside the drive, as added with no condition on one (--only-if-exists or --not-if-exists {cleanroomsteps.OPEN}): {', '.join(free)}")
        return [f"{cleanroomsteps.program_name(unit)} {'ended, and is started again in a few seconds' if unit in tried else f'did not start again: {why}' if why else 'does not run again'}"
                for unit, why in wrong.items()]


BY_HAND = "stopped by hand"


class _Beside(Exception):
    """An opening that was undone, and its drive locked, after programs ran beside the drive: why, and what could not be undone."""


def _not_opened(opening, why):
    """Undo what was done; the NotOpened that says how it ended, or a _Beside, whose end is still to be made."""
    ignore_stops()                       # the way back is not cut off
    if opening.given:
        opening.quiet.until_written_out()
    left = opening.put_back()
    if opening.given:
        return _still_open(opening, why, left) if opening.stays_marked() else _Beside(why, left)
    if left:
        open_still = f"{opening.code} is NOT locked, " if opening.stays_marked() else ""
        stay = cleanroomsteps.marks_stay(opening.stopped) if opening.stays_marked() else ""
        return NotOpened(f"{why}; {open_still}and not all could be put back ({'; '.join(left)}): restart the machine before anything else{stay}", 4)
    if not opening.unlocked:
        never = _never_unlocked(opening.code)
        return NotOpened(f"{'' if why in (never, BY_HAND) else f'{why}; '}{never}; nothing was changed", 3)
    return NotOpened(f"{why}; {opening.code} is locked, and all is as it was{cleanroomsteps.but_for_services(opening.services, opening.stopping)}", 3)


BESIDE = "when programs had been started beside the drive"


def _still_open(opening, why, left):
    """Programs ran beside the drive, and it could not be locked: `close` does that, and makes the leak check, which nobody would after a mere restart."""
    return NotOpened(f"{why}, {BESIDE}; {opening.code} is NOT locked, and not all could be undone ({'; '.join(left)}): do not unplug it: run {typed.line('cleanroom', 'close')}, then restart the machine"
                     f"{cleanroomsteps.marks_stay(opening.stopped)}", 4)


def _closed_after(code, say, why, left):
    """The drive is locked, but programs ran beside it: it ends as a closing does. The leak check goes by the mark that a drive was open, which stays until the restart. left: what could not be undone."""
    cleanroomlog.say_if_not_looked(say)
    leak_check([code], say)
    marks_away()
    but = f", and not all could be undone ({'; '.join(left)})" if left else ""
    return NotOpened(f"{why}, {BESIDE}{but}: {closed_words([code], '', cleanroomsteps.card_was_unasked())}", 4)


def _never_unlocked(code):
    return f"{code} was not unlocked"


def open_drive(code, settings, say, lost=False, pages_stopped=False):
    """Unlock the drive and take every step; what is wrong though the drive is open, as a list, and whether the drive hides something of the machine's. A NotOpened if it is not open. lost: the main drive is lost, so a backup may be opened.
    pages_stopped: the programs that start with the machine are not started again."""
    say("type the drive's passphrase: nothing is shown as you type")
    device = cleanroomchecks.device_of(code)
    opening = _Opening(code, settings, say, lost, pages_stopped)
    with stopping_once(cleanroomsteps.STOPPING):
        try:
            return _opened(opening, device)
        except _Beside as undone:         # only now, as in a closing: what says that a step takes long, and the drive may not answer, is over
            raise _closed_after(code, say, *undone.args) from undone


def _opened(opening, device):
    with contextlib.ExitStack() as stack:           # so that the way back, too, says when a step of it stands still
        return _open_and_start(opening, device, stack)


def _open_and_start(opening, device, stack):
    try:
        opening.mark_opened()
        if not opening.unlock(device):
            opening.say(cleanroomsteps.NOT_ASKED_ANY_MORE)
            raise Failed(_never_unlocked(opening.code))
        quiet, say = stack.enter_context(cleanroomquiet.Quiet(opening.code, ". Ctrl-C is heard once this step has ended")), opening.say
        opening.quiet, opening.say = quiet, lambda line: (say(line), quiet.heard())
        opening.open()
        seen = cleanroomtop.look(opening.place)
        wrong = [*([seen] if seen else []), *opening.start_again()]
        ignore_stops()                   # it is open, and that must be said
        return wrong, opening.hides
    except Exception as error:
        raise _not_opened(opening, cleanroomsteps.in_plain_words(error)) from error
    except KeyboardInterrupt:
        raise _not_opened(opening, BY_HAND) from None
