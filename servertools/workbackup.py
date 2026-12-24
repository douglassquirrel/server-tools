"""work-backup: copies a machine's ordinary work onto a plain drive, once a month, and never anything private. PLAN.md, "work-backup"; Settled 240."""
import argparse
import os
import posixpath
import re
import sys
import time
from collections import namedtuple

from servertools import (
    cleanroomchecks,
    serverreadonly,
    serverreport,
    workbackupdrive,
    workbackuplists,
)
from servertools.serverreadonly import Failed, Machine
from servertools.serverreport import Check
from servertools.workbackupdrive import Drive, DriveFailed
from servertools.workbackuplists import SETTINGS, WORK, under

LISTED = 20                      # names of each kind that are said; the record on the drive has all of them
CLUSTER = 128 * 1024             # a file takes whole pieces of this size on an exFAT drive
SPARE = 64 * 1024 * 1024
EACH = 30                        # seconds between two lines of how far it is
PLAIN = "a plain drive of its own, that can be written"
A_LIST = "a list that can be used"
DESCRIPTION = f"""\
work-backup --to FOLDER [--new-drive] [--allow-deletions] [--dry-run]

Copies the machine's ordinary work, from {WORK}, onto the plain drive mounted at FOLDER: what is new or changed since the last run. Each file is read back from the drive
before it takes its place, and at the end all the others on the drive are read and compared too. The machine's own files are only read.

What is copied: the paths that each project names in backup.list, at the top of its current release (a path a line, inside the project's own folder), and the ALSO= paths of
{SETTINGS}. What NEVER= names there is never copied, whatever a list says. Links are not followed, and nothing on another disk is read.

It refuses while a private drive is open, or when one has been opened since the machine was started: restart first. At the machine itself, as root."""
EXIT_CODES = """\
exit codes:
  0  all is well (or --dry-run: nothing stands in the way)
  1  finished, but something is NOT OK: read its line
  2  bad arguments
  3  refused: nothing was changed
  4  stopped half way: the drive is full or gone, or it was stopped by hand; what is on the drive is whole: run it again"""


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


def size_words(size):
    """A size for people: 12 B, 64.4 MiB, 1.2 GiB."""
    for unit, words in ((1024 ** 3, "GiB"), (1024 ** 2, "MiB"), (1024, "KiB")):
        if size >= unit:
            return f"{size / unit:.1f} {words}"
    return f"{size} B"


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
        self.lines.append(line)
        print(f"work-backup: {line}", flush=True)

    def check(self, looked, expected, found, well):
        """A check that can fail; whether it is well."""
        return self._add(Check(looked, expected, found, "ok" if well else "not ok"))

    def note(self, looked, found):
        self._add(Check(looked, "", found, "to note"))

    def _add(self, check):
        self.checks.append(check)
        self.say(serverreport.line(check))
        return check.verdict == "ok"

    def names(self, kind, paths):
        """The names of one kind: the first of them on the screen, all of them in the record."""
        lines = [f"  {kind}: {path}" for path in paths]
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


def _why_no_drive(machine, folder, new, has_ours):
    """Why what is at this folder cannot be the backup drive; None if it can."""
    there = [(device, options) for device, place, _, options in machine.mounts if place == folder]
    if not there:
        return f"nothing is mounted at {folder}"
    if len(there) > 1:
        return f"{len(there)} things are mounted there"
    device, options = there[0]
    if not _plain_device(device):
        return f"{device} is no plain drive"
    if _whole(device) in {_whole(other) for other, place, _, _ in machine.mounts if place != folder}:
        return f"{device} is one of the machine's own disks"
    if "rw" not in options:
        return f"{device} can only be read: mount it so that it can be written"
    if has_ours and new:
        return f"{device} has a backup on it already: leave --new-drive out"
    if not has_ours and not new:
        return f"{device} has no backup of ours on it: is it the right drive? For a new one, give --new-drive"
    return None


def _the_drive(report, machine, folder, new, drive):
    why = _why_no_drive(machine, folder, new, drive.is_ours())
    if why:
        return report.check("the backup drive", PLAIN, why, False)
    device, kind = next((device, kind) for device, place, kind, _ in machine.mounts if place == folder)
    return report.check("the backup drive", PLAIN, f"{device}, {kind}", True)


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
    others = [name for name in work.others() if name not in tops]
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

    def __init__(self, report, work, drive, settings, folder):
        self.report, self.work, self.drive, self.settings, self.folder = report, work, drive, settings, folder
        self.found, self.looked, self.plan, self.bad = None, None, None, []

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
        bad = dict(workbackupdrive.bad_names(sorted({*paths, *there})))
        bad.update(workbackupdrive.in_the_way(paths, there))
        self.bad = [(path, bad[path]) for path in paths if path in bad]
        plan = workbackupdrive.compare([item for item in self.found.items if item.path not in bad], there, self.looked)
        # Not gone: what the machine still has under a name that is no good now, or in a folder that could not be read this time.
        unsure = {path for path, _ in self.bad}
        shut = [*self.found.elsewhere, *(path for path, _ in self.found.unread)]
        gone = [entry for entry in plan.gone if entry.path not in unsure and not under(entry.path, shut)]
        kept = [*plan.kept, *(entry for entry in plan.gone if entry not in gone and entry.path not in unsure)]
        self.plan = plan._replace(gone=gone, kept=kept)

    def barred(self):
        """What is on the drive though the settings say never."""
        return [entry for path, entry in sorted(self.drive.entries.items()) if under(path, self.settings.never)]

    def say_plan(self):
        plan, free = self.plan, room(cleanroomchecks.at(self.folder)).free
        size = size_words(sum(item.size for item in [*plan.new, *plan.changed]))
        self.report.say(f"to copy: {len(plan.new)} new, {len(plan.changed)} changed, {size}; {len(plan.same)} as they were; the drive has {size_words(free)} free")
        for kind in ("new", "changed"):
            self.report.names(kind, [item.path for item in getattr(plan, kind)])
        kept = [entry for entry in plan.kept if entry not in self.barred()]
        if kept:
            self.report.note("on the drive from before, of projects not looked at now, and kept", many(kept))
        need = sum((item.size + CLUSTER - 1) // CLUSTER * CLUSTER for item in [*plan.new, *plan.changed])
        if need and need + SPARE > free:
            self.report.check("room on the drive", f"{size_words(need + SPARE)} for this run", f"{size_words(free)} free", False)
            raise Refused

    def say_bad(self):
        for path, why in self.bad:
            self.report.check(f"{path}: not copied", "a name the drive can hold", why, False)

    def deletions(self, allow, dry_run):
        """What is gone from the machine, or never to be on the drive: listed, and with the flag and a yes taken off."""
        gone = sorted({*self.plan.gone, *self.barred()})
        if not gone:
            return
        if allow and not dry_run:
            self.report.names("gone", [entry.path for entry in gone])
            if ask(f"work-backup: take these {many(gone)} off the drive? They are nowhere else. Type yes: ").strip() == "yes":
                for entry in gone:
                    self.drive.remove(entry.path)
                self.report.check("taken off the drive", files_words(len(gone)), files_words(len(gone)), True)
                self.replan()
                return
        self._say_kept(allow and not dry_run)

    def _say_kept(self, asked):
        barred = self.barred()
        gone = [entry for entry in self.plan.gone if entry not in barred]
        if barred:
            names = ", ".join(entry.path for entry in barred[:LISTED])
            self.report.check(f"on the drive, though {SETTINGS} says never", "none", f"{many(barred)}: {names}: --allow-deletions takes {'it' if len(barred) == 1 else 'them'} off", False)
        if gone and asked:
            self.report.note("gone from the machine, and kept on the drive, as yes was not typed", many(gone))
        elif gone:
            self.report.note("gone from the machine, and kept on the drive", f"{many(gone)} (--allow-deletions takes them off)")
            self.report.names("gone", [entry.path for entry in gone])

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
            else:
                why = f"{why}, and the machine has it no more: this file is lost"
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
        self.report.say(f"on the drive now: {many(list(self.drive.entries.values()))}; {size_words(room(cleanroomchecks.at(self.folder)).free)} free")
        words, well = serverreport.total("work-backup", self.report.checks)
        self.report.say(words)
        name = self.drive.record(time.strftime("%Y-%m-%dT%H%M%SZ", time.gmtime(now())), self.report.lines)
        self.report.say(f"the record of this run is on the drive, in {name}: you can unmount the drive now")
        return well


def fail(words, code):
    """Say a failure; gives its exit code back."""
    print(f"work-backup: {words}", file=sys.stderr, flush=True)
    return code


def _prepare(args, report):
    """All that is looked at before anything is touched; the Run. A Refused if it is not well."""
    settings = workbackuplists.read_settings()
    machine, drive = Machine(), Drive(cleanroomchecks.at(args.to))
    if not all([_no_private_drive(report, machine), _one_plain_work_disk(report, machine), _the_drive(report, machine, args.to, args.new_drive, drive)]):
        raise Refused
    run = Run(report, workbackuplists.Work(), drive, settings, args.to)
    run.look()
    run.say_plan()
    return run


def _do(run, args):
    """The run itself; the exit code."""
    try:
        run.drive.begin()
        run.deletions(args.allow_deletions, dry_run=False)
        run.say_bad()
        run.copy()
        run.compare()
        return 0 if run.finish() else 1
    except (DriveFailed, KeyboardInterrupt) as error:
        why = "stopped by hand" if isinstance(error, KeyboardInterrupt) else str(error)
        return fail(f"stopped half way: {why}; what is on the drive is whole: put it right, and run this again: it goes on from here", 4)


def work_backup(args):
    """Look, and then copy, or with --dry-run only look; the exit code."""
    report = Report()
    try:
        run = _prepare(args, report)
    except Refused:
        return fail("refused: nothing was changed", 3)
    except (Failed, DriveFailed) as failed:
        return fail(f"{str(failed).partition('; nothing was changed')[0]}; nothing was changed", 3)
    except KeyboardInterrupt:
        return fail("stopped by hand; nothing was changed", 3)
    if not args.dry_run:
        return _do(run, args)
    run.deletions(args.allow_deletions, dry_run=True)
    run.say_bad()
    words, well = serverreport.total("what was looked at", report.checks)
    report.say(words)
    report.say("--dry-run: nothing was copied")
    return 0 if well else 1


def _folder(text):
    """A whole path of a folder outside the work disk."""
    if not text.startswith("/") or posixpath.normpath(text) != text or text == "/":
        raise argparse.ArgumentTypeError(f"{text!r}: give the whole path of the folder the drive is mounted on, such as /mnt/backup")
    if f"{text}/".startswith(f"{WORK}/"):
        raise argparse.ArgumentTypeError(f"{text!r} is in {WORK}, which is what is copied")
    return text


def build_parser():
    parser = argparse.ArgumentParser(prog="work-backup", description=DESCRIPTION, epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--to", metavar="FOLDER", required=True, type=_folder, help="the folder the backup drive is mounted on, such as /mnt/backup")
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
    return work_backup(args)
