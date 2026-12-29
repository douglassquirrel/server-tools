"""server-setup network reopen: the way back from network off. At the machine's own keyboard only, since what it does needs someone there to see
that the network comes back. It undoes exactly what network off did and nothing else: the files network off wrote (only those that carry its own
first line), the radios' block, NetworkManager's networking where network off turned it off, and the boot image. It never touches the firewall,
ssh or a network's name or password. It can be run again, and says the reopening in the set-up window's record. PLAN.md, Settled 170 (qiang's
Request 18)."""
import os
import sys
from pathlib import Path

from servertools import servernetwork, servernetworkoff, serverreport, typed
from servertools.servernetworkoff import _Failed
from servertools.serverplace import Place, last_line

WORD = "reopen"
OURS = "# server-tools' server-setup network off:"   # the first words of every file network off writes (servernetworkoff.NOTE)
FILES = (servernetwork.MODULES_FILE, servernetwork.LINKS_FILE, servernetwork.IMAGE_FILE)


def _file(path):
    return servernetworkoff.ROOT / path.lstrip("/")


def _ours(path):
    """Whether this file is there and was written by network off."""
    try:
        return _file(path).read_text(encoding="utf-8").startswith(OURS)
    except OSError:
        return False


def _blocked_radios():
    """The radios network off blocked, or something else did: (soft file, name, type)."""
    found = []
    for soft in sorted((servernetworkoff.ROOT / "sys/class/rfkill").glob("*/soft")):
        try:
            if soft.read_text(encoding="utf-8").strip() == "1":
                found.append((soft, (soft.parent / "name").read_text(encoding="utf-8").strip(),
                              (soft.parent / "type").read_text(encoding="utf-8").strip()))
        except OSError:
            continue
    return found


def _count(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


class _Reopen:
    """One run of network reopen on this machine."""

    def __init__(self, place, now):
        self.place, self.now = place, now

    def say(self, line):
        self.place.say(f"network reopen: {line}")

    def fail(self, line, code):
        return self.place.fail(f"network reopen: {line}", code)

    def read(self):
        """The machine's facts; a _Failed if they cannot be read."""
        root = "" if servernetworkoff.ROOT == Path("/") else str(servernetworkoff.ROOT)
        code, out, err = self.place.ask(servernetwork.READ, [root])
        facts = servernetwork.read_facts(out) if code == 0 else None
        if facts is None:
            raise _Failed(f"the network cannot be read: {'no answer' if code is None else last_line(err)}")
        return facts

    def found(self, files, radios):
        parts = []
        if files:
            parts.append(f"closed by network off: {', '.join(files)}")
        if radios:
            parts.append(f"radios blocked: {', '.join(f'{name} ({kind})' for _, name, kind in radios)}")
        self.say(f"found: {'; '.join(parts)}")

    def question(self, files, radios):
        parts = []
        if files:
            what = {1: "the file that keeps", 2: "the two files that keep"}.get(len(files), f"the {len(files)} files that keep")
            parts.append(f"removes {what} it closed")
        if radios:
            parts.append(f"unblocks {_count(len(radios), 'radio')}")
        return ("This opens every network of this machine again, undoing what network off did: it " + " and ".join(parts) + ". It does not "
                f"touch the firewall, ssh or any network's name or password. Type {WORD} to go on: ")

    def confirmed(self, files, radios):
        try:
            return servernetworkoff.ask(self.question(files, radios)).strip() == WORD
        except EOFError:
            return False

    def would(self, files, radios):
        for path in files:
            tail = ", and make the boot image anew" if path == servernetwork.IMAGE_FILE else ""
            self.say(f"would remove {path}{tail}")
        if radios:
            self.say(f"would unblock {_count(len(radios), 'radio')}")

    def remove(self):
        """Remove network off's files, each said; (what failed, what was left because it is not ours)."""
        failures, left = [], []
        for path in FILES:
            if not _file(path).exists():
                continue
            if not _ours(path):
                self.say(f"note: not removed: {path} was not written by network off")
                left.append(f"{path} was not written by network off, so it was left: remove it by hand if it keeps the network closed")
                continue
            try:
                _file(path).unlink()
            except OSError as error:
                failures.append(f"{path} cannot be removed: {error.strerror}")
                continue
            if path == servernetwork.IMAGE_FILE:
                failures += self.image()
            else:
                self.say(f"removed {path}")
        return failures, left

    def image(self):
        """Make the boot image anew without our file; what failed. Put the file back if it cannot be made, so that the next run makes it again."""
        self.say("making the boot image anew without that file: about a minute")
        sys.stdout.flush()
        failure = servernetworkoff._run("update-initramfs", "-u", "-k", "all")
        if failure is None:
            self.say(f"removed {servernetwork.IMAGE_FILE}, and made the boot image anew")
            return []
        try:
            servernetworkoff._write(servernetwork.IMAGE_FILE, servernetworkoff.IMAGE_TEXT)
        except _Failed:
            pass
        return [f"the boot image cannot be made anew: {failure}; the network may stay down at the next start"]

    def unblock(self, radios):
        failures, done = [], 0
        for soft, name, kind in radios:
            try:
                soft.write_text("0\n", encoding="utf-8")
                done += 1
            except OSError as error:
                failures.append(f"the radio {name} ({kind}) cannot be unblocked: {error.strerror}")
        if done:
            self.say(f"unblocked {_count(done, 'radio')}")
        return failures

    def tell_the_manager(self):
        """Turn NetworkManager's networking on where it runs, and tell networkd to read its files again; what failed. That networkd cannot be told is a note: it may not run here, and all is read anew at the restart."""
        failure = None
        if servernetworkoff._run("systemctl", "is-active", "--quiet", "NetworkManager") is None:
            failure = servernetworkoff._run("nmcli", "networking", "on")
        untold = servernetworkoff._run("networkctl", "reload")
        if untold:
            self.say(f"note: {untold}")
        return [failure] if failure else []

    def judge(self):
        """Read the machine again and say how it is left; whether all is well."""
        checks = servernetwork.reopened_checks(self.read(), _file(servernetwork.IMAGE_FILE).exists())
        for check in checks:
            self.say(serverreport.line(check))
        words, well = serverreport.total("network reopen", checks)
        self.say(words)
        return well

    def write_window(self):
        """Write the reopening in the set-up window's record."""
        servernetworkoff._write(servernetwork.WINDOW_FILE, servernetwork.reopen_window(servernetworkoff.window(), self.now))

    def reopened_already(self, dry_run):
        """Nothing of network off's is left: write the reopening where the record still says closed, as after a run that could not, or after the lines of last resort; the exit code."""
        if not servernetwork.says_closed(servernetworkoff.window()):
            self.say("nothing to do: nothing network off did is left")
            return 0
        found = "nothing network off did is left; the set-up window's record"
        if dry_run:
            self.say(f"{found} does not say so: would write the reopening")
            self.say("--dry-run: nothing was changed")
            return 0
        self.write_window()
        self.say(f"{found} did not say so: the reopening is written now")
        self.say(RESTART)
        return 0


RESTART = "restart now, so that the links come up and the radios and their modules are loaded"


def network_reopen(dry_run, now):
    """Open this machine's network again; the exit code."""
    run = _Reopen(Place("here"), now)
    if os.geteuid() != 0:
        return run.fail("it needs root: run it with sudo in front; nothing was changed", 238)
    why = None if dry_run else servernetworkoff.not_at_the_keyboard()
    if why:
        return run.fail(f"run it at the machine's own keyboard: {why}; nothing was changed", 238)
    if servernetworkoff.layered():
        return run.fail("the system disk is read-only under a layer in memory, so what it changes in /etc would be gone at the next start: "
                        f"type, first, {typed.line('server-setup', 'read-only', 'off', '--here')} and then sudo reboot; then run this again; nothing was changed", 238)
    try:
        run.read()
    except _Failed as failed:
        return run.fail(f"{failed}; nothing was changed", 238)
    files = [path for path in FILES if _ours(path)]
    radios = _blocked_radios()
    if not files and not radios:
        try:
            return run.reopened_already(dry_run)
        except _Failed as failed:
            return run.fail(f"nothing network off did is left, but {failed}: run network reopen again", 239)
    run.found(files, radios)
    if dry_run:
        run.would(files, radios)
        run.say("--dry-run: nothing was changed")
        return 0
    if not run.confirmed(files, radios):
        return run.fail("not confirmed: nothing was changed", 238)
    return _open(run, radios)


def _open(run, radios):
    failures, left = run.remove()
    failures += run.unblock(radios)
    failures += run.tell_the_manager()
    try:
        well = run.judge()
    except _Failed as failed:
        return run.fail(f"{failed}; it was changed, so run network reopen again", 239)
    if not well and not failures:
        failures.append("some of it is still closed (NOT OK above)")
    if failures or left:
        parts = [*failures, *left]
        return run.fail(f"it went part way: {'; '.join(parts)}{': run network reopen again' if failures else ''}", 239)
    try:
        run.write_window()
    except _Failed as failed:
        return run.fail(f"{failed}; the network is open, but the window's record was not written: run network reopen again", 239)
    run.say(RESTART)
    return 0
