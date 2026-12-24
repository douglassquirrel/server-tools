"""work-backup: copies a machine's ordinary work onto a plain drive, once a month, and never anything private. PLAN.md, "work-backup"; Settled 240."""
import argparse
import contextlib
import os
import re
import signal
import sys
import time
from collections import namedtuple

from servertools import (
    cleanroomchecks,
    cleanroomsteps,
    serverreadonly,
    serverreport,
    workbackupdrive,
    workbackuplists,
)
from servertools.serverreadonly import Failed, Machine
from servertools.serverreport import Check
from servertools.workbackupdrive import Drive, DriveFailed, shown
from servertools.workbackuplists import SETTINGS, WORK, under

LISTED = 20                      # names of each kind that are said; the record on the drive has all of them
PIECE = 4096                     # a file takes whole pieces of this size on the drive
SPARE = 64 * 1024 * 1024
EACH = 30                        # seconds between two lines of how far it is
PLACE = "/mnt/work-backup"
CODE = re.compile(r"b[0-9]{2,3}")
OPTIONS = "nosuid,nodev,noexec"
THE_DRIVE = "one, encrypted, and none of the machine's own disks"
A_LIST = "a list that can be used"
DESCRIPTION = f"""\
work-backup --drive CODE [--new-drive] [--allow-deletions] [--dry-run]

Copies the machine's ordinary work, from {WORK}, onto the encrypted backup drive with the label CODE, such as b01: what is new or changed since the last run. The drive's passphrase
is asked for, and the drive is locked again however the run ends. Each file is read back from the drive before it takes its place, and at the end all the others on the drive are
read and compared too. The machine's own files are only read.

What is copied: the paths that each project names in backup.list, at the top of its current release (a path a line, inside the project's own folder), and the ALSO= paths of
{SETTINGS}. What NEVER= names there is never copied, whatever a list says. Links are not followed, and nothing on another disk is read.

It refuses while a private drive is open, or when one has been opened since the machine was started: restart first. At the machine itself, as root."""
EXIT_CODES = """\
exit codes:
  0  all is well (or --dry-run: nothing stands in the way)
  1  finished, but something is NOT OK: read its line
  2  bad arguments
  3  refused: nothing was changed
  4  stopped half way: the drive is full or gone, or it was stopped by hand; what is on the drive is whole: run it again. Or: the drive could not be locked: restart the machine"""


class Refused(Exception):
    """A look that was not well, said already."""


def room(path):
    """The room of the drive a folder is on."""
    return serverreadonly.usage(path)


def now():
    """The time, in seconds."""
    return time.time()


def ask(question):
    """Ask a question at the terminal; the answer, or nothing if there is none."""
    try:
        return input(question)
    except EOFError:
        return ""


def at_a_terminal():
    """Whether all that is typed and said goes through a terminal: else what is typed at cryptsetup's prompt could be seen."""
    return all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))


def size_words(size):
    """A size for people: 12 B, 64.4 MiB, 1.2 GiB."""
    for unit, words in ((1024 ** 3, "GiB"), (1024 ** 2, "MiB"), (1024, "KiB")):
        if size >= unit:
            return f"{size / unit:.1f} {words}"
    return f"{size} B"


def pieces(size):
    """The room that a file of this size takes on the drive."""
    return (size + PIECE - 1) // PIECE * PIECE


def files_words(number):
    return "1 file" if number == 1 else f"{number} files"


def many(entries):
    """How many files these are, and how big together."""
    return f"{files_words(len(entries))}, {size_words(sum(entry.size for entry in entries))}"


class Report:
    """What a run says, on the screen and for its record on the drive, and the checks among it."""

    def __init__(self):
        self.lines, self.checks = [], []

    def say(self, line):
        """Say a line, any odd name in it written out."""
        self.lines.append(shown(line))
        print(f"work-backup: {shown(line)}", flush=True)

    def check(self, looked, expected, found, well):
        """A check that can fail; whether it is well."""
        return self._add(Check(looked, expected, found, "ok" if well else "not ok"))

    def note(self, looked, found):
        self._add(Check(looked, "", found, "to note"))

    def _add(self, check):
        check = check._replace(looked=shown(check.looked), found=shown(check.found))         # here, as serverreport.line would make a newline a space
        self.checks.append(check)
        self.say(serverreport.line(check))
        return check.verdict == "ok"

    def names(self, kind, paths):
        """The names of one kind: the first of them on the screen, all of them in the record."""
        lines = [f"  {kind}: {shown(path)}" for path in paths]
        self.lines += lines
        more = [f"  {kind}: and {len(lines) - LISTED} more"] if len(lines) > LISTED else []
        for line in lines[:LISTED] + more:
            print(f"work-backup: {line}", flush=True)


# What must be so before anything is touched

def _no_private_drive(report, machine):
    looked, open_now, before = "private drives since the start", cleanroomchecks.open_now(machine), cleanroomchecks.opened_before()
    if open_now:
        return report.check(looked, "none", f"{open_now[0]} is open at {open_now[1]}: close it, and restart the machine", False)
    return report.check(looked, "none", f"{before} was open: restart the machine first" if before else "none", not before)


def _plain_device(device):
    """Whether this is a disk, or a part of one, that nothing lies over (a mapped one may be encrypted)."""
    return device.startswith("/dev/") and not device.startswith(("/dev/mapper/", "/dev/dm-"))


def _whole(device):
    """The disk that a part of a disk is on: /dev/nvme0n1 for /dev/nvme0n1p2, /dev/sda for /dev/sda1."""
    return re.sub(r"(?<=\d)p\d+$|(?<=[a-z])\d+$", "", device)


def _one_plain_work_disk(report, machine):
    there = [(device, kind) for device, place, kind, _ in machine.mounts if place == WORK]
    if len(there) == 1 and _plain_device(there[0][0]):
        return report.check(WORK, "one plain disk", f"one plain disk, {there[0][0]}", True)
    found = "a folder of the system disk" if not there else f"{there[0][0]} ({there[0][1]})" if len(there) == 1 else f"{len(there)} things are mounted there"
    return report.check(WORK, "one plain disk", found, False)


def _why_not_this_drive(machine, code, drives):
    """Why there is no backup drive that can be unlocked; None if there is one."""
    if cleanroomchecks.at(f"/dev/mapper/{code}").exists():
        return f"{code} is unlocked already, by a run that was cut off: restart the machine, then run this again"
    if len(drives) != 1:
        return f"{len(drives)} drives have the label {code}" if drives else f"no drive has the label {code}: is it plugged in?"
    if drives[0].kind != "crypto_LUKS":
        return f"{code} is NOT encrypted ({drives[0].kind or 'nothing on it'})"
    if _whole(drives[0].device) in {_whole(device) for device, _, _, _ in machine.mounts}:
        return f"{drives[0].device} is on one of the machine's own disks"
    return None


def _the_drive(report, machine, code):
    drives = cleanroomchecks.find_drives(code)
    why = _why_not_this_drive(machine, code, drives)
    return report.check("the backup drive", THE_DRIVE, why or ", ".join([code, "encrypted", *drives[0].words]), not why)


# The drive, unlocked and locked

class TheLock:
    """The backup drive's lock. `locked`: this run locked the drive, and nothing else makes it so. `left`: why it could not; None if it could, or if there was nothing to lock."""

    def __init__(self, report, code, dry_run):
        self.report, self.code, self.how = report, code, f"ro,{OPTIONS}" if dry_run else OPTIONS
        self.asked = self.unlocked = self.locked = False         # asked: cryptsetup was started, and how it ended is not known
        self.left = None

    def open(self):
        """Unlock and mount. Whoever calls this calls let_go, however it ends."""
        device = cleanroomchecks.find_drives(self.code)[0].device
        self.report.say(f"type the passphrase of {self.code}: nothing is shown as you type")
        self.asked = True
        try:
            self.unlocked = cleanroomsteps.unlock(device, self.code)
        except Failed:
            self.asked = False
            raise
        self.asked = False
        if not self.unlocked:
            raise Failed(f"{self.code} was not unlocked")
        with holding_stops():
            cleanroomsteps.mount(self.code, PLACE, self.how)
        self.report.say(f"{self.code} is unlocked")

    def let_go(self):
        """Unmount and lock, if there is anything to lock. From here on no signal stops the run."""
        ignore_stops()
        try:
            if self.unlocked or (self.asked and cleanroomsteps.is_unlocked(self.code)):
                if any((device, place) == (f"/dev/mapper/{self.code}", PLACE) for device, place, _, _ in Machine().mounts):
                    cleanroomsteps.umount(PLACE)
                cleanroomsteps.lock(self.code)
                self.locked, self.unlocked, self.asked = True, False, False
        except Failed as failed:
            self.left = str(failed)


STOPS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)


def ignore_stops():
    """No signal does anything from here on, not even to the programs that lock the drive."""
    for number in STOPS:
        signal.signal(number, signal.SIG_IGN)


def _pass_over(_number, _frame):
    """A signal after the first one."""


def _stop(_number, _frame):
    """The first signal ends the run, and is the last one heard: so the locking that follows it is never cut off."""
    for number in STOPS:
        signal.signal(number, _pass_over)            # not SIG_IGN: of one that came at the same instant Python would show a traceback
    raise KeyboardInterrupt


@contextlib.contextmanager
def holding_stops():
    """A signal that comes while the block runs is heard after it, and not at all by the programs that it starts: a mount cut off half way could still be made after we looked for it."""
    before = signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, before)


@contextlib.contextmanager
def stopping_once():
    """Ctrl-C, Ctrl-\\, a closed window or a kill ends the run, once, so that the drive is locked. Ctrl-Z does nothing: a paused run would leave the drive open."""
    before = {signal.SIGTSTP: signal.signal(signal.SIGTSTP, signal.SIG_IGN)}
    before.update((number, signal.signal(number, _stop)) for number in STOPS)
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)


def _what_is_on_it(report, code, new, drive):
    """Whether what is on the unlocked drive is what was said: a backup of ours, or none for a new drive."""
    kind = next((kind for _, place, kind, _ in Machine().mounts if place == PLACE), "nothing mounted")
    looked = f"what is on {code}"
    if kind != "ext4":
        return report.check(looked, "ext4", kind, False)
    if drive.is_ours() and new:
        return report.check(looked, "none, for a new drive", "a backup of ours already: leave --new-drive out", False)
    if not drive.is_ours() and not new:
        return report.check(looked, "a backup of ours", "no backup of ours: is it the right drive? For a new one, give --new-drive", False)
    return True


# What is to be copied

Wanted = namedtuple("Wanted", "paths looked")        # the paths named, and the projects whose lists could be used


def _read_lists(report, work, settings):
    """Every project's list; the Wanted."""
    paths, looked, without = [], set(), []
    for project in work.projects():
        try:
            text = work.list_of(project)
            if text is None:
                without.append(project)
                continue
            named = workbackuplists.read_list(text, project, settings.never)
        except Failed as failed:
            report.check(f"the list of {project}", A_LIST, str(failed), False)
            continue
        report.check(f"the list of {project}", A_LIST, "1 path" if len(named) == 1 else f"{len(named)} paths", True)
        paths += named
        looked.add(project)
    if without:
        report.note("projects with no backup.list, so not copied", ", ".join(without))
    tops = {path.split("/")[0] for path in settings.also}
    looked |= tops - set(work.projects())
    report.note(f"never copied, by {SETTINGS}", ", ".join(sorted(settings.never)))
    absent = work.absent(settings.never)
    if absent:
        report.note("NEVER names what is not there (mistyped?)", ", ".join(absent))
    others = [name for name in work.others() if name not in tops and name != "lost+found"]
    if others:
        report.note("not copied, as nothing names them", ", ".join(others))
    return Wanted([*paths, *settings.also], looked)


def _say_left_out(report, found):
    """Say what the look found and did not take."""
    for words, paths in (("named but not there", found.missing), ("links, not followed and not copied", found.links), ("neither files nor folders, not copied", found.special),
                         (f"in a listed folder, and left out by {SETTINGS}", found.barred)):
        if paths:
            more = f", and {len(paths) - LISTED} more" if len(paths) > LISTED else ""
            report.note(words, ", ".join(paths[:LISTED]) + more)
    for path in found.elsewhere:
        report.check(f"{path}: not copied", "copied", "it is on another disk", False)
    for path, why in found.unread:
        report.check(f"{path}: not copied", "copied", why, False)


class Run:
    """One run: the work disk, the drive, and what is to be done."""

    def __init__(self, report, work, drive, settings):
        self.report, self.work, self.drive, self.settings = report, work, drive, settings
        self.found, self.looked, self.plan, self.bad = None, None, None, []
        self.to_take_off = []                    # the files on the drive that yes was typed for

    def look(self):
        """Look at all that is to be copied, and at what the drive has."""
        wanted = _read_lists(self.report, self.work, self.settings)
        self.looked = wanted.looked
        self.found = self.work.look(wanted.paths, self.settings.never)
        _say_left_out(self.report, self.found)
        self.drive.read_contents()
        self.replan()

    def replan(self):
        """What would change, from the drive as it is now."""
        paths = [item.path for item in self.found.items]
        there = self.drive.entries
        bad = dict(workbackupdrive.in_the_way(paths, there))
        self.bad = [(path, bad[path]) for path in paths if path in bad]
        plan = workbackupdrive.compare([item for item in self.found.items if item.path not in bad], there, self.looked)
        # Not gone, for all we know: what is in a folder that could not be read this time.
        shut = [*self.found.elsewhere, *(path for path, _ in self.found.unread)]
        gone = [entry for entry in plan.gone if not under(entry.path, shut)]
        kept = [*plan.kept, *(entry for entry in plan.gone if entry not in gone)]
        self.plan = plan._replace(gone=gone, kept=kept)

    def barred(self):
        """What is on the drive though the settings say never."""
        return [entry for path, entry in sorted(self.drive.entries.items()) if under(path, self.settings.never)]

    def say_plan(self):
        plan, free = self.plan, room(self.drive.top).free
        size = size_words(sum(item.size for item in [*plan.new, *plan.changed]))
        self.report.say(f"to copy: {len(plan.new)} new, {len(plan.changed)} changed, {size}; {len(plan.same)} as they were; the drive has {size_words(free)} free")
        for kind in ("new", "changed"):
            self.report.names(kind, [item.path for item in getattr(plan, kind)])
        kept = [entry for entry in plan.kept if entry not in self.barred()]
        if kept:
            self.report.note("on the drive from before, of projects not looked at now, and kept", many(kept))

    def not_copied_now(self):
        """What is on the drive and would be taken off with the flag: gone from the machine, or no more in a list, or never to be there."""
        return sorted({*self.plan.gone, *self.barred()})

    def has_room(self, made=0):
        """Whether the drive has room for this run, with `made` more than it has now; said if not."""
        plan, free = self.plan, room(self.drive.top).free
        old = {item.path: pieces(self.drive.entries[item.path].size) for item in plan.changed}
        need = sum(pieces(item.size) for item in plan.new) + sum(max(0, pieces(item.size) - old[item.path]) for item in plan.changed) + max(old.values(), default=0)
        if not need or need + SPARE <= free + made:
            return True
        return self.report.check("room on the drive", f"{size_words(need + SPARE)} for this run", f"{size_words(free)} free", False)

    def say_bad(self):
        for path, why in self.bad:
            self.report.check(f"{path}: not copied", "copied", why, False)

    def _apart(self, entries):
        """Those that are gone from the machine, by a look there, and the others."""
        gone = {entry.path for entry in entries if self.work.is_gone(entry.path)}
        return [entry for entry in entries if entry.path in gone], [entry for entry in entries if entry.path not in gone]

    def _names_apart(self, entries):
        """Name them by kind; those that are gone from the machine."""
        gone, others = self._apart(entries)
        self.report.names("gone", [entry.path for entry in gone])
        self.report.names("not copied now", [entry.path for entry in others])
        return gone

    def ask_deletions(self):
        """List what is on the drive and not copied now, and ask whether to take it off. Nothing is changed yet."""
        entries = self.not_copied_now()
        if not entries:
            return
        gone = self._names_apart(entries)
        last = f"{files_words(len(gone))} of them {'is' if len(gone) == 1 else 'are'} gone from the machine, so this may be the last copy. " if gone else ""
        if ask(f"work-backup: take these {many(entries)} off the drive? {last}Type yes: ").strip() == "yes":
            self.to_take_off = entries
        else:
            self.say_kept(asked=True)

    def take_off(self):
        """Take off what yes was typed for."""
        for entry in self.to_take_off:
            self.drive.remove(entry.path)
        number = files_words(len(self.to_take_off))
        self.report.check("taken off the drive", number, number, True)
        self.replan()

    def say_kept(self, asked=False):
        """Say what is on the drive, not copied now, and kept."""
        barred = self.barred()
        if barred:
            names = ", ".join(entry.path for entry in barred[:LISTED])
            self.report.check(f"on the drive, though {SETTINGS} says never", "none", f"{many(barred)}: {names}: --allow-deletions takes {'it' if len(barred) == 1 else 'them'} off", False)
        never = set(barred)
        gone, others = self._apart([entry for entry in self.plan.gone if entry not in never])
        for looked, kind, entries in (("gone from the machine", "gone", gone), ("not among what is copied now", "not copied now", others)):
            if entries and asked:
                self.report.note(f"{looked}, and kept on the drive, as yes was not typed", many(entries))
            elif entries:
                self.report.note(f"{looked}, and kept on the drive", f"{many(entries)} (--allow-deletions takes them off)")
                self.report.names(kind, [entry.path for entry in entries])

    def copy(self):
        """Copy what is new or changed."""
        todo, done = [*self.plan.new, *self.plan.changed], []
        self.progress("copied", todo)
        for item in todo:
            why = self.drive.copy(self.work, item)
            if why:
                self.report.check(f"{item.path}: not copied", "copied", why, False)
            else:
                done.append(item)
        self.report.check("copied and read back", files_words(len(todo)), many(done), len(done) == len(todo))

    def compare(self):
        """Read all else that is on the drive."""
        others = [entry for path, entry in self.drive.entries.items() if path not in self.drive.fresh]
        self.progress("read and compared", others)
        wrong = self.drive.check()
        here = {item.path for item in self.found.items}
        for path, why in wrong:
            if path in here:
                self.drive.forget(path)
                why = f"{why}: run this again, and it is copied afresh"
            elif self.work.is_gone(path):
                why = f"{why}, and the machine has it no more: this file is lost"
            else:
                why = f"{why}, and it is not among what is copied now: the machine may still have it"
            self.report.check(f"{path}: on the drive", "as it was written", why, False)
        words = f"{len(others)} read and compared" + (f", {len(wrong)} not as written" if wrong else "")
        self.report.check("the files that were on the drive already", "as they were written", words, not wrong)

    def progress(self, words, entries):
        """Say how far it is, every half a minute."""
        state = {"files": 0, "size": 0, "said": time.monotonic()}
        whole = many(entries)

        def tick(size):
            state["files"] += 1
            state["size"] += size
            if time.monotonic() - state["said"] >= EACH:
                state["said"] = time.monotonic()
                self.report.say(f"so far {words}: {state['files']} files, {size_words(state['size'])}, of {whole}")
        self.drive.tick = tick

    def finish(self):
        """The last lines, and the record on the drive; whether all is well."""
        self.drive.finish()
        self.report.say(f"on the drive now: {many(list(self.drive.entries.values()))}; {size_words(room(self.drive.top).free)} free")
        words, well = serverreport.total("work-backup", self.report.checks)
        self.report.say(words)
        name = self.drive.record(time.strftime("%Y-%m-%dT%H%M%SZ", time.gmtime(now())), self.report.lines)
        self.report.say(f"the record of this run is on the drive, in {name}")
        return well


def fail(words, code):
    """Say a failure; gives its exit code back."""
    print(f"work-backup: {shown(words)}", file=sys.stderr, flush=True)
    return code


def _look_first(args, report):
    """All that is looked at before the drive is unlocked; the settings. A Refused if it is not well."""
    settings, machine = workbackuplists.read_settings(), Machine()
    if not all([_no_private_drive(report, machine), _one_plain_work_disk(report, machine), _the_drive(report, machine, args.drive)]):
        raise Refused
    return settings


def _prepare(args, report, settings):
    """With the drive unlocked, all that is looked at before anything is written; the Run. A Refused if it is not well."""
    drive = Drive(cleanroomchecks.at(PLACE))
    if not _what_is_on_it(report, args.drive, args.new_drive, drive):
        raise Refused
    run = Run(report, workbackuplists.Work(), drive, settings)
    run.look()
    run.say_plan()
    asking = args.allow_deletions and not args.dry_run
    if asking:
        run.ask_deletions()
    made = sum(pieces(entry.size) for entry in run.not_copied_now()) if args.allow_deletions and args.dry_run else 0
    if not run.to_take_off and not run.has_room(made):
        raise Refused
    if not asking:
        run.say_kept()
    return run


def _do(run):
    """The run itself; the exit code."""
    try:
        run.drive.begin()
        if run.to_take_off:
            run.take_off()
            if not run.has_room():
                raise DriveFailed("there is too little room on the drive")
        run.say_bad()
        run.copy()
        run.compare()
        return 0 if run.finish() else 1
    except (DriveFailed, KeyboardInterrupt) as error:
        why = "stopped by hand" if isinstance(error, KeyboardInterrupt) else str(error)
        return fail(f"stopped half way: {why}; what is on the drive is whole: put it right, and run this again: it goes on from here", 4)


def _dry_run(run, report):
    """The rest of a look; the exit code."""
    run.say_bad()
    words, well = serverreport.total("what was looked at", report.checks)
    report.say(words)
    report.say("--dry-run: nothing was copied")
    return 0 if well else 1


def _refused_or_done(args, report, lock):
    """The whole run, but for the last word on the drive's lock; the exit code."""
    try:
        settings = _look_first(args, report)
        lock.open()
        run = _prepare(args, report, settings)
        return _dry_run(run, report) if args.dry_run else _do(run)
    except Refused:
        return fail("refused: nothing was changed", 3)
    except (Failed, DriveFailed) as failed:
        return fail(f"{str(failed).partition('; nothing was changed')[0]}; nothing was changed", 3)
    except KeyboardInterrupt:
        return fail("stopped by hand; nothing was changed", 3)


def _run_and_lock(args, report, lock):
    """The whole run, and the drive locked after it; the exit code."""
    try:
        return _refused_or_done(args, report, lock)
    finally:
        lock.let_go()


def work_backup(args):
    """Look, unlock, and copy, or with --dry-run only look; the exit code."""
    report = Report()
    lock = TheLock(report, args.drive, args.dry_run)
    try:
        code = _run_and_lock(args, report, lock)
    except KeyboardInterrupt:            # it came as the locking began; no second one is heard
        lock.let_go()
        code = fail("stopped by hand at the end; what is on the drive is whole: run this again", 4)
    if lock.left:
        return fail(f"{args.drive} is NOT locked ({lock.left}): restart the machine before anything else, and before you unplug it", 4)
    if lock.locked:
        report.say(f"{args.drive} is locked: you can unplug it")
    return code


def _code(text):
    if not CODE.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r}: a backup drive's label is b and two or three digits, such as b01: a private drive is never the target")
    return text


def build_parser():
    parser = argparse.ArgumentParser(prog="work-backup", description=DESCRIPTION, epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--drive", metavar="CODE", required=True, type=_code, help="the backup drive's label: b and two or three digits, such as b01")
    parser.add_argument("--new-drive", action="store_true", help="the drive has no backup on it yet: begin one")
    parser.add_argument("--allow-deletions", action="store_true", help="show what is on the drive and gone from the machine, and take it off once yes is typed")
    parser.add_argument("--dry-run", action="store_true", help="look at everything and say what would be done; write nothing")
    return parser


def main(argv):
    """Run work-backup with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    if os.geteuid() != 0:
        return fail("it needs root: run it with sudo in front; nothing was changed", 3)
    if not at_a_terminal():
        return fail("the passphrase must be typed at a terminal, with nothing piped into work-backup or out of it, or it could be seen; nothing was changed", 3)
    with stopping_once():
        return work_backup(args)
