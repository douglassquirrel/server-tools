"""server-setup accept --burn-in: the long part of a new machine's acceptance, at the machine itself: its memory, disks and graphics card
under load, judged by what was really held, written and drawn. Nothing is installed; what it starts is stopped and its scratch files are
removed, also when it is stopped by hand. PLAN.md, "server-setup accept --burn-in"."""
import contextlib
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

from servertools import (
    leakcheck,
    rootsown,
    serverburncard,
    serverburnload,
    serverreport,
    serversensors,
    stops,
)
from servertools.cardbase import Clock, format_duration
from servertools.serverplace import Place, last_line
from servertools.serverprograms import Missing, Programs
from servertools.serverreport import Check
from servertools.whoseplace import on_the_way

ROOT = Path("/")
CLOCK = Clock()
TIMES = {"memory": 4 * 3600, "disks": 3600, "card": 3600, "all": 3600}
MEMORY_SHARE = 0.9       # of the memory available, for the memory test
HELD_SHARE = 0.8         # of what it was given, that it must really hold
POWER_SHARE = 0.8        # of the card's power limit, that its load must reach
SECOND_MIB = 4096
POLL = 1                 # seconds between two looks at the programs
SAMPLE = 5               # seconds between two looks at the sensors
HEAT_MARGIN = 5          # degrees below the card's own limit at which its load is stopped; it slows itself 2 above, and goes off 5 above
HOT = 80                 # the same, in degrees, for a card that does not say its limit
SENSORS_WITHIN = 1       # seconds that anybody waits for the sensors at one look
SILENT = 3               # looks in a row without an answer from the card after which its load is stopped
CARD_ANSWERS_WITHIN = 10          # seconds that nvidia-smi has: one that hangs must not keep the load going
LOG_WITHIN = 60          # seconds that journalctl has
HEALTH_WITHIN = 60       # seconds that smartctl has for each disk
LOOK_WITHIN = 60         # seconds that lsblk and wipefs have: the second look at a blank disk comes with nobody sitting there
WENT = "it went away, if only for a moment: taken out, or lost by the machine"
HARDWARE = re.compile(r"\[Hardware Error\]|NVRM: Xid|EDAC MC\d+: \d+ [CU]E|I/O error, dev|critical medium error|Memory failure")
NOT_STARTED = "; nothing was started"


class Refused(Exception):
    """Why the burn-in does not start, in words."""


def ask(words):
    """What is typed at the keyboard; an EOFError where there is none."""
    if not sys.stdin.isatty():
        raise EOFError
    return input(words)


def _most(one, other):
    """The greater of two values, either of which may be None."""
    return max((value for value in (one, other) if value is not None), default=None)


def read_card(programs):
    """What the card says of itself now; None if it does not answer."""
    done = programs.read("nvidia-smi", *serversensors.CARD, within=CARD_ANSWERS_WITHIN)
    return serversensors.read_card(done.stdout) if done and done.returncode == 0 else None


def on_card(programs):
    """The programs that are on the card now, by their numbers; None if the card does not say."""
    done = programs.read("nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader", within=CARD_ANSWERS_WITHIN)
    if done is None or done.returncode != 0:
        return None
    rows = [line.partition(",") for line in done.stdout.splitlines() if line.strip()]
    if not all(number.strip().isdigit() for number, _, _ in rows):          # an error in words, say, though its exit is 0
        return None
    return {int(number): name.strip() for number, _, name in rows}


def not_the_cards(load):
    """For a sorting that puts the card's load first."""
    return not isinstance(load, serverburnload.Card)


def stop_all(loads):
    """Stop each of these loads, whatever stopping another brings: what went wrong is raised after the last. The card's first, as it must not wait for a disk that hangs."""
    if not loads:
        return
    first, *others = sorted(loads, key=not_the_cards)
    try:
        first.stop()
    except KeyboardInterrupt:          # it comes once (stops.stopping_once): what it broke off is done anew
        first.stop()
        raise
    finally:
        stop_all(others)


class _Seen:
    """What the sensors said while the loads ran: the least memory available, the hottest sensors, the card's peaks."""

    def __init__(self, programs, card):
        self.programs, self.card = programs, card
        self.least, self.hottest = None, {}
        self.power = self.temperature = self.limit = self.heat_limit = None
        self.now, self.silent = None, 0
        self.sensors = None          # the thread that reads them

    def look(self):
        """The card first; and nobody waits for a sensor for long, as a disk's own asks the disk, which may hang."""
        if self.card:
            self.look_at_card()
        available = serversensors.available(ROOT)
        if available is not None:
            self.least = available if self.least is None else min(self.least, available)
        if self.sensors is None or not self.sensors.is_alive():
            self.sensors = threading.Thread(target=self.look_at_sensors, daemon=True)
            self.sensors.start()
            self.sensors.join(SENSORS_WITHIN)

    def look_at_sensors(self):
        for name, value in serversensors.temperatures(ROOT).items():
            self.hottest[name] = max(value, self.hottest.get(name, value))

    def look_at_card(self):
        found = self.now = read_card(self.programs)
        says_heat = found and (found["temperature"] is not None or self.temperature is None)          # one that never said it is judged by the rest
        self.silent = 0 if says_heat else self.silent + 1
        if found:
            self.power = _most(self.power, found["power"])
            self.temperature = _most(self.temperature, found["temperature"])
            self.limit = found["limit"] or self.limit
            if None not in (found["temperature"], found["left"]):
                self.heat_limit = found["temperature"] + found["left"]

    def danger(self):
        """Why the card's load must stop now, in words; None if it may go on."""
        if self.silent >= SILENT:
            return "the card no longer says its temperature" if self.now else "the card no longer answers nvidia-smi"
        if not self.now or self.now["temperature"] is None:
            return None
        hot, left = self.now["temperature"], self.now["left"]
        if left is None:
            return f"the card reached {hot} C, and does not say its limit" if hot >= HOT else None
        if left > HEAT_MARGIN:
            return None
        return f"the card reached {hot} C, {abs(left)} C {'below' if left >= 0 else 'above'} its limit of {hot + left} C"


# Before the start

def disk_names(programs):
    """The machine's whole disks, by name; None if lsblk does not say."""
    done = programs.read("lsblk", "-dn", "-o", "NAME,TYPE", within=LOOK_WITHIN)
    if done is None or done.returncode != 0:
        return None
    rows = [row.split() for row in done.stdout.splitlines()]
    return [row[0] for row in rows if len(row) == 2 and row[1] == "disk"]


def disk_numbers(names):
    """The number that the kernel gave each of these disks when it came, None where it gave none."""
    return {name: serverburnload.disk_number(ROOT, name) for name in names or []}


def mount_of(path):
    """What is mounted where a folder lies, None if that cannot be told: from the kernel's own list, as the disk itself may hang. path: resolved, as links are read from the disk."""
    try:
        mounts = leakcheck.read_mounts()
    except leakcheck.Refused:
        return None
    return max((mount for mount in mounts.values() if leakcheck.is_in(path, [mount.place])), key=lambda mount: len(mount.place), default=None)


def why_moved(folder, path, mount):
    """Why a folder is not on the disk any more that it was on, in words; None if it is."""
    return None if mount_of(path) == mount else f"{folder} is not on the disk that it was on ({mount.device}) any more"


def healths(programs, names):
    """Each disk's health, None where it is not said."""
    found = {}
    for name in names or []:
        done = programs.read("smartctl", "-j", "-H", "-A", f"/dev/{name}", within=HEALTH_WITHIN)
        found[name] = serversensors.read_smart(done.stdout) if done else None
    return found


def why_not_blank(programs, device):
    """Why a disk is not to be written over; None if nothing is found on it."""
    done = programs.read("lsblk", "-nr", "-o", "NAME,TYPE,MOUNTPOINT,FSTYPE,PTTYPE", device, within=LOOK_WITHIN)
    rows = [row.split(" ") for row in done.stdout.splitlines()] if done and done.returncode == 0 else []
    if not rows or len(rows[0]) != 5:
        return "it is not a disk lsblk knows"
    _, kind, mounted, *held = rows[0]
    if kind != "disk":
        return "it is not a whole disk"
    if mounted:
        return f"it is mounted at {mounted}"
    if any(held):
        return f"it holds {next(filter(None, held))}"
    if len(rows) > 1:
        return "it has partitions or is in use"
    return _why_marked(programs, device)


def _why_marked(programs, device):
    """What wipefs, which only looks here, finds on a disk; None if nothing."""
    done = programs.read("wipefs", "--no-act", device, within=LOOK_WITHIN)
    if done is None:
        return "wipefs is not on this machine, or gave no answer, so it cannot be told"
    if done.returncode != 0:
        return f"wipefs cannot read it: {last_line(done.stderr)}"
    marks = done.stdout.splitlines()[1:]
    return f"wipefs finds something on it: {' '.join(marks[0].split())}" if marks else None


def still_blank(programs, device, number):
    """For a disk that was looked at when it had this number: what says, before each pass, why it must not be written now."""
    def why_not(passes):
        why = None if passes else why_not_blank(programs, device)          # after a pass it holds what we wrote
        if serverburnload.disk_number(ROOT, device) != number:          # after the look: what was looked at is then what is written
            return WENT
        return f"it is not blank any more: {why}" if why else None
    return why_not


def scratch_load(fio, folder, seconds):
    """The load on the disk a folder is on."""
    folder = Path(folder)
    if not folder.is_dir():
        raise Refused(f"--scratch {folder} is not a folder")
    found = rootsown.first_of_these_not_ours(on_the_way(os.path.abspath(folder))) if os.geteuid() == 0 else None
    if found:          # fio opens the file anew for each pass
        whose, says = rootsown.shown(found)
        raise Refused(f"--scratch {folder}: {whose} can be changed by another account than root ({says}), who could put a link in the place of the scratch file, and root would write over what it leads to: "
                      "name a folder that is root's alone on that disk")
    path = os.path.realpath(folder)
    mount = mount_of(path)
    if mount is None:
        raise Refused(f"--scratch {folder}: which disk it is on cannot be told")
    file = folder / serverburnload.SCRATCH
    if os.path.lexists(file):
        raise Refused(f"{file} is there already: move it away first")
    size = serverburnload.scratch_size(folder, shutil.disk_usage(folder).free)
    if not size:
        raise Refused(f"the disk of --scratch {folder} is full")
    return serverburnload.Disk(fio, str(file), seconds, size, scratch=file, why_not=lambda _passes: why_moved(folder, path, mount))          # unmounted by then, the folder is the system disk's


def device_load(fio, device, seconds, why_not=None):
    """The load on a whole disk: written over where why_not says before each pass that it may be, and otherwise only read."""
    whole = serverburnload.device_size(ROOT, device)
    size = min(serverburnload.PASS_BYTES, whole or serverburnload.PASS_BYTES) // serverburnload.BLOCK * serverburnload.BLOCK
    if not size:
        raise Refused(f"{device} has no room on it")
    return serverburnload.Disk(fio, device, seconds, size, whole=whole, only_read=why_not is None, why_not=why_not)


def ready_folder(folder):
    """Make the report's folder before the hours of work, not after them; what says, when they are over, why it is not there any more."""
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Refused(f"--out {folder} cannot be made: {error.strerror}") from None
    if not os.access(folder, os.W_OK):
        raise Refused(f"--out {folder} cannot be written")
    path = os.path.realpath(folder)
    mount = mount_of(path)

    def why_gone():
        return why_moved(folder, path, mount) if mount else None
    return why_gone


# Afterwards

WELL = "passed, no new media errors"


def went_checks(before, after):
    """The disks that were not there throughout: each has another number then, or none, though it may bear its old name again and answer that it is well."""
    return [Check(f"{name} during it", "there throughout", WENT, "not ok") for name in before if after.get(name) != before[name]]


def health_checks(before, after, must_read=False, answered=True):
    """Each disk's health after the loads, beside its health before them. With must_read (the disks are the test) a health that cannot be read is
    not ok; otherwise it is a note. answered: whether lsblk said which disks there are."""
    if not before:
        words = f"not looked at: lsblk {'names no disk' if answered else 'does not answer'}"
        return [Check("the health of the disks afterwards", *((WELL, words, "not ok") if must_read else ("", words, "to note")))]
    return [_health_check(name, before[name], after[name], must_read) for name in before]


def _health_check(name, before, after, must_read=False):
    looked, expected = f"the health of {name} afterwards", WELL
    unread = ("not ok", expected) if must_read else ("to note", "")
    if after is None:
        if before is None:
            return Check(looked, unread[1], "not looked at: smartctl says nothing of it", unread[0])
        return Check(looked, expected, "it no longer answers smartctl", "not ok")
    if after["passed"] is None:
        return Check(looked, unread[1], "not said by smartctl", unread[0])
    verdict = "passed" if after["passed"] else "FAILED"
    earlier = before["media_errors"] if before else None
    if after["media_errors"] is None or earlier is None:
        return Check(looked, "passed", f"{verdict}, its media errors not said", "ok" if after["passed"] else "not ok")
    new = after["media_errors"] - earlier
    words = f"{new} new media error{'' if new == 1 else 's'}" if new > 0 else "no new media errors"
    return Check(looked, expected, f"{verdict}, {words}", "ok" if after["passed"] and new <= 0 else "not ok")


class _BurnIn:
    """One burn-in: its loads in their order, what was seen, and its lines."""

    def __init__(self, args, programs, place):
        self.args, self.programs, self.place = args, programs, place
        self.part = args.burn_in
        self.seconds = args.time or TIMES[self.part]
        self.began, self.log_began = CLOCK.now(), None
        self.seen = _Seen(programs, self.part in ("card", "all"))
        self.lines, self.checks = [], []
        self.before = self.given = None

    def say(self, line):
        self.lines.append(line)
        with contextlib.suppress(OSError):          # the window was closed, say: the report has the line, and what was started must still be stopped
            self.place.say(f"accept: {line}")

    def add(self, checks):
        for check in checks:
            self.checks.append(check)
            self.say(serverreport.line(check))

    def phases(self):
        """The loads, as lists of those that run at once; Refused or Missing if one cannot run here."""
        loads = []
        if self.part in ("memory", "all"):
            loads += self.memory_loads()
        if self.part in ("disks", "all"):
            loads += self.disk_loads()
        if self.part in ("card", "all"):
            loads.append(self.card_load())
        return [loads] if self.part == "all" else [[load] for load in loads]

    def memory_loads(self):
        self.before = serversensors.available(ROOT)
        if not self.before:
            raise Refused("the memory available cannot be read from /proc/meminfo")
        self.given = round(self.before * MEMORY_SHARE)
        first = serverburnload.Memory(self.programs.need("stress-ng"), self.given, self.seconds)
        if self.part == "all":
            return [first]
        return [first, serverburnload.SecondMemory(self.programs.need("memtester"), max(1, min(SECOND_MIB, self.before // 2)))]

    def disk_loads(self):
        fio = self.programs.need("fio")
        loads = [scratch_load(fio, folder, self.seconds) for folder in self.args.scratch]
        for device in self.args.blank_disk:
            number = serverburnload.disk_number(ROOT, device)          # before the look: what comes after it is then another disk
            why = why_not_blank(self.programs, device)
            if why:
                raise Refused(f"{device} is not blank: {why}")
            if number is None:
                raise Refused(f"{device} is not written over: this kernel gives its disks no numbers (/sys/block/{Path(device).name}/diskseq), so another disk that took its place would not be noticed")
            loads.append(device_load(fio, device, self.seconds, still_blank(self.programs, device, number)))
        return loads + [device_load(fio, device, self.seconds) for device in self.args.read_disk]

    def card_load(self):
        if read_card(self.programs) is None:
            raise Refused("the card does not answer nvidia-smi: install its driver first")
        account, why = serverburncard.account_named(self.args.card_load_as)
        if why:
            raise Refused(f"--card-load-as {self.args.card_load_as}: {why}")
        why = serverburncard.why_not_from_here(self.args.card_load)
        if why:
            raise Refused(f"--card-load: {why}")
        return serverburnload.Card(self.args.card_load, self.seconds, account, lambda: on_card(self.programs))

    def confirm(self):
        """Ask, for each blank disk, that its name be typed."""
        for device in self.args.blank_disk:
            name = Path(device).name
            try:
                typed = ask(f"Everything on {device} will be written over. It looks blank. Type {name} to go on: ")
            except EOFError:
                typed = ""
            if typed.strip() != name:
                raise Refused(f"not confirmed: {device} was not touched")

    def run(self, phases):
        """Run the loads, then look at the machine; whether all is well."""
        names = disk_names(self.programs)
        before, numbers = healths(self.programs, names), disk_numbers(names)
        self.log_began = self.kernel_log_ends()
        for loads in phases:
            self.watch(loads)
            for load in loads:
                self.add([*load.checks(), *load.left])
                if not load.fault:
                    self.add(self.measured(load))
            if self.part == "memory" and loads[0].fault:
                break
        self.add([self.kernel_check(), *went_checks(numbers, disk_numbers(names)),
                  *health_checks(before, healths(self.programs, names), self.part in ("disks", "all"), names is not None), self.sensors_note()])
        words, well = serverreport.total(f"burn-in {self.part}", self.checks)
        self.say(words)
        return well

    def watch(self, loads):
        """Run these loads at once until each has ended; none is left running, whatever happens."""
        started = next_look = CLOCK.steady()
        ended = through = False
        try:
            for load in loads:
                load.start()
            running = [load for load in sorted(loads, key=not_the_cards) if load.running()]
            while running:
                if CLOCK.wait_for(running[0].child, POLL) is not None:
                    CLOCK.sleep(POLL)
                if CLOCK.steady() >= next_look:
                    self.seen.look()
                    next_look = CLOCK.steady() + SAMPLE
                    self.spare_the_card(running, CLOCK.steady() - started)
                for load in running:
                    if load.running():
                        load.step(CLOCK.steady() - started)
                    if not load.running() and isinstance(load, serverburnload.Card):
                        load.stop()
                        self.seen.card = False          # where the card hangs, each nvidia-smi that asks it would stay behind
                    elif not load.running():          # it is not waited for while the card is under load: `stop_all` does that, when the card's has ended
                        load.ask_to_end()
                for load in loads:
                    load.look_behind()
                running = [load for load in running if load.running()]
            ended = True
        finally:
            try:
                stop_all(loads)
                through = ended
            finally:
                if not through:          # `run` judges nothing then, and what stays behind is said all the same
                    self.add([check for load in loads for check in load.left])

    def spare_the_card(self, running, gone):
        """Stop the card's load, and no other, when the card is too hot or cannot be watched."""
        why = self.seen.danger()
        for load in running:
            if why and isinstance(load, serverburnload.Card):
                load.spare(gone, why)

    def measured(self, load):
        """What the sensors say of a load that went well: whether it was a load at all."""
        if isinstance(load, serverburnload.Memory):
            held = 0 if self.seen.least is None else max(0, self.before - self.seen.least)
            wanted = round(self.given * HELD_SHARE)
            return [Check("the memory it held", f"at least {wanted} MiB", f"{held} MiB", "ok" if held >= wanted else "not ok")]
        return self.card_checks() if isinstance(load, serverburnload.Card) else []

    def card_checks(self):
        seen = self.seen
        if seen.power is None or not seen.limit:
            power = Check("the card's power", "", "not said by nvidia-smi", "to note")
        else:
            wanted = seen.limit * POWER_SHARE
            power = Check("the card's power", f"at least {wanted:.0f} W, {POWER_SHARE:.0%} of its {seen.limit:.0f} W limit",
                          f"at most {seen.power:.0f} W", "ok" if seen.power >= wanted else "not ok")
        hottest = "not said by nvidia-smi" if seen.temperature is None else f"at most {seen.temperature} C"
        if seen.heat_limit is not None:
            hottest += f" (its limit is {seen.heat_limit} C)"
        return [power, Check("the card's temperature", "", hottest, "to note")]

    def kernel_log_ends(self):
        """Where the kernel's log ends now, by the journal's own mark; None if it does not say."""
        done = self.programs.read("journalctl", "--show-cursor", "-k", "-n", "0", "--no-pager", within=LOG_WITHIN)
        lines = done.stdout.splitlines() if done and done.returncode == 0 else []
        return next((line.partition(": ")[2].strip() for line in lines if line.startswith("-- cursor: ")), None)

    def kernel_check(self):
        """The hardware errors the kernel wrote down since the start: from where its log ended then, as a clock that was set back gives them earlier times."""
        looked = "hardware errors in the kernel's log during it"
        words = ["-k", "--no-pager", "-o", "short-iso"]
        words = [f"--after-cursor={self.log_began}", *words] if self.log_began else [*words, "--since", f"@{int(self.began)}"]
        done = self.programs.read("journalctl", *words, within=LOG_WITHIN)
        if done is None or done.returncode != 0:
            return Check(looked, "", "not looked at: journalctl cannot read it", "to note")
        errors = [line.strip() for line in done.stdout.splitlines() if HARDWARE.search(line)]
        return Check(looked, "none", f"{len(errors)}: {'; '.join(errors[:3])}" if errors else "none", "not ok" if errors else "ok")

    def sensors_note(self):
        found = ", ".join(f"{name} {value} C" for name, value in sorted(self.seen.hottest.items()))
        return Check("the hottest sensors", "", found or "none could be read", "to note")

    def stopped(self):
        """Say that somebody stopped it; the exit code."""
        return self.ended_early("stopped by hand")

    def ended_early(self, why):
        """Say why nothing was judged; the exit code."""
        words = f"burn-in {self.part}: {why}: nothing was judged"
        self.lines.append(words)
        with contextlib.suppress(OSError):
            self.place.fail(f"accept: {words}", 236)
        return 236

    def dry_run(self, phases):
        for load in (load for loads in phases for load in loads):
            self.say(f"would run: {load.command()}")
        self.say("--dry-run: nothing was started")
        return 0

    def report(self, folder, why_gone):
        """Write the lines to a file; 0, or the exit code, said. The folder was made at the start, and is not made again: it would be on the system disk where its stick was pulled out."""
        gone = why_gone() or (None if Path(folder).is_dir() else f"{folder} is not there any more")
        if gone:
            return self.place.fail(f"accept: {gone}, so the report was not written: what it says is above", 237)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.began))
        header = f"server-setup burn-in {self.part}: here, {stamp}"
        try:
            path = serverreport.write(folder, f"burn-in-{self.part}", "here", [header, *self.lines], self.began)
        except serverreport.ReportError as error:
            return self.place.fail(f"accept: {error}", 237)
        self.say(f"the report is in {path}")
        return 0


def burn_in(args):
    """Run the burn-in these arguments ask for; the exit code."""
    place = Place("here")
    if os.geteuid() != 0:
        return place.fail(f"accept: the burn-in needs root: run it with sudo in front{NOT_STARTED}", 237)
    try:
        with stops.stopping_once(), Programs(args.programs) as programs:
            burn = _BurnIn(args, programs, place)
            phases = burn.phases()
            if not args.dry_run:
                why_gone = ready_folder(args.out) if args.out else None
                burn.confirm()
            burn.say(f"burn-in {burn.part}: {format_duration(burn.seconds)}")
            if args.dry_run:
                return burn.dry_run(phases)
            try:
                code = 0 if burn.run(phases) else 236
            except KeyboardInterrupt:          # what was found until then goes into the report too
                code = burn.stopped()
            except Exception as error:  # noqa: BLE001 (hours of work: what was found is written down, whatever went wrong)
                code = burn.ended_early(f"a fault in accept itself ({type(error).__name__}: {error})")
            return (burn.report(args.out, why_gone) if args.out else 0) or code
    except (Refused, Missing) as error:
        return place.fail(f"accept: {error}{NOT_STARTED}", 237)
    except KeyboardInterrupt:
        return place.fail(f"accept: burn-in {args.burn_in}: stopped by hand: nothing was judged", 236)
