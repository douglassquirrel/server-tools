"""server-setup network off: the end of a machine's set-up: every radio blocked, every link down, and both kept so at every later start. At
the machine's own keyboard only, since it cuts whatever it is run through. What keeps it closed is written before anything is cut.
PLAN.md, "server-setup network"."""
import contextlib
import os
import subprocess
import sys
from pathlib import Path

from servertools import (
    servernetwork,
    serverplace,
    serverreport,
    serverunwhole,
    stops,
    typed,
)
from servertools.serverplace import Place, last_line

ROOT = Path("/")
REMOTE = {"sshd": "this is a session over ssh, which it would cut",
          "mosh-server": "this is a session over mosh, which it would cut",
          "tmux": "this is inside tmux, which may be reached over ssh: leave it first",
          "screen": "this is inside screen, which may be reached over ssh: leave it first"}
NOTE = "# server-tools' server-setup network off: remove this file to let {} again at the next start.\n"
LINKS_TEXT = (NOTE.format("the links up") + "[Match]\nName=*\nType=!loopback\n\n"
              "[Link]\nActivationPolicy=always-down\nRequiredForOnline=no\n")

IMAGE_TEXT = (NOTE.format("the boot image bring links up") + f'install_items+=" {servernetwork.LINKS_FILE} "\n')


class _Failed(Exception):
    """A step that could not be done: why, in words."""


def ask(words):
    """What is typed at the keyboard; an EOFError where there is none."""
    if not sys.stdin.isatty():
        raise EOFError
    return input(words)


def not_at_the_keyboard():
    """Why this session is not known to be at the machine's own keyboard; None if it is."""
    number = os.getppid()
    while number > 1:
        try:
            text = (ROOT / f"proc/{number}/stat").read_text(encoding="utf-8")
        except OSError:
            return "it cannot be told where this session comes from"
        before, _, after = text.rpartition(")")
        name = before.partition("(")[2].lower()
        for program, why in REMOTE.items():
            if name.startswith(program):
                return why
        number = int(after.split()[1])
    return None


def layered():
    """Whether the system disk is read-only under a layer in memory (server-setup read-only), so that nothing written there is kept."""
    try:
        return serverplace.is_layered(ROOT)
    except OSError:
        return False


def _run(*argv):
    """Run a program, in a session of its own, so that the terminal's Ctrl-C does not reach it; why it failed, or None."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, start_new_session=True)
    except OSError as error:
        return f"{argv[0]}: {error.strerror}"
    return None if done.returncode == 0 else f"{argv[0]}: {serverunwhole.cause(done.stderr)}"


def _write(path, text):
    """Write one of our files, whole or not at all, and on the disk itself before we go on."""
    from servertools.cleanroomsteps import keep_whole  # cleanroomsteps imports this module

    file = ROOT / path.lstrip("/")
    new = file.with_name(f"{file.name}.new")
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        keep_whole(file, text, new)
    except OSError as error:
        with contextlib.suppress(OSError):
            new.unlink()
        raise _Failed(f"{path} cannot be written: {error.strerror}") from None


def window():
    """The set-up window's record as it is; "" if there is none."""
    file = ROOT / servernetwork.WINDOW_FILE.lstrip("/")
    try:
        return file.read_text(encoding="utf-8") if file.exists() else ""
    except OSError as error:
        raise _Failed(f"{servernetwork.WINDOW_FILE} cannot be read: {error.strerror}") from None


def mark_image(what):
    """Note what is in the boot image. A look at our own file alone would call it closed, or free, where the machine went off while the image was made."""
    _write(servernetwork.IMAGE_MARK, f"{what}\n")


def to_its_end(run, work):
    """The work after the word was given, which no stop cuts off: half way neither the network nor the boot image is what our files say. Its exit code."""
    run.place.apart = True
    return stops.unbroken(work, run.fail)


def modules_text(modules):
    """The file that keeps these modules from loading, asked for by name or by another module."""
    return NOTE.format("the radios' modules load") + "".join(f"blacklist {name}\ninstall {name} /bin/false\n" for name in modules)


def no_restart(run, verb):
    """What is added to the words of a run that failed: not to restart, where the boot image may be half made or that cannot be told; "" where it was not touched."""
    try:
        in_work = run.read()["image_in_work"]
    except _Failed:
        in_work = True
    return f"; do NOT restart this machine before network {verb} has run to its end: its boot image may not be whole, and it may not start" if in_work else ""


class _Off:
    """One run of network off on this machine."""

    def __init__(self, place, now):
        self.place, self.now = place, now
        self.manager = False
        self.image = (ROOT / servernetwork.IMAGE_FILE.lstrip("/")).parent.is_dir()

    def say(self, line):
        self.place.say(f"network off: {line}")

    def fail(self, line, code):
        return self.place.fail(f"network off: {line}", code)

    def read(self):
        """The machine's facts; a _Failed if they cannot be read."""
        root = "" if ROOT == Path("/") else str(ROOT)
        code, out, err = self.place.ask(servernetwork.READ, [root])
        facts = servernetwork.read_facts(out) if code == 0 else None
        if facts is None:
            raise _Failed(f"the network cannot be read: {'no answer' if code is None else last_line(err)}")
        return facts

    def found(self, facts):
        links = ", ".join(f"{link['name']} {'up' if link['up'] else 'down'}" + (f" (Wi-Fi, {link['driver']})" if link["wifi"] else "")
                          for link in facts["links"]) or "no links"
        radios = ", ".join(f"{radio['name']} ({radio['type']}) {'blocked' if radio['blocked'] else 'on'}" for radio in facts["radios"])
        self.say(f"found: {links}; {f'radios: {radios}' if radios else 'no radios'}")

    def steps(self, facts, wrote, made, blocked, took):
        """What is done, or would be, in its order."""
        names = ", ".join(link["name"] for link in facts["links"])
        return [f"{wrote} {servernetwork.MODULES_FILE}: {', '.join(_to_keep_from_loading(facts))} kept from loading",
                f"{wrote} {servernetwork.LINKS_FILE}: every link kept down",
                *([f"{wrote} {servernetwork.IMAGE_FILE}, and {made} the boot image anew: no link comes up early in a start"]
                  if self.image else []),
                *([f"{blocked} {_radios(facts)}"] if facts["radios"] else []), *([f"{took} {names}"] if names else [])]

    def confirmed(self, facts):
        names = ", ".join(link["name"] for link in facts["links"]) or "no link"
        try:
            return ask(f"This closes every network of this machine, now and at every later start: {names} and {_radios(facts)}. Only "
                       "someone at this keyboard can undo it. Type off to go on: ").strip() == "off"
        except (EOFError, KeyboardInterrupt):
            return False

    def keep_closed(self, facts):
        """Write what keeps the machine closed at its next start, saying each step as it is done; the steps left for the cut."""
        modules, links, *rest = self.steps(facts, "wrote", "made", "blocked", "took down")
        _write(servernetwork.MODULES_FILE, modules_text(_to_keep_from_loading(facts)))
        self.say(modules)
        _write(servernetwork.LINKS_FILE, LINKS_TEXT)
        self.say(links)
        if self.image:
            self.make_image()
            self.say(rest.pop(0))
        return rest

    def make_image(self):
        """Put LINKS_FILE in the boot image too: dracut's own network file takes an address there, before /etc is read."""
        self.say("making the boot image anew with that file in it: about a minute")
        sys.stdout.flush()
        mark_image(servernetwork.IMAGE_IN_WORK)
        _write(servernetwork.IMAGE_FILE, IMAGE_TEXT)
        failure = _run("update-initramfs", "-u", "-k", "all")
        if failure:
            (ROOT / servernetwork.IMAGE_FILE.lstrip("/")).unlink()
            raise _Failed(f"the boot image cannot be made anew: {failure}")
        os.sync()                         # the image is on the disk before the mark says so
        mark_image(servernetwork.IMAGE_CLOSED)

    def cut(self, facts):
        """Close everything now, going on past a step that fails: the read afterwards judges. The failures, in words."""
        failures = []
        for soft in sorted((ROOT / "sys/class/rfkill").glob("*/soft")):
            try:
                soft.write_text("1\n", encoding="utf-8")
            except OSError as error:
                failures.append(f"{soft}: {error.strerror}")
        self.manager = _run("systemctl", "is-active", "--quiet", "NetworkManager") is None
        failures.append(_run("nmcli", "networking", "off") if self.manager else None)
        failures.append(_run("networkctl", "reload"))
        failures += [_run("ip", "link", "set", "dev", link["name"], "down") for link in facts["links"]]
        return [failure for failure in failures if failure]

    def close_window(self):
        """Write the closing in the set-up window's record."""
        _write(servernetwork.WINDOW_FILE, servernetwork.close_window(window(), self.now))

    def closed_already(self, dry_run):
        """All is closed: write the closing where the record has none, as after a run whose last look still found something open; the exit code."""
        if servernetwork.says_closed(window()):
            self.say("nothing to do: everything is closed already")
            return 0
        found = "everything is closed already; the set-up window's record"
        if dry_run:
            self.say(f"{found} does not say so: would write its closing")
            self.say("--dry-run: nothing was changed")
            return 0
        self.close_window()
        self.say(f"{found} did not say so: its closing is written now")
        return 0

    def judge(self, failures):
        """Read the machine again and say how it is left; the exit code."""
        for failure in failures:
            self.say(f"note: {failure}")
        left = self.read()
        if left["manager"] == servernetwork.MANAGER_WILL_START:
            self.say("note: NetworkManager does not run now, starts with the machine, and would bring links up then: sudo systemctl start NetworkManager, then run network off again")
        checks = servernetwork.closed_checks(left)
        for check in checks:
            self.say(serverreport.line(check))
        words, well = serverreport.total("network off", checks)
        self.say(words)
        if well:
            self.close_window()
        manager = "sudo nmcli networking on; " if self.manager else ""
        files, image = (f" {servernetwork.IMAGE_FILE}", f"sudo update-initramfs -u -k all && sudo rm {servernetwork.IMAGE_MARK} && ") if self.image else ("", "")          # the mark last: it says until then that the image is not whole
        self.say(f"to open it again, at this keyboard: {typed.line('server-setup', 'network', 'reopen', '--here')}; if that will not run, the last resort follows")
        self.say(f"to undo it, at this keyboard: sudo rm {servernetwork.MODULES_FILE} {servernetwork.LINKS_FILE}{files}; {manager}"
                 f"for r in /sys/class/rfkill/*/soft; do echo 0 | sudo tee $r; done; {image}sudo reboot")
        self.say(serverunwhole.restart_line(self.place, "reboot now, so that the Wi-Fi and Bluetooth modules are gone too"))
        return 0 if well else 239


def _to_keep_from_loading(facts):
    """The modules for our file: those of this machine's radios, and those that a run before this one has kept: once they are kept, a driver is no longer loaded, and not found any more."""
    return sorted({*facts["modules"], *facts["kept"]})


def _radios(facts):
    count = len(facts["radios"])
    return f"{count} radio{'' if count == 1 else 's'}"


def network_off(dry_run, now):
    """Close this machine's network; the exit code."""
    run = _Off(Place("here"), now)
    if os.geteuid() != 0:
        return run.fail("it needs root: run it with sudo in front; nothing was changed", 238)
    why = None if dry_run else not_at_the_keyboard()
    if why:
        return run.fail(f"run it at the machine's own keyboard: {why}; nothing was changed", 238)
    if layered():
        return run.fail("the system disk is read-only under a layer in memory, so what keeps the network closed would be gone at the next start: "
                        f"{typed.line('server-setup', 'read-only', 'off', '--here')} first, and restart; nothing was changed", 238)
    try:
        facts = run.read()
    except _Failed as failed:
        return run.fail(f"{failed}; nothing was changed", 238)
    run.found(facts)
    if all(check.verdict == "ok" for check in servernetwork.closed_checks(facts)):
        try:
            return run.closed_already(dry_run)
        except _Failed as failed:
            return run.fail(f"everything is closed, but {failed}: run it again", 239)
    why = serverunwhole.to_mend_before_the_cut(run.place)
    if why:
        run.say(f"note: mend this first, while there is a network: {why}; then run network off again")
    if dry_run:
        for step in run.steps(facts, "would write", "make", "would block", "would take down"):
            run.say(step)
        run.say("--dry-run: nothing was changed")
        return 0
    if not run.confirmed(facts):
        return run.fail("not confirmed: nothing was changed", 238)
    return to_its_end(run, lambda: _close(run, facts))


def _close(run, facts):
    try:
        steps = run.keep_closed(facts)
    except _Failed as failed:
        return run.fail(f"{failed}; the network was not cut{no_restart(run, 'off')}", 239)
    failures = run.cut(facts)
    for step in steps:
        run.say(step)
    try:
        return run.judge(failures)
    except _Failed as failed:
        return run.fail(f"{failed}; the network was cut", 239)
