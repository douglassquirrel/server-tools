"""cleanroom backup: the main drive, opened so that it can only be read, copied onto its backup; both locked after it. PLAN.md, question 117 (qiang's Request 21)."""
import subprocess
import time

from servertools import cleanroombackup, cleanroomchecks, cleanroomsteps, leakcheck
from servertools.cleanroombackup import LOG, MARK
from servertools.cleanroomchecks import OPENED, WORK, at
from servertools.cleanroomclose import MEMORY_LOG
from servertools.serverplace import last_line
from servertools.serverreadonly import Failed, Machine
from servertools.stops import ignore_stops, stopping_once

PLACES = "/mnt/cleanroom-backup"
MAIN_AT, COPY_AT = f"{PLACES}/main", f"{PLACES}/copy"
LISTED = 20                      # names of each kind that are said; the record has all of them
KEEP = (f"--exclude=/{MARK}", f"--exclude=/{LOG}/")


class Stopped(Exception):
    """The run is over, and was not well: why, in words, and the exit code."""

    def __init__(self, words, code):
        super().__init__(words)
        self.code = code


def ask(question):
    """Ask a question at the terminal; the answer."""
    return input(question)


def _rsync(*flags, source, target):
    """Run rsync; what it said, or a Failed with its last line."""
    argv = ["rsync", *flags, "--delete", *KEEP, f"{at(source)}/", f"{at(target)}/"]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError as error:
        raise Failed(f"rsync: {error.strerror}") from None
    if done.returncode != 0:
        raise Failed(last_line(done.stderr) or f"rsync ended with exit {done.returncode}")
    return done.stdout


class _Run:
    """One run: what was done so far, and how to undo it."""

    def __init__(self, main, backup, adopt, allow, say, settings):
        self.main, self.backup, self.adopt, self.allow, self.say, self.settings = main, backup, adopt, allow, say, settings
        self.back, self.unlocked, self.mounted, self.services = [], [], [], []
        self.changes, self.how, self.record = None, None, []
        self.asked = None                # the drive that cryptsetup is asked to unlock, while how that ended is not known

    def undo(self):
        """Undo all that was done, last first; what could not be undone, in words."""
        left = []
        for back in reversed(self.back):
            try:
                back()
            except (Failed, OSError) as failed:
                left.append(str(failed))
        return left

    def _unlock(self, code):
        """Have cryptsetup unlock a drive. Its way back is known before it begins: a stop may come when it is done and nobody has said so."""
        device = cleanroomchecks.find_drives(code)[0].device
        self.back.append(lambda: self._lock(code))
        self.asked = code
        well = cleanroomsteps.unlock(device, code)
        if well:
            self.unlocked.append(code)
        self.asked = None
        if not well:
            raise Failed(f"{code} was not unlocked")

    def _lock(self, code):
        if code not in self.unlocked and self.asked == code and cleanroomsteps.is_unlocked(code):
            self.unlocked.append(code)
        if code in self.unlocked:
            cleanroomsteps.lock(code)

    def prepare(self):
        """Everything up to the copy: nothing is written on a drive until the word is given."""
        self._mark_opened()
        for code in (self.main, self.backup):
            self._unlock(code)
        for code, place in ((self.main, MAIN_AT), (self.backup, COPY_AT)):
            self.back.append(lambda code=code, place=place: cleanroomsteps.umount_if_mounted(code, place))      # before the mount: a stop may come when it is made and nobody has said so
            cleanroomsteps.mount(code, place, "ro,nosuid,nodev")
            self.mounted.append(place)
        self.say(f"{self.main} is unlocked and mounted read-only at {MAIN_AT}; {self.backup} at {COPY_AT}")
        self.how = cleanroombackup.check_pair(self.main, self.backup, self._mark_of(self.main, MAIN_AT), self._mark_of(self.backup, COPY_AT), self.adopt)
        if self.how == "ok":
            self.say(f"{self.backup} is the backup of {self.main}, as its mark says")
        else:
            self.say(f"{self.backup} has no mark yet: --adopt was given, so it is taken as the backup of {self.main} once the copy is made and compared")
        self._look()

    def _mark_opened(self):
        """At once: if we are killed half way, another drive must still wait for a restart. The backup's code is put, so that not even the main drive is opened before it."""
        before = cleanroomchecks.opened_before()
        self.back.append(lambda: at(OPENED).unlink(missing_ok=True) if before is None else cleanroomsteps.write(OPENED, f"{before}\n"))
        cleanroomsteps.write(OPENED, f"{self.backup}\n")

    @staticmethod
    def _mark_of(code, place):
        try:
            return cleanroombackup.read_mark(place)
        except Failed as failed:
            raise Failed(f"{code} carries a mark that cannot be read ({failed})") from None

    def _look(self):
        """What would change; refused, with nothing copied, if it is too much."""
        total, (modified, name) = cleanroombackup.scan(COPY_AT)
        _, (newest_main, _) = cleanroombackup.scan(MAIN_AT)
        newer = name if modified > newest_main else None
        c = self.changes = cleanroombackup.parse_changes(_rsync("-aHAXnci", source=MAIN_AT, target=COPY_AT))
        self.record = [f"to copy {self.main} onto {self.backup}: {len(c.new)} new, {len(c.changed)} changed, {len(c.deleted)} deleted, {len(c.touched)} only touched"]
        for kind in ("new", "changed", "deleted"):
            self.record += [f"  {kind}: {name}" for name in getattr(c, kind)]
        self.say(self.record[0])
        for kind in ("new", "changed", "deleted"):
            names = getattr(c, kind)
            for name in names[:LISTED]:
                self.say(f"  {kind}: {name}")
            if len(names) > LISTED:
                self.say(f"  {kind}: and {len(names) - LISTED} more (the record has them all)")
        reasons = cleanroombackup.judge(c, total, newer, self.allow)
        if reasons:
            raise Failed(f"stopped, before anything was copied: {'; '.join(reasons)} (--allow-deletions goes on all the same)")
        want = f"{self.main} {self.backup}" if self.how == "adopt" else "yes"
        question = (f"Copy {self.main} onto {self.backup} now, and take {self.backup} as its backup? Type the two codes, {want}: " if self.how == "adopt"
                    else f"Copy {self.main} onto {self.backup} now? Type yes: ")
        if ask(question).strip() != want:
            raise Failed(f"not copied: {want} was not typed")

    def quiet(self):
        """After the word is given: server-boot's programs and the card's services stopped, the backup writable and the command log on it, no one writing on /data/work, which is read-only until the restart; the leak check counts from here."""
        running = cleanroomsteps.running_programs()
        if running:
            self.back.append(lambda: cleanroomsteps.run("systemctl", "start", *running))
            cleanroomsteps.stop_programs(running)
        if self.settings.card:
            cleanroomsteps.stop_services(self.settings.card, self.services)
        stopped = [*map(cleanroomsteps.program_name, running), *(f"the card's service {name}" for name in self.services)]
        if stopped:
            self.say(f"stopped for now: {', '.join(stopped)}")
        cleanroomsteps.remount(COPY_AT, "rw")
        before = cleanroomsteps.read_audit_conf()
        self.back.append(lambda: cleanroomsteps.put_audit_conf(before))
        cleanroomsteps.log_to(f"{COPY_AT}/{LOG}/audit")
        self.back.append(cleanroomsteps.journal_as_before)
        cleanroomsteps.journal_in_memory()
        self.say(f"the command log is on {self.backup} now, and the journal in memory")
        held = cleanroomchecks.holders(WORK)           # only now: until the command log is moved, auditd writes in /data/work/log
        if held:
            raise Failed(f"still writing on {WORK}: {cleanroomchecks.in_words(held)}")
        self.back.append(lambda: None if WORK in Machine().writable else cleanroomsteps.make_work("rw"))
        cleanroomsteps.make_work("ro")
        self.say(f"{WORK} is read-only until the next start")
        cleanroomsteps.write(OPENED, f"{self.backup}\n")

    def copy(self):
        """Copy, compare; the names that still differ afterwards."""
        self.say(f"copying {self.main} onto {self.backup} ...")
        _rsync("-aHAX", source=MAIN_AT, target=COPY_AT)
        left = cleanroombackup.parse_changes(_rsync("-aHAXnci", source=MAIN_AT, target=COPY_AT))
        names = [*left.new, *left.changed, *left.deleted, *left.touched]
        if self.how == "adopt" and not names:
            cleanroomsteps.write(f"{COPY_AT}/{MARK}", cleanroombackup.mark_text(self.main, self.backup))
        return names

    def write_record(self, result):
        """Keep the record of the run on the backup; it is not copied, and never over another."""
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        text = f"cleanroom backup of {self.main} onto {self.backup}, {stamp}\n" + "\n".join(self.record) + f"\nresult: {result}\n"
        cleanroomsteps.write(f"{COPY_AT}/{LOG}/backup-{stamp}.txt", text)
        self.say(f"the record of this run is on {self.backup}, in {LOG}")

    def shut(self):
        """The command log back in memory; both drives unmounted and locked, the backup first."""
        cleanroomsteps.log_to(MEMORY_LOG)
        self.say("the command log is in memory now, until the next start")
        for place in reversed(self.mounted):
            cleanroomsteps.umount(place)
        self.mounted = []
        for code in reversed(self.unlocked):
            cleanroomsteps.lock(code)
        self.unlocked = []

    def written(self):
        """Say whether anything was written to the machine's own disks while the drives were open; whether nothing was."""
        try:
            since = at(OPENED).stat().st_mtime
        except OSError:
            return True
        found, unread = leakcheck.written_since(since, [])
        both = f"{self.main} and {self.backup}"
        if not found and not unread:
            self.say(f"leak check: nothing was written to the machine's own disks while {both} were open")
            return True
        self.say(f"leak check: NOT OK: written to the machine's own disks while {both} were open:")
        for line in leakcheck.written_lines(found, unread):
            self.say(line)
        return False


def _locked(run):
    """Words for the drives that were unlocked, and are locked again."""
    drives = list(reversed(run.unlocked))
    return "nothing was changed" if not drives else f"{' and '.join(drives)} {'is' if len(drives) == 1 else 'are'} locked, and all is as it was"


def _still_unlocked(run):
    """Which of the two drives is not locked, or may not be, in words; "" if both are."""
    left = []
    for code in (run.main, run.backup):
        try:
            if cleanroomsteps.is_unlocked(code):
                left.append(code)
        except Failed:
            left.append(code)
    return f"; {' and '.join(left)} {'is' if len(left) == 1 else 'are'} NOT locked: do not unplug {'it' if len(left) == 1 else 'them'}: run sudo ./cleanroom close" if left else ""


def _not_done(run, why):
    """Undo what was done; the Stopped that says how it ended."""
    ignore_stops()                       # the way back is not cut off
    left = run.undo()
    if left:
        return Stopped(f"{why}{_still_unlocked(run)}; and not all could be put back ({'; '.join(left)}): restart the machine before anything else", 4)
    ended = _locked(run)
    many = len(run.services) > 1
    but = f", but for the card's service{'s' if many else ''} {', '.join(run.services)}, which {'are' if many else 'is'} stopped" if run.services else ""
    return Stopped(f"{why}; {ended}{but}", 3)


def backup_drives(main, backup, adopt, allow, say, settings):
    """Copy the main drive onto its backup; the exit code. A Stopped if it did not end well."""
    with stopping_once():
        return _backed_up(main, backup, adopt, allow, say, settings)


def _backed_up(main, backup, adopt, allow, say, settings):
    run = _Run(main, backup, adopt, allow, say, settings)
    say(f"type the passphrase of {main}, then that of {backup}: nothing is shown as you type")
    try:
        run.prepare()
        run.quiet()
    except (Failed, OSError) as failed:
        raise _not_done(run, str(failed)) from None
    except KeyboardInterrupt:
        raise _not_done(run, "stopped by hand") from None
    try:
        names = run.copy()
        ignore_stops()                   # from here on nothing cuts the locking off
    except (Failed, OSError, KeyboardInterrupt) as failed:
        words = "stopped by hand" if isinstance(failed, KeyboardInterrupt) else str(failed)
        _end_anyway(run)
        raise Stopped(f"{words}{_still_unlocked(run)}; the copy stopped half way: the main drive is unharmed, and {backup} holds some of it: restart the machine, and run cleanroom backup {main} {backup} again", 4) from None
    same = not names
    result = "the two are the same" if same else f"NOT the same after the copy: {', '.join(names)}"
    if same:
        say("copied, and compared: the two are the same")
    else:
        say(f"NOT the same after the copy: {', '.join(names)}: run cleanroom backup {main} {backup} again after the restart")
    try:
        run.write_record(result)
        run.shut()
    except (Failed, OSError) as failed:
        _end_anyway(run)
        raise Stopped(f"{failed}{_still_unlocked(run) or '; both drives are locked'}; restart the machine", 4) from None
    clean = run.written()
    say(f"{main} and {backup} are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot")
    return 0 if same and clean else 1


def _end_anyway(run):
    """Whatever has been done, lock the drives: every step that can be taken, whatever fails."""
    ignore_stops()
    for step in (lambda: cleanroomsteps.log_to(MEMORY_LOG), *(lambda place=place: cleanroomsteps.umount(place) for place in reversed(run.mounted)),
                 *(lambda code=code: cleanroomsteps.lock(code) for code in reversed(run.unlocked))):
        try:
            step()
        except (Failed, OSError):
            continue
