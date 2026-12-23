"""server-setup update --here --packages FOLDER: the deliberate update of a machine that has no network, at its own keyboard, from a folder of
packages on a drive plugged into it (PLAN.md, "Packages from a drive"; Settled 220). As root. It is server-setup update (serverupdate.py) with
four differences: nothing goes over ssh; every question apt is asked is asked with the folder as its only source (serverfromfolder.py), and a
look at the folder comes before anything is changed; the OK is a typed word, not a dialog; and the machine is not restarted: it says to.
The hold is let go for the upgrade and put back after it, also when the upgrade fails or the next kernel has not the driver's module."""
import os

from servertools import (
    serverdriver,
    serverfromfolder,
    serverhold,
    servernetworkoff,
    serverplace,
    serverupdate,
)

REFUSED, NOT_AS_ASKED = 185, 207
WORD = "update"
UPGRADE = "DEBIAN_FRONTEND=noninteractive apt-get $from -y -q -o Dpkg::Options::=--force-confold dist-upgrade"
SIMULATED, CANDIDATE = "apt-get -s -q dist-upgrade", "apt-cache policy"
ORDER = ("the order on a machine whose system disk is read-only: close the private drives; server-setup read-only off --here and restart; "
         "this update; restart; server-setup accept --here; server-setup read-only on --here")
AGAIN = "run this update again"


def read_script():
    """Update's read for a folder of packages (the script's first argument): the folder is made apt's only source, then today's read is made
    with the simulated upgrade and each held package's candidate asked of that source. When apt cannot read the folder's index it says so in a
    line of its own, and reads on."""
    read = serverupdate.READ.replace(SIMULATED, "apt-get $from -s -q dist-upgrade").replace(CANDIDATE, "apt-cache $from policy")
    lines = ["packages=$1", *serverfromfolder.SOURCE,
             f'if ! {serverfromfolder.UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi', read]
    return "\n".join(lines) + "\n"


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

    def refused_at_the_read(self, code, err, drivers, out):
        """Why nothing is to be changed, said, and its exit code; None when the update may go on."""
        if code != 0:
            return self.place.read_failed("update", code, err, REFUSED, after="; nothing was changed")
        if serverplace.refused_under_layer(self.place.name, "update", out):
            return self.fail(ORDER, 244)
        if "index" in drivers:
            return self.fail(f"apt cannot read the index of {self.folder} on the server ({drivers['index']}): {serverfromfolder.NOTHING}",
                             serverfromfolder.NOT_LISTED)
        return None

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
        """Let the hold go and upgrade from the folder; None when done, else the exit code, the hold put back."""
        names = serverhold.hold_set(hold)
        held = hold["file"] is not None or any(name in hold["held"] for name in names)
        off = serverhold.change_script("off", names, hold["file"] is not None, serverhold.HOLD_FILE).rstrip("\n") if held else None
        code, _, err = self.place.ask(upgrade_script(off), [self.folder], limit=serverupdate.UPGRADE_TIME_LIMIT)
        if code == 0:
            self.say(f"upgraded {self.alone}")
            return None
        back = "was put back" if self.hold_on() else f"is NOT complete: {AGAIN}"
        if code is None:
            return self.fail(f"the upgrade did not end within {serverupdate.UPGRADE_TIME_LIMIT // 60} minutes; the hold {back}", 215)
        return self.fail(f"the upgrade failed (exit {code}): {serverplace.last_line(err)}; the hold {back}", 215)

    def finish(self):
        """After the upgrade: the machine read again, the next kernel's module matched to the driver, the hold put back; the exit code."""
        code, _, facts, _, hold, _ = self.read()
        if code != 0:
            return self.fail(f"the upgrade was made, but this machine could not be read again ({'no answer' if code is None else f'exit {code}'}): "
                             f"the hold may be off: {AGAIN}", NOT_AS_ASKED)
        driver, module, kernel = facts["driver_version"], facts["next_module"], hold["next"]
        if driver and module != driver:
            back = "was put back" if self.hold_on(hold) else f"is NOT complete: {AGAIN}"
            return self.fail(f"the kernel booted next, {kernel}, has the NVIDIA module {module or 'none'}, not {driver} as the driver: do not "
                             f"restart this machine; the hold {back}", 216)
        self.say(f"the kernel booted next, {kernel}, has the NVIDIA module {driver}, as the driver" if driver
                 else "no NVIDIA driver installed: no module to match")
        if not self.hold_on(hold):
            return self.fail(f"upgraded, but the hold is not complete, as said above: {AGAIN}", NOT_AS_ASKED)
        self.say("done: upgraded, and the hold is on; nothing was restarted: restart this machine now, then server-setup accept --here (and "
                 "server-setup read-only on --here, if it was on before)")
        return 0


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
    if serverupdate._check_nothing_to_do(run.place.name, facts, hold):
        return 0
    code, _ = serverfromfolder.look(run.place, "update", folder, [], serverfromfolder.NOT_LISTED)
    if code != 0:
        return code
    if dry_run:
        run.say_dry_run(facts)
        return 0
    if not run.confirmed(facts):
        return run.fail("not confirmed: nothing was changed", 213)
    failed = run.upgrade(hold)
    return run.finish() if failed is None else failed
