"""server-setup update: the deliberate update of a server: the hold let go, the package lists fetched and a full
upgrade made, the next kernel's NVIDIA module matched to the driver, the hold put back, a reboot, and the server read
again. Only with the card idle and Squirrel's OK in a dialog. PLAN.md, "server-setup", "Phase 2", 2c, says what it
does.
"""
import contextlib
import re
import subprocess
import sys
import threading
import time

from servertools import (
    serverdriver,
    serverhold,
    serverplace,
    servers,
    serverunwhole,
    serverwork,
    typed,
)

TIME_LIMIT = 120
SAY_AGAIN = 300          # seconds between two lines that say that the upgrade still runs
WORK_GOES_ON = 212
UPGRADE_FAILED = 215
NOT_AS_ASKED = 207
NOT_THE_DRIVERS = 216
AGAIN = "run this update again"
POLL = 15
BACK_WITHIN = 600
BOOT_READ = "cat /proc/sys/kernel/random/boot_id"
UPGRADE = ("DEBIAN_FRONTEND=noninteractive apt-get update -q -o APT::Update::Error-Mode=any && DEBIAN_FRONTEND=noninteractive apt-get -y -q "
           "-o Dpkg::Options::=--force-confold dist-upgrade")
REBOOT = "nohup sh -c 'sleep 2; systemctl reboot' >/dev/null 2>&1 &\n"
PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")

READ = ("echo \"@@boot@@ $(cat /proc/sys/kernel/random/boot_id)\"; echo \"@@kernel_now@@ $(uname -r)\"; "
        + serverunwhole.READ +
        "echo @@sim@@; sim=$(apt-get -s -q dist-upgrade 2>&1) || { printf '%s\\n' \"$sim\" | tail -n 1 >&2; exit 1; }; printf '%s\\n' \"$sim\" | grep -E '^(Inst|Remv) '; "
        "echo @@heldnew@@; for p in $(apt-mark showhold); do echo \"$p $(dpkg-query -W -f='${Version}' \"$p\" "
        "2>/dev/null) $(apt-cache policy \"$p\" 2>/dev/null | sed -n 's/^ *Candidate: //p')\"; done; "
        + serverunwhole.NEXT_READ + serverdriver.REST)


def read_update(text):
    """Read the server's answer into facts."""
    parts = {"boot": "", "kernel_now": "", "changes": [], "held_newer": [], "next_module": "", "driver_version": "", "half_image": serverunwhole.says_half_image(text), **serverunwhole.read(text)}
    current = None
    for line in text.splitlines():
        if line.startswith("@@tool@@"):
            break
        elif line.startswith("@@boot@@"):
            parts["boot"] = line[len("@@boot@@"):].strip()
            current = None
        elif line.startswith("@@kernel_now@@"):
            parts["kernel_now"] = line[len("@@kernel_now@@"):].strip()
            current = None
        elif line.startswith("@@sim@@"):
            current = "sim"
        elif line.startswith("@@heldnew@@"):
            current = "heldnew"
        elif line.startswith("@@unwhole@@"):
            current = None
        elif line.startswith("@@nextmodule@@"):
            parts["next_module"] = line[len("@@nextmodule@@"):].strip()
            current = None
        elif line.startswith("@@driverversion@@"):
            parts["driver_version"] = line[len("@@driverversion@@"):].strip()
            current = None
        elif current == "sim":
            _parse_change(parts, line)
        elif current == "heldnew":
            _parse_held_newer(parts, line)
    return parts


def _parse_change(parts, line):
    words = line.split()
    if not words or words[0] not in ("Inst", "Remv"):
        return
    if len(words) < 2:
        return
    action, name = words[0], words[1]
    if not PKG_NAME.fullmatch(name):
        return
    rest = words[2:]
    if action == "Inst":
        old, new = _extract_inst(rest)
        if new is None:
            return
        parts["changes"].append(("Inst", name, old, new))
    else:
        old = _extract_remv(rest)
        parts["changes"].append(("Remv", name, old, ""))


def _extract_inst(rest):
    old = ""
    new = None
    i = 0
    while i < len(rest):
        w = rest[i]
        if w.startswith("[") and w.endswith("]"):
            old = w[1:-1]
            i += 1
        elif w.startswith("("):
            inner = w[1:]
            if not inner:
                return old, None
            new = inner.split()[0]
            break
        else:
            i += 1
    return old, new


def _extract_remv(rest):
    for w in rest:
        if w.startswith("[") and w.endswith("]"):
            return w[1:-1]
    return ""


def _parse_held_newer(parts, line):
    words = line.split()
    if len(words) != 3:
        return
    name, inst, cand = words
    if not PKG_NAME.fullmatch(name):
        return
    if cand == "(none)" or cand == inst:
        return
    parts["held_newer"].append((name, inst, cand))


def _run_read(settings, server, name, quiet=False):
    argv = servers.ssh_argv(settings, server, READ)
    done = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    if done is None:
        if not quiet:
            print(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.",
                  file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        if not quiet:
            msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable from "
                   "here; nothing was read.")
            print(msg, file=sys.stderr)
        return None, 203
    if done.returncode != 0:          # it always ends with 0 when it ran: nothing said is not nothing to update
        left = read_update(done.stdout)
        if left["unwhole"]:
            print(f"server-setup: {name}: update: {serverunwhole.words(left, serverunwhole.refused_by_apt(done.stderr))}", file=sys.stderr)
            return None, UPGRADE_FAILED
        print(f"server-setup: {name}: update: the read failed on the server (exit {done.returncode}): {serverplace.last_line(done.stderr)}; "
              "what it had read is not used", file=sys.stderr)
        return None, 220
    return done.stdout, 0


def _get_facts(settings, server, name, quiet=False):
    out, code = _run_read(settings, server, name, quiet)
    if code != 0:
        return None, None, None, code
    if serverplace.refused_under_layer(name, "update", out):
        return None, None, None, 244
    u_facts = read_update(out)
    d_facts = serverdriver.read_drivers(out)
    h_facts = serverhold.read_hold(out)
    return u_facts, d_facts, h_facts, 0


def _check_card(name, d_facts):
    if d_facts["card"]:
        count = len(d_facts["card"])
        print(f"server-setup: {name}: the card is in use ({count} processes): nothing was changed", file=sys.stderr)
        return False
    return True


def nothing_to_do(u_facts, h_facts):
    """Whether apt has nothing to change, and no newer kernel waits for a restart. With packages that are not set up whole that kernel is not waited for: the same upgrade would fail in the same way again."""
    return not u_facts["changes"] and not u_facts["held_newer"] and (bool(u_facts["unwhole"]) or h_facts["next"] == u_facts["kernel_now"])


class Telling:
    """What both updates, the one over ssh and the one at the machine (serverupdatehere), say and do alike. Each brings `unwhole` and `hold_on`."""

    def __init__(self, place):
        self.place = place

    def say(self, line):
        self.place.say(f"update: {line}")

    def fail(self, line, code):
        return self.place.fail(f"update: {line}", code)

    @contextlib.contextmanager
    def saying_that_it_runs(self, every, ask):
        """While the block runs, a line every so many seconds: nobody sees what apt does. ask: what whoever reads it is not to do."""
        ended, began = threading.Event(), time.monotonic()

        def say():
            while not ended.wait(every):
                self.say(f"the upgrade still runs, {(time.monotonic() - began) // 60:.0f} minutes by now: {ask}")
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
        whole = serverhold.is_whole(hold)
        driver, module = facts["driver_version"], facts["next_module"]
        wrong = facts["unwhole"] or facts["half_image"] or (driver and module != driver)
        if wrong:
            state = "is on" if whole else "is NOT complete" if dry_run else "was put back" if self.hold_on(hold) else "is NOT complete"
        if facts["unwhole"]:
            return self.fail(f"{self.unwhole(facts)}; the hold {state}", UPGRADE_FAILED)
        if facts["half_image"]:
            return self.over_a_half_image("nothing to update", state)
        if wrong:
            return self.fail(f"nothing to update, but the kernel booted next, {hold['next']}, has the NVIDIA module {module or 'none'}, not {driver} as the "
                             f"driver: do not restart this machine; the hold {state}", NOT_THE_DRIVERS)
        if whole:
            self.say(f"{nothing}: nothing was changed")
            return 0
        if dry_run:
            self.say(f"{nothing}; the hold is not complete, and would be put back")
            self.place.say("--dry-run: nothing was changed")
            return 0
        self.say(f"{nothing}; the hold was not complete, and is put back")
        return 0 if self.hold_on(hold) else self.fail(f"the hold is not complete, as said above: {AGAIN}", NOT_AS_ASKED)

    def say_to_finish(self, facts, hold, machine):
        """First of all, whatever refusal comes after it: packages that an update before this one left not whole. Not where nothing else is to be done: nothing_new says it then, with the way on."""
        if not facts["unwhole"] or nothing_to_do(facts, hold):
            return
        self.say(f"{serverunwhole.not_whole(facts['unwhole'])}, and this one is to finish it: do not restart {machine} before it has")

    def over_a_half_image(self, begins, state):
        """Said in place of a restart where the boot images may be half made; the exit code. state: how the hold is."""
        wrong, mend = serverunwhole.half_image(typed.line if self.place.here else typed.there)
        return self.fail(f"{begins}, but {wrong}: {mend}: do not restart this machine before that; the hold {state}", NOT_THE_DRIVERS)

    def left_unwhole(self, facts, hold):
        """After the upgrade: packages that it left not whole; the exit code, the hold put back."""
        state = "was put back" if self.hold_on(hold) else "is NOT complete"
        return self.fail(f"{self.unwhole(facts, 'upgraded, but', after='')}; the hold {state}", UPGRADE_FAILED)


class _OverSsh(Telling):
    """An update from the Mac."""

    def __init__(self, settings, server, name):
        super().__init__(serverplace.Place(name, settings, server))

    unwhole = staticmethod(serverunwhole.words)

    def hold_on(self, _hold):
        return serverhold.hold(self.place.settings, self.place.server, self.place.name, "on") == 0


def _cannot_be_told(unknown):
    return f"it cannot be told {' and '.join(unknown)}: a restart would cut it off"


def _say_dry_run(name, u_facts):
    changes = u_facts["changes"]
    k = sum(1 for c in changes if c[0] == "Inst" and not c[2])
    u = sum(1 for c in changes if c[0] == "Inst" and c[2])
    r = sum(1 for c in changes if c[0] == "Remv")
    print(f"server-setup: {name}: update: would change {len(changes)} packages ({k} new, {u} upgraded, {r} removed)")
    for hn in u_facts["held_newer"]:
        print(f"server-setup: {name}: update: held, newer offered: {hn[0]} {hn[1]} -> {hn[2]}")
    print(f"server-setup: {name}: update: then the hold put back, and a reboot (running kernel "
          f"{u_facts['kernel_now']} now)")
    print(f"server-setup: {name}: update: from the package lists as last fetched; the update fetches them first")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _ask_ok(name, u_facts, unknown):
    c_count = len(u_facts["changes"]) + len(u_facts["held_newer"])
    words = f"Update {name}? {c_count} packages change, the hold is let go and put back, and the server reboots."
    words += f" I{_cannot_be_told(unknown)[1:]}." if unknown else ""
    try:
        done = subprocess.run(["osascript", "-e", serverdriver.DIALOG[0], "-e", serverdriver.DIALOG[1], "-e",
                               serverdriver.DIALOG[2], "--", words, "Update"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, check=False)
    except OSError as e:
        return False, f"the dialog could not be shown ({e})"
    
    stdout = done.stdout.strip()
    stderr = done.stderr.strip()
    
    if done.returncode == 0:
        if stdout == "button returned:Update, gave up:false":
            return True, ""
        if "gave up:true" in stdout:
            return False, "nobody answered the dialog in 5 minutes"
        return False, "the dialog's answer was not Update"
    
    if "(-128)" in stderr:
        return False, "the dialog was cancelled"
    return False, f"the dialog could not be shown ({stderr})"


def _build_upgrade_script(h_facts):
    target_set = serverhold.hold_set(h_facts)
    has_held = any(n in h_facts["held"] for n in target_set)
    has_file = h_facts["file"] is not None
    
    if has_held or has_file:
        script = serverhold.change_script("off", target_set, has_file, serverhold.HOLD_FILE).rstrip("\n")
        return f"{script} && {UPGRADE}\n"
    return f"{UPGRADE}\n"


def _put_back(settings, server, name):
    """Put the hold back and say whether it worked."""
    why = ""
    try:
        if serverhold.hold(settings, server, name, "on") == 0:
            return "the hold was put back"
    except servers.SshNotStarted as failed:
        why = f" ({failed})"
    return f"the hold may be off{why}: look with server-setup hold status, and put it back with server-setup hold on"


def _left_after_failure(settings, server):
    """The packages that a failed upgrade left not whole; none where the server does not say."""
    try:
        done = servers.run_ssh(servers.ssh_argv(settings, server, serverunwhole.READ + "true"), TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted:
        done = None
    return serverunwhole.read(done.stdout if done is not None and done.returncode == 0 else "")


def _run_upgrade(settings, server, name, script):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    with _OverSsh(settings, server, name).saying_that_it_runs(SAY_AGAIN, f"do not restart {name}"):
        done = servers.run_ssh(argv, None, input=script)          # past a limit only ssh would be ended here, and apt go on there
    if done.returncode == 255:
        print(f"server-setup: {name}: update: the server stopped answering during the update: apt may still be at work there, and the hold may be off: "
              f"do not restart it: {AGAIN} in a few minutes", file=sys.stderr)
        return None, 203
    if done.returncode != 0:
        words = _put_back(settings, server, name)
        tail = "the hold was put back as said above" if words == "the hold was put back" else words
        failed = f"the upgrade failed on the server (exit {done.returncode}): {serverunwhole.cause(f'{done.stdout}{done.stderr}')}; {tail}"
        left = _left_after_failure(settings, server)
        way_on = serverunwhole.words(left, f"{failed}, and", after="") if left["unwhole"] else f"{failed}. Do not restart it: {AGAIN}"
        print(f"server-setup: {name}: update: {way_on}", file=sys.stderr)
        return None, UPGRADE_FAILED
    return done, 0


def _check_next_kernel(name, before, u_facts, h_facts, settings, server):
    """Whether the kernel booted next has the driver's module; said, with the hold put back where not. before: the driver's version before the upgrade, "" for none."""
    next_k = h_facts["next"]
    ver = u_facts["driver_version"]
    mod = u_facts["next_module"]

    if before and not ver:
        print(f"server-setup: {name}: update: the upgrade took the NVIDIA driver ({before}) away, and put none in its place: not rebooted, and do not restart it; "
              f"{_put_back(settings, server, name)}; see server-setup driver list", file=sys.stderr)
        return False

    if not ver:
        print(f"server-setup: {name}: update: no NVIDIA driver installed: no module to match")
        return True

    if mod == ver:
        print(f"server-setup: {name}: update: the kernel booted next, {next_k}, has the NVIDIA module {ver}, as the "
              "driver")
        return True

    words = _put_back(settings, server, name)
    m_str = mod if mod else "none"
    print(f"server-setup: {name}: update: the kernel booted next, {next_k}, has the NVIDIA module {m_str}, not {ver} "
          f"as the driver: not rebooted, and do not restart it; {words}", file=sys.stderr)
    return False


def _boot_now(settings, server):
    """The id of the boot that the server is in; "" for no answer, whatever kept it back: the wait goes on."""
    try:
        done = servers.run_ssh(servers.ssh_argv(settings, server, BOOT_READ), TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted:
        return ""
    return done.stdout.strip() if done is not None and done.returncode == 0 else ""


def _reboot_and_wait(settings, server, name, boot_id, clock, sleep):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    asked = servers.run_ssh(argv, TIME_LIMIT, input=REBOOT)          # however it ends: the server may go down before it has answered
    print(f"server-setup: {name}: update: rebooting {name} (boot {boot_id})")
    print(f"server-setup: {name}: update: waiting for {name} to come back (at most 10 minutes)")
    
    start = clock()
    while True:
        sleep(POLL)
        boot = _boot_now(settings, server)
        if boot not in ("", boot_id):
            return True
        if clock() - start >= BACK_WITHIN:
            if boot:
                why = f" (exit {asked.returncode}: {serverplace.last_line(asked.stderr)})" if asked and asked.returncode else ""
                print(f"server-setup: {name}: update: {name} was not restarted: 10 minutes after that was asked for{why} it answers, and still runs as it was started before: "
                      "it is upgraded, and the hold is on: restart it yourself, then run server-setup check", file=sys.stderr)
                return False
            print(f"server-setup: {name}: update: {name} did not come back within 10 minutes of the reboot: see "
                  "vmiao-server state, or the server's console", file=sys.stderr)
            return False


def _check_back(name, u_facts, d_facts, h_facts, next_k, ver):
    problems = []
    k = u_facts["kernel_now"]
    r = d_facts["running"]
    
    if k != next_k:
        problems.append(f"the kernel is {k}, not {next_k}")
    
    if ver and r != ver:
        r_str = r if r else "none"
        problems.append(f"the driver running is {r_str}, not {ver}")
    
    target_set = serverhold.hold_set(h_facts)
    expected_file = serverhold.blacklist_text(target_set)
    file_ok = h_facts["file"] is not None and h_facts["file"].splitlines() == expected_file.splitlines()
    held_ok = all(n in h_facts["held"] for n in target_set)
    
    if not (file_ok and held_ok):
        problems.append("the hold is not complete: see server-setup hold status")
        
    return problems


def _step_check(settings, server, name, u_facts, d_facts, h_facts, dry_run):
    """(None, what of the work there cannot be told) where the update may begin; else (the exit code, [])."""
    run = _OverSsh(settings, server, name)
    run.say_to_finish(u_facts, h_facts, name)
    if not _check_card(name, d_facts):
        return WORK_GOES_ON, []
    if nothing_to_do(u_facts, h_facts):
        return run.nothing_new(u_facts, h_facts, dry_run), []
    work, unknown, stop = serverwork.look(settings, server)
    if work:
        return run.fail(f"the server restarts at its end, which would cut off {work}: nothing was changed; wait for its end, or ask whose it is", WORK_GOES_ON), []
    if stop:
        return run.fail(f"{stop}; nothing was changed", WORK_GOES_ON), []
    if dry_run:
        if unknown:
            run.say(_cannot_be_told(unknown))
        _say_dry_run(name, u_facts)
        return 0, []
    ok, reason = _ask_ok(name, u_facts, unknown)
    if not ok:
        print(f"server-setup: {name}: not approved: {reason}; nothing was changed", file=sys.stderr)
        return 213, []
    return None, unknown


def _step_upgrade(settings, server, name, h_facts):
    script = _build_upgrade_script(h_facts)
    _, code = _run_upgrade(settings, server, name, script)
    if code == 0:
        print(f"server-setup: {name}: update: upgraded")
    return code


def _step_read_again(settings, server, name):
    u_facts2, _d_facts2, h_facts2, code2 = _get_facts(settings, server, name, quiet=True)
    if code2 not in (0, 203):          # 203: no answer; else _get_facts has said what failed there
        print(f"server-setup: {name}: update: the upgrade was made, but it could not be read again, as said above; the hold may be off: do not restart it: {AGAIN}", file=sys.stderr)
        return None, None, code2
    if code2 != 0:
        print(f"server-setup: {name}: update: the upgrade was made, but the server stopped answering before it could "
              f"be read again; the hold may be off: do not restart it: {AGAIN}", file=sys.stderr)
        return None, None, 203
    return u_facts2, h_facts2, 0


def _step_match(settings, server, name, before, u_facts2, h_facts2):
    if not _check_next_kernel(name, before, u_facts2, h_facts2, settings, server):
        return NOT_THE_DRIVERS
    if u_facts2["unwhole"]:
        return _OverSsh(settings, server, name).left_unwhole(u_facts2, h_facts2)
    if u_facts2["half_image"]:
        run = _OverSsh(settings, server, name)
        return run.over_a_half_image("upgraded", "was put back" if run.hold_on(h_facts2) else "is NOT complete")
    code_hold = serverhold.hold(settings, server, name, "on")
    if code_hold != 0:
        return _OverSsh(settings, server, name).fail(f"upgraded, but the hold is not complete, as said above, and the server was not restarted: {AGAIN}", code_hold)
    return None


def _step_reboot(settings, server, name, u_facts, unknown, clock, sleep):
    """Restart the server, unless that would cut off work that has begun since the OK, or of which the OK did not say that it cannot be told (unknown: what it said)."""
    work, unknown_now, stop = serverwork.look(settings, server)
    new = [one for one in unknown_now if one not in unknown]
    if work or stop or new:
        why = (f"{stop}; then restart it yourself, and run" if stop and not work else
               f"{f'that would cut off {work}' if work else 'it cannot be told ' + ' and '.join(new)}: restart it yourself once that has ended, then run")
        return _OverSsh(settings, server, name).fail(f"upgraded, and the hold is on, but the server was not restarted: {why} server-setup check", WORK_GOES_ON)
    boot_id = u_facts["boot"]
    if not _reboot_and_wait(settings, server, name, boot_id, clock, sleep):
        return 217
    return None


def _step_back(settings, server, name, next_k, ver):
    u_facts3, d_facts3, h_facts3, code3 = _get_facts(settings, server, name)
    if code3 != 0:
        return 203
    k = u_facts3["kernel_now"]
    r = d_facts3["running"]
    r_str = f"driver {r}" if r else "no NVIDIA driver"
    print(f"server-setup: {name}: update: back: running kernel {k}, {r_str}")
    problems = _check_back(name, u_facts3, d_facts3, h_facts3, next_k, ver)
    if problems:
        joined = "; ".join(problems)
        print(f"server-setup: {name}: update: back, but not as expected: {joined}", file=sys.stderr)
        return 218
    print(f"server-setup: {name}: update: done: the new kernel runs and the hold is on; now run server-setup check")
    return 0


def update(settings, server, name, dry_run=False, clock=time.monotonic, sleep=time.sleep):
    """Run the update on the server; returns the exit code."""
    u_facts, d_facts, h_facts, code = _get_facts(settings, server, name)
    if code != 0:
        return code
    res, unknown = _step_check(settings, server, name, u_facts, d_facts, h_facts, dry_run)
    if res is not None:
        return res
    code = _step_upgrade(settings, server, name, h_facts)
    if code != 0:
        return code
    try:
        return _after_upgrade(settings, server, name, u_facts, unknown, clock, sleep)
    except servers.SshNotStarted as failed:
        print(f"server-setup: {name}: update: the upgrade was made, but {failed}: the update is not finished, and the hold may be off: do not restart it: {AGAIN}", file=sys.stderr)
        return 203


def _after_upgrade(settings, server, name, u_facts, unknown, clock, sleep):
    """The steps after the upgrade, each only once the one before it went well; the exit code."""
    u_facts2, h_facts2, code = _step_read_again(settings, server, name)
    if code != 0:
        return code
    res = _step_match(settings, server, name, u_facts["driver_version"], u_facts2, h_facts2)
    if res is not None:
        return res
    res = _step_reboot(settings, server, name, u_facts, unknown, clock, sleep)
    if res is not None:
        return res
    return _step_back(settings, server, name, h_facts2["next"], u_facts2["driver_version"])
