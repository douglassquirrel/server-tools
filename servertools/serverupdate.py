"""server-setup update: the deliberate update of a server: the hold let go, the package lists fetched and a full
upgrade made, the next kernel's NVIDIA module matched to the driver, the hold put back, a reboot, and the server read
again. Only with the card idle and Squirrel's OK in a dialog. PLAN.md, "server-setup", "Phase 2", 2c, says what it
does.
"""
import re
import subprocess
import sys
import time

from servertools import serverdriver, serverhold, serverplace, servers

TIME_LIMIT = 120
UPGRADE_TIME_LIMIT = 1800
UPGRADE_FAILED = 215
NAMED = 5          # packages that a line names, before it counts them
POLL = 15
BACK_WITHIN = 600
BOOT_READ = "cat /proc/sys/kernel/random/boot_id"
UPGRADE = ("DEBIAN_FRONTEND=noninteractive apt-get update -q -o APT::Update::Error-Mode=any && DEBIAN_FRONTEND=noninteractive apt-get -y -q "
           "-o Dpkg::Options::=--force-confold dist-upgrade")
REBOOT = "nohup sh -c 'sleep 2; systemctl reboot' >/dev/null 2>&1 &\n"
PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")
NO_RECORD = "dpkg's record cannot be read"
# Each package that is neither installed nor taken away, or must be installed again: what an upgrade that failed or was cut off leaves. apt simulates with these packages there and may name no change.
UNWHOLE_READ = (f"echo @@unwhole@@; all=$(dpkg-query -W -f='${{db:Status-Abbrev}} ${{Package}}\\n' 2>/dev/null) || all=\"?? {NO_RECORD}\"; "
                "printf '%s\\n' \"$all\" | grep -v '^.[icn]  '; ")

READ = ("echo \"@@boot@@ $(cat /proc/sys/kernel/random/boot_id)\"; echo \"@@kernel_now@@ $(uname -r)\"; "
        + UNWHOLE_READ +
        "echo @@sim@@; sim=$(apt-get -s -q dist-upgrade 2>&1) || { printf '%s\\n' \"$sim\" | tail -n 1 >&2; exit 1; }; printf '%s\\n' \"$sim\" | grep -E '^(Inst|Remv) '; "
        "echo @@heldnew@@; for p in $(apt-mark showhold); do echo \"$p $(dpkg-query -W -f='${Version}' \"$p\" "
        "2>/dev/null) $(apt-cache policy \"$p\" 2>/dev/null | sed -n 's/^ *Candidate: //p')\"; done; "
        "k=$(readlink /boot/vmlinuz 2>/dev/null | sed 's|.*vmlinuz-||'); "
        "echo \"@@nextmodule@@ $(modinfo -k \"$k\" -F version nvidia 2>/dev/null | head -1)\"; "
        "echo \"@@driverversion@@ $(dpkg-query -W -f='${db:Status-Abbrev} ${Version}\\n' 'nvidia-headless-no-dkms-*' "
        "'nvidia-driver-*' 2>/dev/null | grep '^.i' | head -1 | sed 's/^[^ ]* *//; s/-.*//')\"; "
        + serverdriver.READ)


def read_update(text):
    """Read the server's answer into facts."""
    parts = {"boot": "", "kernel_now": "", "changes": [], "held_newer": [], "next_module": "", "driver_version": "", "unwhole": [], "anew": []}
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
            current = "unwhole"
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
        elif current == "unwhole" and " " in line:
            package = line.partition(" ")[2].strip()
            parts["unwhole"].append(package)
            if line[1] == "H" or line[2] == "R":          # half installed, or marked to be installed again: dpkg --configure passes them over
                parts["anew"].append(package)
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
            print(f"server-setup: {name}: update: {unwhole_words(left, refused_by_apt(done.stderr))}", file=sys.stderr)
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
    return not u_facts["changes"] and not u_facts["held_newer"] and h_facts["next"] == u_facts["kernel_now"]


def not_whole(names):
    """That these packages are not set up whole, and what that comes from, in words."""
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    return f"{len(names)} {'package is' if len(names) == 1 else 'packages are'} not set up whole ({', '.join(names[:NAMED])}{more}): an upgrade before this one failed or was cut off"


def refused_by_apt(err):
    """How unwhole_words begins where apt itself refuses. Its own advice is not given: it fetches from the network."""
    return f"apt cannot say what an update would change ({serverplace.last_line(err)}), and"


def unwhole_words(facts, begins="nothing to update, but", source=""):
    """What is said where packages are not set up whole and no update can be made, with the way on. source: where a package that dpkg cannot set up is to be installed from, and how."""
    anew = f"first install {', '.join(facts['anew'])} anew{source or ' (sudo apt-get install --reinstall)'}, then " if facts["anew"] else ""
    return f"{begins} {not_whole(facts['unwhole'])}. Do not restart this machine: {anew}sudo dpkg --configure -a, then run this update again"


def _check_nothing_to_do(name, u_facts, h_facts):
    """The exit code where there is nothing to update, said; else None."""
    if not nothing_to_do(u_facts, h_facts):
        return None
    if u_facts["unwhole"]:
        print(f"server-setup: {name}: update: {unwhole_words(u_facts)}", file=sys.stderr)
        return UPGRADE_FAILED
    print(f"server-setup: {name}: update: nothing to update, and the server runs its newest kernel: nothing was changed")
    return 0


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


def _ask_ok(name, u_facts):
    c_count = len(u_facts["changes"]) + len(u_facts["held_newer"])
    words = f"Update {name}? {c_count} packages change, the hold is let go and put back, and the server reboots."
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


def _run_upgrade(settings, server, name, script):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    done = servers.run_ssh(argv, UPGRADE_TIME_LIMIT, input=script)
    if done is None or done.returncode == 255:
        print(f"server-setup: {name}: update: the server stopped answering during the update: the hold may be off; "
              "see server-setup hold status", file=sys.stderr)
        return None, 203
    if done.returncode != 0:
        words = _put_back(settings, server, name)
        last_line = ""
        for line in done.stderr.splitlines():
            if line.strip():
                last_line = line.strip()
        if not last_line:
            last_line = "it said nothing"
        tail = "the hold was put back as said above" if words == "the hold was put back" else words
        print(f"server-setup: {name}: update: the upgrade failed on the server (exit {done.returncode}): {last_line}; "
              f"{tail}", file=sys.stderr)
        return None, 215
    return done, 0


def _check_next_kernel(name, u_facts, h_facts, settings, server):
    next_k = h_facts["next"]
    ver = u_facts["driver_version"]
    mod = u_facts["next_module"]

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
          f"as the driver: not rebooted; {words}", file=sys.stderr)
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
    servers.run_ssh(argv, TIME_LIMIT, input=REBOOT)          # however it ends: the server may go down before it has answered
    print(f"server-setup: {name}: update: rebooting {name} (boot {boot_id})")
    print(f"server-setup: {name}: update: waiting for {name} to come back (at most 10 minutes)")
    
    start = clock()
    while True:
        sleep(POLL)
        if _boot_now(settings, server) not in ("", boot_id):
            return True
        if clock() - start >= BACK_WITHIN:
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
    if not _check_card(name, d_facts):
        return 212
    nothing = _check_nothing_to_do(name, u_facts, h_facts)
    if nothing is not None:
        return nothing
    if dry_run:
        _say_dry_run(name, u_facts)
        return 0
    ok, reason = _ask_ok(name, u_facts)
    if not ok:
        print(f"server-setup: {name}: not approved: {reason}; nothing was changed", file=sys.stderr)
        return 213
    return None


def _step_upgrade(settings, server, name, h_facts):
    script = _build_upgrade_script(h_facts)
    _, code = _run_upgrade(settings, server, name, script)
    if code == 0:
        print(f"server-setup: {name}: update: upgraded")
    return code


def _step_read_again(settings, server, name):
    u_facts2, _d_facts2, h_facts2, code2 = _get_facts(settings, server, name, quiet=True)
    if code2 not in (0, 203):          # 203: no answer; else _get_facts has said what failed there
        print(f"server-setup: {name}: update: the upgrade was made, but it could not be read again, as said above; the hold may be off; see server-setup hold status", file=sys.stderr)
        return None, None, code2
    if code2 != 0:
        print(f"server-setup: {name}: update: the upgrade was made, but the server stopped answering before it could "
              "be read again; the hold may be off; see server-setup hold status", file=sys.stderr)
        return None, None, 203
    return u_facts2, h_facts2, 0


def _step_match(settings, server, name, u_facts2, h_facts2):
    if not _check_next_kernel(name, u_facts2, h_facts2, settings, server):
        return 216
    code_hold = serverhold.hold(settings, server, name, "on")
    if code_hold != 0:
        return code_hold
    return None


def _step_reboot(settings, server, name, u_facts, clock, sleep):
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
    res = _step_check(settings, server, name, u_facts, d_facts, h_facts, dry_run)
    if res is not None:
        return res
    code = _step_upgrade(settings, server, name, h_facts)
    if code != 0:
        return code
    try:
        return _after_upgrade(settings, server, name, u_facts, clock, sleep)
    except servers.SshNotStarted as failed:
        print(f"server-setup: {name}: update: the upgrade was made, but {failed}: the update is not finished; put the hold back with server-setup "
              "hold on, then run server-setup update again if the server has not restarted since", file=sys.stderr)
        return 203


def _after_upgrade(settings, server, name, u_facts, clock, sleep):
    """The steps after the upgrade, each only once the one before it went well; the exit code."""
    u_facts2, h_facts2, code = _step_read_again(settings, server, name)
    if code != 0:
        return code
    res = _step_match(settings, server, name, u_facts2, h_facts2)
    if res is not None:
        return res
    res = _step_reboot(settings, server, name, u_facts, clock, sleep)
    if res is not None:
        return res
    return _step_back(settings, server, name, h_facts2["next"], u_facts2["driver_version"])
