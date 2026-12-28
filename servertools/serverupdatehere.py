"""server-setup update --here --packages FOLDER: the deliberate update of a machine that has no network, at its own keyboard, from a folder of
packages on a drive plugged into it (PLAN.md, "Packages from a drive"; Settled 220). As root. It is server-setup update (serverupdate.py) with
four differences: nothing goes over ssh; every question apt is asked is asked with the folder as its only source (serverfromfolder.py), and a
look at the folder comes before anything is changed; the OK is a typed word, not a dialog; and the machine is not restarted: it says to.
The hold is let go for the upgrade and put back after it, also when the upgrade fails or the next kernel has not the driver's module.

Before anything is changed it works out what the upgrade would leave (Settled 226): the read simulates the full upgrade with the hold let go,
against a copy of dpkg's record in which `hold` is made `install` (apt 3.2 does not show held packages to `--ignore-hold`), and asks the folder what
each kernel's NVIDIA modules package it would install needs; `foretell` reads from that the driver's version afterwards, the kernel booted next,
and that kernel's NVIDIA module. An upgrade that would leave that kernel without the driver's module is refused."""
import contextlib
import os
import re
import threading
import time

from servertools import (
    rootsown,
    serverdriver,
    serverfromfolder,
    serverhold,
    servernetworkoff,
    serverplace,
    serverunwhole,
    serverupdate,
    stops,
    typed,
)

REFUSED, NOT_AS_ASKED, LEFT = 185, 207, 184
WORD = "update"
SAY_AGAIN = 300          # seconds between two lines that say that the upgrade still runs
UPGRADE = "DEBIAN_FRONTEND=noninteractive apt-get $from -y -q -o Dpkg::Options::=--force-confold dist-upgrade"
SIMULATED, CANDIDATE = "apt-get -s -q dist-upgrade", "apt-cache policy"
AGAIN = "run this update again"
# The read's part on the machine as the upgrade would leave it. Nothing of it is said when dpkg's record cannot be copied or apt cannot simulate.
AFTER = (
    'eval "$(apt-config shell record Dir::State::status/f 2>/dev/null)"',
    ("if sed 's/^Status: hold ok installed$/Status: install ok installed/' \"${record:-/var/lib/dpkg/status}\" > \"$one/record\" 2>/dev/null "
     '&& apt-get $from -s -q -o Dir::State::status="$one/record" dist-upgrade > "$one/after" 2>/dev/null; then'),
    "  echo @@after@@; grep -E '^(Inst|Remv) ' \"$one/after\"",
    ("  echo @@aftermodules@@; sed -n 's/^Inst \\(linux-modules-nvidia-[^ ]*\\) .*(\\([^ ]*\\) .*/\\1 \\2/p' \"$one/after\" "
     "| while read -r name version; do"),
    "    echo \"$name $(apt-cache $from show \"$name=$version\" 2>/dev/null | sed -n 's/^Depends: //p' | head -1)\"",
    "  done",
    "  echo @@afterend@@",
    "fi",
)
DRIVER = ("nvidia-headless-no-dkms-", "nvidia-driver-")
KERNEL_IMAGE = re.compile(r"linux-image-(?:unsigned-)?(\d.*)")
MODULE_OF = re.compile(r"nvidia-kernel-common-[a-z0-9.+-]+ \(>= (\d[0-9.]*)")
UNKNOWN = "what the upgrade would leave could not be worked out"


def _setup(*words):
    """A line of server-setup's at this machine."""
    return typed.line("server-setup", *words, "--here")


def _order():
    return (f"the order on a machine whose system disk is read-only: close the private drives; {_setup('read-only', 'off')} and restart; "
            f"this update; restart; {_setup('accept')}; {_setup('read-only', 'on')}")


def read_script():
    """Update's read for a folder of packages (the script's first argument): the folder is made apt's only source, then today's read is made
    with the simulated upgrade and each held package's candidate asked of that source. When apt cannot read the folder's index it says so in a
    line of its own, and reads on. Before today's read comes what the upgrade would leave (AFTER)."""
    read = serverupdate.READ.replace(SIMULATED, "apt-get $from -s -q dist-upgrade").replace(CANDIDATE, "apt-cache $from policy")
    lines = ["packages=$1", *serverfromfolder.SOURCE,
             f'if ! {serverfromfolder.UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi', *AFTER, read]
    return "\n".join(lines) + "\n"


def read_after(text):
    """What the read says the upgrade would change with the hold let go: (the changes, as serverupdate reads a simulation's lines; what each
    NVIDIA modules package among them needs, by name). None when that part of the answer is not there whole."""
    lines = text.splitlines()
    try:
        first, middle, last = lines.index("@@after@@"), lines.index("@@aftermodules@@"), lines.index("@@afterend@@")
    except ValueError:
        return None
    if not first < middle < last:
        return None
    parts = {"changes": []}
    for line in lines[first + 1:middle]:
        serverupdate._parse_change(parts, line)
    needs = {}
    for line in lines[middle + 1:last]:
        name, _, said = line.partition(" ")
        if name:
            needs[name] = said.strip()
    return parts["changes"], needs


def _driver_after(driver, changes):
    """(the driver's version after the changes, '' for none; the driver package removed with none put in its place, or None)."""
    put = [new.split("-")[0] for action, name, _, new in changes if action == "Inst" and name.startswith(DRIVER)]
    gone = [name for action, name, _, _ in changes if action == "Remv" and name.startswith(DRIVER)]
    if put:
        return put[0], None
    return ("", gone[0]) if gone else (driver, None)


def _kernel_after(kernel, changes):
    """The kernel booted next after the changes: the newest, by its numbers, of today's and those newly installed."""
    new = [found.group(1) for action, name, old, _ in changes
           if action == "Inst" and not old and (found := KERNEL_IMAGE.fullmatch(name))]
    return max([kernel, *new], key=lambda name: tuple(int(part) for part in re.findall(r"\d+", name)))


def foretell(driver, module, kernel, changes, needs):
    """The machine as the upgrade would leave it, from the driver's version, the next kernel's NVIDIA module and the kernel booted next as they
    are now, the changes and what each modules package needs: (the kernel booted next; its NVIDIA module's version, '' for none, None when its
    modules package does not say which driver it is of; the driver's version, '' for none; the driver package removed with none in its place,
    or None). A modules package is of the version it needs of nvidia-kernel-common (`>= X`)."""
    driver_after, removed = _driver_after(driver, changes)
    kernel_after = _kernel_after(kernel, changes)
    said, taken = [], False
    for action, name, _, _ in changes:
        if name.startswith("linux-modules-nvidia-") and name.endswith(f"-{kernel_after}"):
            found = MODULE_OF.search(needs.get(name, ""))
            said += [found.group(1) if found else None] if action == "Inst" else []
            taken = taken or action == "Remv"
    if said:
        module_after = driver_after if driver_after in said else said[0]
    elif taken:
        module_after = ""
    else:
        module_after = module if kernel_after == kernel else ""
    return kernel_after, module_after, driver_after, removed


def upgrade_script(hold_off):
    """The change: the hold let go (HOLD_OFF, the hold's own lines, or None when nothing is held), the folder's index read, the full upgrade from
    the folder alone; a step that fails ends it."""
    chain = f"{serverfromfolder.UPDATE} >/dev/null && {UPGRADE}"
    return "\n".join(["packages=$1", *serverfromfolder.SOURCE, f"{hold_off} && {chain}" if hold_off else chain]) + "\n"


class _Update:
    """One run on this machine."""

    def __init__(self, place, folder):
        self.place, self.folder = place, folder
        self.alone = f"from {folder} on the server alone"

    def say(self, line):
        self.place.say(f"update: {line}")

    def fail(self, line, code):
        return self.place.fail(f"update: {line}", code)

    def read(self):
        """(exit code, stderr, the update's facts, the driver's, the hold's, the answer itself)."""
        code, out, err = self.place.ask(read_script(), [self.folder])
        if code != 0:
            return code, err, None, None, None, out
        return 0, err, serverupdate.read_update(out), serverdriver.read_drivers(out), serverhold.read_hold(out), out

    def unwhole(self, facts, *begins):
        """serverunwhole.words, for this machine and its folder."""
        return serverunwhole.words(facts, *begins, source=f" from {self.folder} (sudo dpkg -i its .deb there)")

    def refused_at_the_read(self, code, err, drivers, out):
        """Why nothing is to be changed, said, and its exit code; None when the update may go on."""
        if code == rootsown.NOT_ROOTS:
            return self.fail(f"{serverplace.last_line(err)}: {serverfromfolder.NOTHING}", serverfromfolder.NOT_LISTED)
        if code != 0:
            facts = serverupdate.read_update(out)
            if facts["unwhole"]:
                return self.fail(self.unwhole(facts, serverunwhole.refused_by_apt(err)), serverupdate.UPGRADE_FAILED)
            return self.place.read_failed("update", code, err, REFUSED, after="; nothing was changed")
        if serverplace.refused_under_layer(self.place.name, "update", out):
            return self.fail(_order(), 244)
        if "index" in drivers:
            return self.fail(f"apt cannot read the index of {self.folder} on the server ({drivers['index']}): {serverfromfolder.NOTHING}",
                             serverfromfolder.NOT_LISTED)
        return None

    def left(self, facts, hold, out):
        """What the upgrade would leave, worked out and said; None when the update may go on, else the exit code: nothing is changed."""
        if not facts["driver_version"]:
            return None
        after = read_after(out)
        if after is None:
            return self.fail(f"{UNKNOWN} (the upgrade could not be simulated with the hold let go): nothing was changed", LEFT)
        kernel, module, driver, removed = foretell(facts["driver_version"], facts["next_module"], hold["next"], *after)
        if removed:
            return self.fail(f"the upgrade would remove the NVIDIA driver ({removed}) and put none in its place: nothing was changed", LEFT)
        if module is None:
            return self.fail(f"{UNKNOWN} (the NVIDIA modules package for {kernel} does not say which driver it is of): nothing was changed", LEFT)
        would = f"after the upgrade the kernel booted next would be {kernel}, with "
        if module == driver:
            self.say(f"{would}the NVIDIA module {module}, as the driver")
            return None
        self.fail(f"{would}{f'the NVIDIA module {module}' if module else 'no NVIDIA module'}, not {driver} as the driver would be: the card would "
                  "not work after a restart; nothing was changed", LEFT)
        return self.fail(f"either {self.folder} on the server holds no NVIDIA modules of that driver for that kernel, or apt would bring the new "
                         "kernel and keep the driver's packages back: this update cannot be made from this folder as it is", LEFT)

    def say_dry_run(self, facts):
        changes = facts["changes"]
        new = sum(1 for change in changes if change[0] == "Inst" and not change[2])
        upgraded = sum(1 for change in changes if change[0] == "Inst" and change[2])
        removed = sum(1 for change in changes if change[0] == "Remv")
        self.say(f"would change {len(changes)} packages ({new} new, {upgraded} upgraded, {removed} removed), {self.alone}")
        for name, has, offered in facts["held_newer"]:
            self.say(f"held, newer offered: {name} {has} -> {offered}")
        self.say(f"then the hold put back; nothing restarts the machine: restart it yourself afterwards (running kernel {facts['kernel_now']} now)")
        self.place.say("--dry-run: nothing was changed")

    def confirmed(self, facts):
        count = len(facts["changes"]) + len(facts["held_newer"])
        try:
            typed = servernetworkoff.ask(f"Update this machine from {self.folder} alone? {count} packages change, and the hold is let go and put "
                                         f"back. Nothing restarts it: restart it yourself afterwards. Type {WORD} to go on: ")
        except EOFError:
            return False
        return typed.strip() == WORD

    def hold_is_whole(self, hold):
        """Whether the hold is on as `hold on` would leave it; so it is, too, where there is nothing to hold."""
        names = serverhold.hold_set(hold)
        to_hold, _, write, snap = serverhold._plan_on(self.place.name, hold, names)
        return not names or not (to_hold or write or snap)

    def hold_on(self, hold=None):
        """Put the hold back, from the hold's facts just read or read now; whether it is complete afterwards (its own lines say how it is)."""
        if hold is None:
            code, out, _ = self.place.ask(serverhold.READ + "\n")
            if code != 0:
                return False
            hold = serverhold.read_hold(out)
        names = serverhold.hold_set(hold)
        to_hold, text, write, snap = serverhold._plan_on(self.place.name, hold, names)
        if to_hold or write or snap:
            script = serverhold.change_script("on", to_hold, text.splitlines() if write else None, serverhold.HOLD_FILE, "hold" if snap else None)
            self.place.ask(script)
            code, out, _ = self.place.ask(serverhold.READ + "\n")
            if code != 0:
                return False
            hold = serverhold.read_hold(out)
        return serverhold._report_after_change_on(self.place.name, hold, names) == 0

    def upgrade(self, hold):
        """Let the hold go and upgrade from the folder; None when done, else the exit code, the hold put back. No limit of time: past one only the shell would be ended, and apt would go on, out of reach and holding dpkg's lock."""
        names = serverhold.hold_set(hold)
        held = hold["file"] is not None or any(name in hold["held"] for name in names)
        off = serverhold.change_script("off", names, hold["file"] is not None, serverhold.HOLD_FILE).rstrip("\n") if held else None
        with self.saying_that_it_runs():
            code, _, err = self.place.ask(upgrade_script(off), [self.folder], limit=None)
        if code == 0:
            self.say(f"upgraded {self.alone}")
            return None
        back = "was put back" if self.hold_on() else "is NOT complete"
        return self.fail(f"the upgrade failed (exit {code}): {serverplace.last_line(err)}; the hold {back}. Do not restart this machine: {AGAIN}", serverupdate.UPGRADE_FAILED)

    @contextlib.contextmanager
    def saying_that_it_runs(self):
        """While the block runs, a line every SAY_AGAIN seconds: nobody sees what apt does."""
        ended, began = threading.Event(), time.monotonic()

        def say():
            while not ended.wait(SAY_AGAIN):
                self.say(f"the upgrade still runs, {(time.monotonic() - began) // 60:.0f} minutes by now: do not restart this machine, and do not switch it off or pull the drive out")
        teller = threading.Thread(target=say, daemon=True)
        teller.start()
        try:
            yield
        finally:
            ended.set()
            teller.join()

    def nothing_new(self, facts, hold, dry_run):
        """With nothing to change: what an update before this one may have left, a module that is not the driver's or a hold that is off, said, and the hold put back; the exit code."""
        nothing = "nothing to update, and the server runs its newest kernel"
        whole = self.hold_is_whole(hold)
        driver, module = facts["driver_version"], facts["next_module"]
        wrong = facts["unwhole"] or (driver and module != driver)
        if wrong:
            state = "is on" if whole else "is NOT complete" if dry_run else "was put back" if self.hold_on(hold) else "is NOT complete"
        if facts["unwhole"]:
            return self.fail(f"{self.unwhole(facts)}; the hold {state}", serverupdate.UPGRADE_FAILED)
        if wrong:
            return self.fail(f"nothing to update, but the kernel booted next, {hold['next']}, has the NVIDIA module {module or 'none'}, not {driver} as the "
                             f"driver: do not restart this machine; the hold {state}", 216)
        if whole:
            self.say(f"{nothing}: nothing was changed")
            return 0
        if dry_run:
            self.say(f"{nothing}; the hold is not complete, and would be put back")
            self.place.say("--dry-run: nothing was changed")
            return 0
        self.say(f"{nothing}; the hold was not complete, and is put back")
        return 0 if self.hold_on(hold) else self.fail(f"the hold is not complete, as said above: {AGAIN}", NOT_AS_ASKED)

    def finish(self):
        """After the upgrade: the machine read again, the next kernel's module matched to the driver, the hold put back; the exit code. Nothing here asks for the folder: its drive may be gone once apt has read all it needs."""
        code, out, _ = self.place.ask(serverupdate.READ + "\n")
        if code != 0:
            back = f"was put back; then {AGAIN}" if self.hold_on() else f"is NOT complete: {AGAIN}"
            return self.fail(f"the upgrade was made, but this machine could not be read again ({'no answer' if code is None else f'exit {code}'}): "
                             f"whether the kernel booted next has the driver's module is not known: do not restart this machine; the hold {back}", NOT_AS_ASKED)
        facts, hold = serverupdate.read_update(out), serverhold.read_hold(out)
        driver, module, kernel = facts["driver_version"], facts["next_module"], hold["next"]
        if driver and module != driver:
            back = "was put back" if self.hold_on(hold) else f"is NOT complete: {AGAIN}"
            return self.fail(f"the kernel booted next, {kernel}, has the NVIDIA module {module or 'none'}, not {driver} as the driver: do not "
                             f"restart this machine; the hold {back}", 216)
        self.say(f"the kernel booted next, {kernel}, has the NVIDIA module {driver}, as the driver" if driver
                 else "no NVIDIA driver installed: no module to match")
        if not self.hold_on(hold):
            return self.fail(f"upgraded, but the hold is not complete, as said above: {AGAIN}", NOT_AS_ASKED)
        self.say("done: upgraded, and the hold is on; nothing was restarted: restart this machine now, then "
                 f"{_setup('accept')} (and {_setup('read-only', 'on')}, if it was on before)")
        return 0

    def to_its_end(self, hold):
        """The upgrade and all that follows it, which no stop cuts off: half way the hold is off and packages are not set up. The exit code."""
        self.say("this can take half an hour or more; a line every 5 minutes says that it still runs. A stop (Ctrl-C, a closed window) is heard once it has ended and the hold is back")
        with stops.to_its_end() as came:
            self.place.apart = True
            failed = self.upgrade(hold)
            code = self.finish() if failed is None else failed
            if came:
                self.fail("a stop was asked for meanwhile: nothing was cut off, and what is said above is how it ended", code)
        return code


def update_here(folder, dry_run=False):
    """Update this machine from the folder of packages alone; the exit code."""
    run = _Update(serverplace.Place("here"), folder)
    if os.geteuid() != 0:
        return run.fail("it needs root: run it with sudo in front; nothing was changed", REFUSED)
    code, err, facts, drivers, hold, out = run.read()
    refused = run.refused_at_the_read(code, err, drivers, out)
    if refused is not None:
        return refused
    if not serverupdate._check_card(run.place.name, drivers):
        return 212
    if serverupdate.nothing_to_do(facts, hold):
        return run.nothing_new(facts, hold, dry_run)
    code, _ = serverfromfolder.look(run.place, "update", folder, [], serverfromfolder.NOT_LISTED)
    if code != 0:
        return code
    refused = run.left(facts, hold, out)
    if refused is not None:
        return refused
    if dry_run:
        run.say_dry_run(facts)
        return 0
    if facts["unwhole"]:
        run.say(f"{serverunwhole.not_whole(facts['unwhole'])}, and this one is to finish it: do not restart this machine before it has")
    if not run.confirmed(facts):
        return run.fail("not confirmed: nothing was changed", 213)
    return run.to_its_end(hold)
