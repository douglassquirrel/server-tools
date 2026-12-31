"""cleanroom backup: the main drive, opened so that it can only be read, copied onto its backup; both locked after it. PLAN.md, question 117 (qiang's Request 21)."""
import contextlib
import errno
import os
import re
import shutil
import signal
import subprocess
import time

from servertools import (
    cardapart,
    cardleft,
    cleanroombackup,
    cleanroomchecks,
    cleanroomlog,
    cleanroomquiet,
    cleanroomroom,
    cleanroomsteps,
    cleanroomtop,
    cleanroomtyped,
    typed,
)
from servertools.cleanroombackup import LOG, MARK
from servertools.cleanroomchecks import OPENED, WORK, at
from servertools.cleanroomclose import leak_check, marks_away
from servertools.drivemarks import BACKING
from servertools.serverplace import last_line
from servertools.serverreadonly import Failed
from servertools.stops import (
    holding_stops,
    ignore_stops,
    putting_off_stops,
    stopping_once,
)

PLACES = "/mnt/cleanroom-backup"
MAIN_AT, COPY_AT = f"{PLACES}/main", f"{PLACES}/copy"
RSYNC_ENDS_WITHIN = 5            # seconds that rsync's processes are given to end once they are asked to, and as many once they are killed
LISTED = 20                      # names of each kind that are said; the record has all of them
KEEP = (f"--exclude=/{MARK}", f"--exclude=/{LOG}/")
HALF_DONE = f"{COPY_AT}/{LOG}/half-done"          # where rsync has a file until it is whole: what a power cut leaves there is not taken for somebody's work on the backup, and the next copy clears it away
BOTH_LOCKED = "; both drives are locked"


class Stopped(Exception):
    """The run is over, and was not well: why, in words, and the exit code."""

    def __init__(self, words, code):
        super().__init__(words)
        self.code = code


def ask(question):
    """Ask a question at the terminal; the answer, "" for the end of the input."""
    try:
        with cleanroomtyped.a_question():
            return input(question)
    except EOFError:
        return ""


class _OnTheBackup(Failed):
    """Something of our own could not be written on the backup. full: for want of room."""

    def __init__(self, words, full):
        super().__init__(words)
        self.full = full


class _NothingCopied(_OnTheBackup):
    """The folder for half files, without which rsync copies nothing."""


class _NoMark(_OnTheBackup):
    """The mark that makes the drive a backup: the copy is whole and compared by then."""


class RsyncFault(Failed):
    """rsync did not do all: its last line. lines: what it said of files, a line each; unread: the names, as it writes them, of those that it could not read on the main drive; full: whether it ran out of room."""

    def __init__(self, stderr, code):
        super().__init__(last_line(stderr) or f"rsync ended with exit {code}")
        said = stderr.replace(str(at("/")).rstrip("/"), "").splitlines()
        self.full = os.strerror(errno.ENOSPC) in stderr
        self.lines = [line for line in said if f'"{PLACES}/' in line]
        self.unread = [found[1] for found in (re.search(f'"{MAIN_AT}/(.*)"', line) for line in self.lines) if found]


def _rsync(*flags, runs_on, more=()):
    """Run rsync from the main drive to its backup; what it said, or a RsyncFault. It has a group of its own, and nothing of that outlives this, however it ends: a process of rsync's that is in the midst of a file's checksum
    hears no stop before the end of that file, and until then the drive cannot be unmounted. runs_on is told the numbers of those that do not end even so."""
    argv = ["rsync", *flags, "--delete", *KEEP, *more, f"{at(MAIN_AT)}/", f"{at(COPY_AT)}/"]
    child = None
    try:
        with putting_off_stops():          # a stop in this very instant would leave it with nobody who knows of it
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        out, err = child.communicate()
    except OSError as error:
        raise Failed(f"rsync: {error.strerror}") from None
    finally:
        if child:
            with holding_stops():
                left = _end_group(child)
            if left:
                runs_on(left)
    if child.returncode != 0:
        raise RsyncFault(err, child.returncode)
    return out


def _end_group(child):
    """Have what is left of rsync's group end: asked first, so that it takes its half-written file away, then killed. The numbers of those that run all the same: the kernel lets go of no process that waits for a drive that hangs.
    A group that was found empty is sent nothing: its number may be anybody's by then."""
    left = _left_of(child)
    for number in (signal.SIGTERM, signal.SIGKILL):
        if not left:
            break
        with contextlib.suppress(ProcessLookupError, PermissionError):          # macOS says the second of a group whose last members are ending
            os.killpg(child.pid, number)
        until = time.monotonic() + RSYNC_ENDS_WITHIN
        while left and time.monotonic() < until:
            time.sleep(0.1)
            left = _left_of(child)
    child.stdout.close()
    child.stderr.close()
    return left


def _left_of(child):
    """The numbers of the processes of its group that have not ended. That there are none is the kernel's word, or that ps shows none but the dead: where ps does not say, or does not show a group that the kernel has, the group's own number."""
    child.poll()
    if not cardleft.kernel_has(child.pid):          # macOS says "not permitted" of a group of which only the dead are left: it is there
        return []
    found = cardleft.members(child.pid)
    return [number for number, over in found if not over] if found else [child.pid]


class _Run:
    """One run: what was done so far, and how to undo it."""

    def __init__(self, main, backup, adopt, allow, right, say, settings):
        self.main, self.backup, self.adopt, self.allow, self.right, self.say, self.settings = main, backup, adopt, allow, right, say, settings
        self.back, self.unlocked, self.mounted, self.services, self.stopping = [], [], [], [], []      # services, stopping: the card's that were stopped, and the one whose STOP had begun
        self.once_locked, self.stopped = cleanroomsteps.OnceLocked(), []          # stopped: the programs of server-boot's that were
        self.changes, self.how, self.record = None, None, []
        self.delete_first = False          # there is room only once what the main drive no longer has is deleted
        self.asked, self.locked = None, []           # asked: the drive that cryptsetup is asked to unlock, while how that ended is not known; locked: those that the way back locked

    def _unlock(self, code):
        """Have cryptsetup unlock a drive. Its way back is known before it begins: a stop may come when it is done and nobody has said so."""
        device = cleanroomchecks.device_of(code)
        self.back.append(lambda: self._lock(code))
        self.asked = code
        if not cleanroomsteps.unlock(device, code):
            self.say(cleanroomsteps.NOT_ASKED_ANY_MORE)
            raise Failed(f"{code} was not unlocked")          # still asked: the way back looks whether it is so
        self.unlocked.append(code)
        self.asked = None

    def _lock(self, code):
        if code not in self.unlocked and self.asked == code and cleanroomsteps.is_unlocked(code):
            self.unlocked.append(code)
        if self.asked == code:
            self.asked = None            # it is known now
        if code in self.unlocked:
            cleanroomsteps.lock(code)
            self.locked.append(code)

    def put_back(self):
        """Undo what was done, last first; what could not be undone, in words. While a drive is not locked the marks stay and nothing starts."""
        left = cleanroomsteps.undo(self.back)
        return left if self.stays_marked() else left + self.once_locked.put_back()

    def stays_marked(self):
        return bool(self.asked or set(self.unlocked) - set(self.locked))

    def prepare(self):
        """Everything up to the copy: nothing is written on a drive until the word is given."""
        self._mark_opened()
        came = cleanroomchecks.came_meanwhile(self.settings.card)        # who asks for the mark from now on finds it, and who began before it stands in the work disk
        if came:
            raise Failed(came)
        for code in (self.main, self.backup):
            self._unlock(code)
        at(PLACES).mkdir(parents=True, exist_ok=True)
        at(PLACES).chmod(0o700)              # root's alone: the top of a drive may let other accounts through, and no page is stopped yet
        for code, place in ((self.main, MAIN_AT), (self.backup, COPY_AT)):
            self.back.append(lambda code=code, place=place: cleanroomsteps.umount_if_mounted(code, place))      # before the mount: a stop may come when it is made and nobody has said so
            cleanroomsteps.mount(code, place, "ro,nosuid,nodev")
            self.mounted.append((code, place))
        self._roots_alone()
        self.say(f"{self.main} is unlocked and mounted read-only at {MAIN_AT}; {self.backup} at {COPY_AT}")
        self.how = cleanroombackup.check_pair(self.main, self.backup, self._mark_of(self.main, MAIN_AT), self._mark_of(self.backup, COPY_AT), self.adopt,
                                              self._name_of(self.backup, COPY_AT))
        if self.how == "ok":
            self.say(f"{self.backup} is the backup of {self.main}, as its mark says")
        else:
            self.say(f"{self.backup} has no mark yet: --adopt was given, so it is taken as the backup of {self.main} once the copy is made and compared")
        self._look()

    def _roots_alone(self):
        """Refuse a drive on which root is to write where another account may have put something, while both can only be read. During the copy only root reaches them: it is what lay there before that counts."""
        for code, why in ((self.main, cleanroomtop.why_not_roots_top(self.main, MAIN_AT)), (self.backup, cleanroomtop.why_not_roots_top(self.backup, COPY_AT)),
                          (self.backup, cleanroomtop.why_not_roots_record(self.backup, COPY_AT, LOG))):
            if why:
                raise Failed(f"{code}: {why}")

    def _mark_opened(self):
        """At once: if we are killed half way, another drive must still wait for a restart. The backup's code is put, so that not even the main drive is opened before it."""
        before = cleanroomchecks.opened_before()
        self.once_locked.marks.append(lambda: at(OPENED).unlink(missing_ok=True) if before is None else cleanroomsteps.write(OPENED, f"{before}\n"))
        cleanroomsteps.write(OPENED, f"{self.backup}\n")
        self.once_locked.marks.append(lambda: at(BACKING).unlink(missing_ok=True))
        cleanroomsteps.write(BACKING,f"{self.backup}\n")

    @staticmethod
    def _mark_of(code, place):
        try:
            return cleanroombackup.read_mark(place)
        except Failed as failed:
            raise Failed(f"{code} carries a mark that cannot be read ({failed})") from None

    @staticmethod
    def _name_of(code, place):
        try:
            return cleanroombackup.read_name(place)
        except Failed as failed:
            raise Failed(f"{code}: {failed}") from None

    def _rsync(self, *flags, more=()):
        """rsync; where it fails, each file that it names is said, and how to bring back those that the main drive cannot read."""
        try:
            return _rsync(*flags, runs_on=self._say_that_rsync_runs_on, more=more)
        except RsyncFault as fault:
            for line in fault.lines + self._of_the_unread(fault.unread):
                self.say(line)
            raise

    def _of_the_unread(self, names):
        """What to do about files that the main drive cannot give: the lines that bring back those that the backup has, and where to look for the others, which may have been renamed."""
        there = [name for name in names if os.path.lexists(os.path.join(os.fsencode(at(COPY_AT)), cleanroombackup.raw_name(name)))]
        old = (f"its old copy was among what was deleted on {self.backup} to make room" if self.delete_first
               else f"its good copy is on {self.backup} still, under the old name: look for that before anything else is done with either drive")
        lost = [f"{self.main} cannot give {name}, and {self.backup} has no file of that name: if it was renamed or moved on {self.main}, {old}" for name in names if name not in there]
        return lost + (self._to_bring_back(there) if there else [])

    def _say_that_rsync_runs_on(self, numbers):
        """Which drive the processes of rsync's that do not end still use, as far as that can be told."""
        used = []
        for code, place in self.mounted:
            here = {holder[0] for holder in (*cleanroomchecks.with_files_open(place, writing=False), *cleanroomchecks.standing(place))}.intersection(numbers)
            if here:
                used.append(f"{code} is in use by it (process {', '.join(map(str, sorted(here)))})")
        words = "; ".join(used) or f"{' or '.join(code for code, _ in self.mounted)} may be in use by it (process {', '.join(map(str, numbers))})"
        self.say(f"rsync was asked to end, then killed, and still runs: {words}, and cannot be locked before it has ended")

    def _to_bring_back(self, names):
        return cleanroombackup.lines_to_bring_back(self.main, self.backup, names)

    def _look(self):
        """What would change; refused, with nothing copied, if it is too much."""
        total, (modified, name) = cleanroombackup.scan(COPY_AT)
        _, (newest_main, _) = cleanroombackup.scan(MAIN_AT)
        newer = name if modified > newest_main else None
        c = self.changes = cleanroombackup.parse_changes(self._rsync("-aHAXnci"))
        self.record = [f"to copy {self.main} onto {self.backup}: {len(c.new)} new, {len(c.changed)} changed, {len(c.deleted)} deleted, {len(c.touched)} only touched"
                       + (f", {len(c.doubtful)} with the same size and time but other content" if c.doubtful else "")]
        for kind in ("new", "changed", "deleted"):
            self.record += [f"  {kind}: {name}" for name in getattr(c, kind)]
        doubtful = [f"  the same size and time, but other content: {name}" for name in c.doubtful]
        self.record += doubtful
        self.say(self.record[0])
        for line in doubtful:            # all of them, always: one of the two copies is damaged
            self.say(line)
        for kind in ("new", "changed", "deleted"):
            names = getattr(c, kind)
            for name in names[:LISTED]:
                self.say(f"  {kind}: {name}")
            if len(names) > LISTED:
                self.say(f"  {kind}: and {len(names) - LISTED} more (the record has them all)")
        why = cleanroombackup.why_stop(c, total, newer, self.allow, self.right, self.main, self.backup)
        if why:
            for line in self._to_bring_back(c.doubtful) if c.doubtful and not self.right else []:
                self.say(line)
            raise Failed(f"stopped, before anything was copied: {why}")
        room = cleanroomroom.for_the_copy(c, MAIN_AT, COPY_AT, HALF_DONE, (self.main, self.backup))
        if room.why:
            raise Failed(f"stopped, before anything was copied: {room.why}")
        self.delete_first = room.delete_first
        for note in room.notes:
            self.say(note)
        want = f"{self.main} {self.backup}" if self.how == "adopt" else "yes"
        question = (f"Copy {self.main} onto {self.backup} now, and take {self.backup} as its backup? Type the two codes, {want}: " if self.how == "adopt"
                    else f"Copy {self.main} onto {self.backup} now? Type yes: ")
        if ask(question).strip() != want:
            raise Failed(f"not copied: {want} was not typed")

    def quiet(self):
        """After the word is given: server-boot's programs and the card's services stopped, the backup writable and the command log on it, no one writing on /data/work, which is read-only until the restart; the leak check counts from here."""
        running = cleanroomsteps.running_programs()
        if running:
            self.stopped = running
            self.once_locked.programs.append(lambda: cleanroomsteps.start_as_before(running))
            cleanroomsteps.stop_programs(running)
        if self.settings.card:
            cardapart.stop_services(self.settings.card, self.services, self.stopping)
        stopped = [*map(cleanroomsteps.program_name, running), *(f"the card's service {name}" for name in self.services)]
        if stopped:
            self.say(f"stopped for now: {', '.join(stopped)}")
        cleanroomsteps.remount(COPY_AT, "rw")
        self.once_locked.move_logs(self.back, f"{COPY_AT}/{LOG}/audit", self.say)
        self.say(f"the command log is on {self.backup} now, and the journal in memory")
        cleanroomchecks.refuse_who_is_left()         # only now: until the command log is moved, auditd writes in /data/work/log
        self.once_locked.close_work()
        cleanroomchecks.refuse_who_is_left()         # once more: from now on card can note no job, and so start no service, but until just now it could
        page = cleanroomchecks.running_pages(self.settings.pages, cleanroomchecks.LAST)
        if page:
            raise Failed(f"a page that must not run while a private drive is open runs: {page}")
        self.say(f"{WORK} is read-only until the next start")
        cleanroomsteps.write(OPENED, f"{self.backup}\n")

    def copy(self):
        """Copy, write all of it out to the backup, compare; the names that still differ afterwards. By content (-c), as it is compared: a file that a failed write left wrong at the right size and time would never be mended.
        Written out first, as rsync does not wait for the drive; then what the kernel holds in memory is let go, so that the comparing reads what the drives themselves hold."""
        self.say(f"copying {self.main} onto {self.backup} ...")
        if self.delete_first:
            self._rsync("-aHAX", more=["--existing", "--ignore-existing"])          # deletes, and does nothing else
        half_done = [f"--temp-dir={at(HALF_DONE)}"] if self._half_done_ready() else []
        self._rsync("-aHAXc", more=["--delete-after", *half_done])          # after: the old copy of what was renamed stays until the new one is whole, and all of them stay where a file could not be read
        self.say(f"writing it out to {self.backup}: this may take some minutes, and Ctrl-C is heard once it has ended")
        self._write_out("what was copied")
        if not cleanroomchecks.is_there(self.backup):
            raise Failed(f"{self.backup} was pulled out")
        cleanroomsteps.read_anew()
        self.say("comparing the two, both read anew from the drives: this may take as long as the copy")
        left = cleanroombackup.parse_changes(self._rsync("-aHAXnci"))
        names = [*left.new, *left.changed, *left.doubtful, *left.deleted, *left.touched]
        if self.how == "adopt" and not names:
            self._mark()
        return names

    def _half_done_ready(self):
        """An empty folder for what rsync has not finished, root's alone; whether it is there. One that is there is emptied and stays: on a full drive the command log would take its room. Without it nothing can be copied, but where nothing is to be
        copied, the two can be compared."""
        folder = at(HALF_DONE)
        try:
            if folder.is_dir():
                for path in folder.iterdir():
                    shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
                folder.chmod(0o700)
            else:
                folder.mkdir(mode=0o700)
        except OSError as error:
            full, c = error.errno == errno.ENOSPC, self.changes
            if full and not (c.new or c.changed or c.doubtful):
                return False
            raise _NothingCopied(f"{HALF_DONE} cannot be made ready: {error.strerror}", full) from None
        return True

    def _mark(self):
        """Mark the drive as the backup, on the drive itself before the two are called the same. It is written first in the log's folder, which is not copied, compared or counted."""
        try:
            cleanroomsteps.keep_whole(at(f"{COPY_AT}/{MARK}"), cleanroombackup.mark_text(self.main, self.backup), at(f"{COPY_AT}/{LOG}/pair.new"))
        except OSError as error:
            raise _NoMark(f"the mark cannot be written on {self.backup}: {error.strerror}", error.errno == errno.ENOSPC) from None

    def again(self):
        """How this run is asked for once more."""
        return f"run once more: {typed.line('cleanroom', 'backup', self.main, self.backup, *(['--adopt'] if self.adopt else []))}"

    def write_record(self, result):
        """Keep the record of the run on the backup; it is not copied, and never over another. Whether it is kept: the copy is made and compared by then, and is no worse without it."""
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        text = f"cleanroom backup of {self.main} onto {self.backup}, {stamp}\n" + "\n".join(self.record) + f"\nresult: {result}\n"
        path = f"{COPY_AT}/{LOG}/backup-{stamp}.txt"
        try:
            cleanroomsteps.write(path, text)
        except Failed as failed:
            with contextlib.suppress(OSError):
                at(path).unlink()          # half a record
            way_on = f"; before the next backup, {cleanroomroom.way_on(self.main, self.backup)}" if os.strerror(errno.ENOSPC) in str(failed) else ""
            self.say(f"NOT OK: the record of this run cannot be kept on {self.backup} ({failed}): the copy itself is not touched by that{way_on}")
            return False
        self.say(f"the record of this run is on {self.backup}, in {LOG}")
        return True

    def _write_out(self, what):
        try:
            cleanroomsteps.write_out(COPY_AT)
        except Failed as failed:
            cleanroomsteps.note_unwritten(self.backup)
            raise Failed(f"{what} did not reach {self.backup} ({failed})") from None

    def shut(self, quiet):
        """The command log back in memory; the mark and the record written out; both drives unmounted and locked, the backup first."""
        cleanroomsteps.log_to_memory(self.say)
        with quiet.writing():
            self._write_out("the record of this run, or the mark,")
        for _, place in reversed(self.mounted):
            cleanroomsteps.umount(place)
            quiet.heard()
        self.mounted = []
        if not cleanroomchecks.is_there(self.backup):
            raise Failed(f"{self.backup} was pulled out before it was locked")
        for code in reversed(list(self.unlocked)):
            cleanroomsteps.lock(code)
            self.unlocked.remove(code)          # one at a time: the way back would find a drive that is locked already not to be one


def _locked(run):
    """Words for the drives that were unlocked, and are locked again."""
    drives = list(reversed(run.unlocked))
    return "nothing was changed" if not drives else f"{' and '.join(drives)} {'is' if len(drives) == 1 else 'are'} locked, and all is as it was"


def _still_unlocked(run):
    """Which of the two drives is not locked, or may not be, in words; "" if both are."""
    left = [code for code in (run.main, run.backup) if cleanroomsteps.may_be_unlocked(code)]
    return f"; {' and '.join(left)} {'is' if len(left) == 1 else 'are'} NOT locked: do not unplug {'it' if len(left) == 1 else 'them'}: run {typed.line('cleanroom', 'close')}" if left else ""


def _not_done(run, why):
    """Undo what was done; the Stopped that says how it ended."""
    ignore_stops()                       # the way back is not cut off
    left = run.put_back()
    if left:
        stay = cleanroomsteps.marks_stay(run.stopped) if run.stays_marked() else ""
        return Stopped(f"{why}{_still_unlocked(run)}; and not all could be put back ({'; '.join(left)}): restart the machine before anything else{stay}", 4)
    return Stopped(f"{why}; {_locked(run)}{cleanroomsteps.but_for_services(run.services, run.stopping)}", 3)


def backup_drives(main, backup, adopt, allow, right, say, settings):
    """Copy the main drive onto its backup; the exit code. A Stopped if it did not end well."""
    with stopping_once(cleanroomsteps.STOPPING):
        return _backed_up(main, backup, adopt, allow, right, say, settings)


def _backed_up(main, backup, adopt, allow, right, say, settings):
    run = _Run(main, backup, adopt, allow, right, say, settings)
    say(f"type the passphrase of {main}, then that of {backup}: nothing is shown as you type")
    copying, after = False, "the backup can be run again: the main drive was only read"
    try:
        run.prepare()
        with cleanroomquiet.Quiet(backup, ". Ctrl-C is heard once this step has ended", after):
            run.quiet()
        copying = True
        names = run.copy()
        ignore_stops()                   # from here on nothing cuts the locking off
    except (Exception, KeyboardInterrupt) as error:
        why = "stopped by hand" if isinstance(error, KeyboardInterrupt) else cleanroomsteps.in_plain_words(error)
        if not copying:
            raise _not_done(run, why) from error
        full = getattr(error, "full", False)
        room = f"{cleanroomroom.way_on(main, backup)}; " if full else ""
        raise Stopped(f"{why}{_end_anyway(run, full)}; {_how_far(run, error)}: {room}restart the machine, and {run.again()}", 4) from error
    return _ended(run, names, after)


def _how_far(run, error):
    """How far a copy had come that ended with this."""
    if isinstance(error, _NothingCopied):
        return "nothing was copied"
    if isinstance(error, _NoMark):
        return f"the copy is whole, but without its mark {run.backup} is not taken as the backup of {run.main} yet"
    return f"the copy stopped half way: the main drive is unharmed, and {run.backup} holds some of it"


def _ended(run, names, after):
    """After the copy: say how the two compare, keep the record, lock both drives, make the leak check; the exit code."""
    main, backup, say = run.main, run.backup, run.say
    same = not names
    result = "the two are the same" if same else f"NOT the same after the copy: {', '.join(names)}"
    if same:
        say("copied, and compared: the two are the same")
    else:
        say(f"NOT the same after the copy: {', '.join(names)}: after the restart, {run.again()}")
    try:
        with cleanroomquiet.Quiet(backup, after=after) as quiet:
            kept = run.write_record(result)
            kept = cleanroomlog.is_whole(say) and kept
            run.shut(quiet)
    except Exception as error:
        raise Stopped(f"{cleanroomsteps.in_plain_words(error)}{_end_anyway(run)}; restart the machine", 4) from error
    clean = leak_check([main, backup], say)
    marks_away()
    say(f"{main} and {backup} are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot")
    return 0 if same and kept and clean else 1


def _end_anyway(run, full=False):
    """Whatever has been done, lock the drives: every step that can be taken, whatever fails; then the leak check. Which drive is not locked, or that both are, and what could not be done, in words: where one is not, `close` makes that check, once it is. full: the copy ran out of room, which stops the command log too; after any other fault the log is not looked at, as the drive may hang."""
    ignore_stops()
    if full:
        cleanroomlog.is_whole(run.say)
    else:
        cleanroomlog.say_if_not_looked(run.say)
    left = cleanroomsteps.undo([*(lambda code=code: cleanroomsteps.lock(code) for code in run.unlocked), *(lambda code=code, place=place: cleanroomsteps.umount_if_mounted(code, place) for code, place in run.mounted),
                                lambda: cleanroomsteps.log_to_memory(run.say)])
    open_still = _still_unlocked(run)
    if not open_still:
        leak_check([run.main, run.backup], run.say)
        marks_away()
    return (open_still or BOTH_LOCKED) + (f" ({'; '.join(left)})" if left else "")

