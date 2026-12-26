"""cleanroom open: a private drive opened, with the logs on it, /data/work read-only, and an overlay on /data/work whose layer is a folder of the drive, so that all that programs write under /data/work lands on the drive. Each step leaves its way back; when one fails, all that was
done is undone, last first, and the drive is locked. PLAN.md, Settled 183."""
import contextlib

from servertools import (
    cardapart,
    cleanroombackup,
    cleanroomchecks,
    cleanroomlayer,
    cleanroomquiet,
    cleanroomservices,
    cleanroomsteps,
    cleanroomtop,
)
from servertools.cleanroomchecks import OPENED, WORK, at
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
        self.was_backup, self.hides = None, False
        self.queues, self.not_its = None, []                   # the account whose queue card's is, and the files of it on the drive that are not that account's
        self.asked = self.unlocked = self.locked = False       # asked: cryptsetup was started, and how it ended is not known

    def unlock(self, device):
        """Have cryptsetup unlock the drive; whether it did. Its way back is known before it begins: a stop may come when it is done and nobody has said so."""
        self.back.append(self._lock)
        self.asked = True
        self.unlocked = cleanroomsteps.unlock(device, self.code)
        self.asked = False
        return self.unlocked

    def _lock(self):
        if self.unlocked or (self.asked and cleanroomsteps.is_unlocked(self.code)):
            self.unlocked = True
            cleanroomsteps.lock(self.code)
            self.locked = True

    def step(self, back, work, *args):
        """Do a step whose way back is known before it begins: half of it may be done when it fails."""
        self.back.append(back)
        return work(*args)

    def open(self):
        """Every step, once the drive is unlocked."""
        self._mark_opened()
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

    def _mount(self):
        self.step(lambda: cleanroomsteps.umount_if_mounted(self.code, self.place), cleanroomsteps.mount, self.code, self.place, "ro,nosuid,nodev")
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
                             f"(if the main drive is lost or broken: cleanroom open {code} --the-main-drive-is-lost)")
        elif pair.backup != code:
            raise Failed(f"{code} carries the backup mark of another pair, {pair.main} and {pair.backup}: it is not opened; ask whoever made it")
        elif not self.lost:
            raise Failed(f"{code} is the backup of {pair.main}: open {pair.main}, the main drive, instead (if the main drive is lost or broken: cleanroom open {code} --the-main-drive-is-lost)")
        self.was_backup = pair

    def _main_now(self):
        """A backup opened because its main drive is lost: its mark goes into its own folder, and it is the main drive from now on."""
        pair = self.was_backup
        cleanroomsteps.write(f"{self.held}/was-a-backup", cleanroombackup.mark_text(*pair))
        cleanroomsteps.at(f"{self.place}/{cleanroombackup.MARK}").unlink()
        self.say(f"{self.code} was the backup of {pair.main or 'another drive'} and is the main drive now: it needs a backup of its own (cleanroom backup {self.code} NEWCODE --adopt)")

    def _stop(self):
        running = cleanroomsteps.running_programs()
        self.units = sorted({*running, *cleanroomsteps.programs_before(), *cleanroomsteps.conditional_programs()})
        if running:
            self.back.append(lambda: self._run_again(running))
            self.step(self._take_marks_away, cleanroomsteps.stop_programs, running)      # undone last first: the marks go before a program starts
        if self.settings.card:
            cardapart.stop_services(self.settings.card, self.services, self.stopping)
        stopped = [*map(cleanroomsteps.program_name, running), *(f"the card's service {name}" for name in self.services)]
        if stopped:
            self.say(f"stopped for now: {', '.join(stopped)}")

    @staticmethod
    def _run_again(units):
        """Start the programs that ran before; a Failed that names each that does not run then."""
        wrong = cleanroomsteps.start_programs(units)
        if wrong:
            raise Failed("; ".join(f"{cleanroomsteps.program_name(unit)} does not run again{why and ': '}{why}" for unit, why in wrong.items()))

    def _move_logs(self):
        before = cleanroomsteps.read_audit_conf()
        self.step(lambda: cleanroomsteps.put_audit_conf(before), cleanroomsteps.log_to, f"{self.held}/log/audit")
        self.step(cleanroomsteps.journal_as_before, cleanroomsteps.journal_in_memory)
        self.say("the command log is on the drive now, and the journal in memory")

    def _close_work(self):
        held = cleanroomchecks.holders(WORK)
        if held:
            raise Failed(f"still writing on {WORK}: {cleanroomchecks.in_words(held)}")
        if self.settings.card:
            self.queues, self.not_its = cleanroomsteps.bring_card_conf(self.settings.card, self.place)
        self.step(cleanroomsteps.work_as_before, cleanroomsteps.make_work, "ro")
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

    def note_scope(self):
        """Note it where a plain close could not tell the card's services from other programs. Asked once the overlay is there, as the drive may have a card.conf of its own. It only tells: where card cannot be asked, the closing says so."""
        try:
            names = cardapart.without_groups(self.settings.card) if self.settings.card else []
        except Failed:
            return
        if names:
            self.say(cleanroomservices.no_scope(names, self.settings.card))

    def _mark_opened(self):
        """At once, not at the end: if we are killed half way, another drive must still wait for a restart."""
        before = cleanroomchecks.opened_before()
        self.back.append(lambda: self._unmark(before))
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
    def _take_marks_away(*others):
        """The marks that say that a drive is open, and others if named, are there no more."""
        for path in (cleanroomsteps.CLIENT, cleanroomsteps.OPEN, *others):
            if at(path).exists():
                at(path).unlink()

    def _unmark(self, before):
        self._take_marks_away(*([] if before else [OPENED, cleanroomsteps.PROGRAMS]))

    def start_again(self):
        """Start the programs that ran, with what they say on the drive, unless they are to stay stopped; those that did not start, with why."""
        if not self.units:
            return []
        before = cleanroomsteps.outputs(self.units)
        self.step(lambda: cleanroomsteps.put_outputs(before), cleanroomsteps.output_to, self.units, f"{self.held}/boot")
        if self.pages_stopped:
            may = [unit for unit in self.units if unit not in [page.unit for page in self.settings.pages]]
            self.say(f"left stopped, as told: {', '.join(map(cleanroomsteps.program_name, self.units))}{'; to start one: sudo ./server-boot --here start --who WHO --name NAME' if may else ''}")
            return []
        self.back.append(lambda: cleanroomsteps.stop_programs(self.units))
        left = [unit for unit in cleanroomsteps.programs_to_leave() if unit in self.units]
        started = [unit for unit in self.units if unit not in left]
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


def _not_opened(opening, why):
    """Undo what was done; the NotOpened that says how it ended."""
    ignore_stops()                       # the way back is not cut off
    left = cleanroomsteps.undo(opening.back)
    if left:
        open_still = "" if opening.locked else f"{opening.code} is NOT locked, "
        return NotOpened(f"{why}; {open_still}and not all could be put back ({'; '.join(left)}): restart the machine before anything else", 4)
    if not opening.unlocked:
        return NotOpened(f"{opening.code} was not unlocked; nothing was changed", 3)
    return NotOpened(f"{why}; {opening.code} is locked, and all is as it was{cleanroomsteps.but_for_services(opening.services, opening.stopping)}", 3)


def open_drive(code, settings, say, lost=False, pages_stopped=False):
    """Unlock the drive and take every step; what is wrong though the drive is open, as a list, and whether the drive hides something of the machine's. A NotOpened if it is not open. lost: the main drive is lost, so a backup may be opened.
    pages_stopped: the programs that start with the machine are not started again."""
    say("type the drive's passphrase: nothing is shown as you type")
    device = cleanroomchecks.device_of(code)
    opening = _Opening(code, settings, say, lost, pages_stopped)
    with stopping_once():
        return _opened(opening, device)


def _opened(opening, device):
    with contextlib.ExitStack() as stack:           # so that the way back, too, says when a step of it stands still
        return _open_and_start(opening, device, stack)


def _open_and_start(opening, device, stack):
    try:
        if not opening.unlock(device):
            raise NotOpened(f"{opening.code} was not unlocked; nothing was changed", 3)
        quiet, say = stack.enter_context(cleanroomquiet.Quiet(opening.code, ". Ctrl-C is heard once this step has ended")), opening.say
        opening.say = lambda line: (say(line), quiet.heard())
        opening.open()
        opening.note_scope()
        seen = cleanroomtop.look(opening.place)
        wrong = [*([seen] if seen else []), *opening.start_again()]
        ignore_stops()                   # it is open, and that must be said
        return wrong, opening.hides
    except NotOpened:
        raise
    except Exception as error:
        raise _not_opened(opening, cleanroomsteps.in_plain_words(error)) from error
    except KeyboardInterrupt:
        raise _not_opened(opening, "stopped by hand") from None
