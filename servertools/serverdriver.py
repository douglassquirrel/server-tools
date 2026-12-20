"""server-setup driver: list the NVIDIA drivers Ubuntu offers a server, and install one, Ubuntu's own way
(`ubuntu-drivers install --gpgpu`), only with the hold off, the card idle and Squirrel's OK in a dialog. PLAN.md,
"server-setup", "Phase 2", 2b, says what it does.
"""
import re
import shlex
import subprocess
import sys

from servertools import serverhold, serverplace, servers

TIME_LIMIT = 120
INSTALL_TIME_LIMIT = 1800
DIALOG = ['on run argv',
          ('display dialog (item 1 of argv) buttons {"Cancel", (item 2 of argv)} default button "Cancel" '
           'cancel button "Cancel" with icon caution giving up after 300'),
          'end run']
READ = (serverplace.LAYER_READ + "; echo \"@@tool@@ $(command -v ubuntu-drivers >/dev/null 2>&1 && echo yes || echo no)\"; "
        "ubuntu-drivers list --gpgpu 2>/dev/null; "
        "echo \"@@running@@ $(grep -o '[0-9]\\+\\.[0-9]\\+\\.[0-9]\\+' /proc/driver/nvidia/version 2>/dev/null "
        "| head -1)\"; echo @@installed@@; dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' "
        "'nvidia-headless-no-dkms-*' 'nvidia-driver-*' 2>/dev/null; "
        "echo @@card@@; nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null; "
        + serverhold.READ)

PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")


def read_drivers(text):
    """Read the server's answer into facts."""
    parts = {"tool": False, "offered": [], "running": "", "installed": [], "card": []}
    current = None
    for line in text.splitlines():
        if line.startswith("@@next@@"):
            break
        elif line.startswith("@@tool@@"):
            parts["tool"] = line.strip().endswith("yes")
            current = "offered"
        elif line.startswith("@@running@@"):
            parts["running"] = line[len("@@running@@"):].strip()
            current = None
        elif line.startswith("@@installed@@"):
            current = "installed"
        elif line.startswith("@@card@@"):
            current = "card"
        elif current == "offered":
            _parse_offered(parts, line)
        elif current == "installed":
            _parse_installed(parts, line)
        elif current == "card":
            s = line.strip()
            if s:
                parts["card"].append(s)
    return parts


def _parse_offered(parts, line):
    if not line.strip():
        return
    name_part = line.split(",")[0].strip()
    if PKG_NAME.fullmatch(name_part):
        if ", (kernel modules provided by " in line:
            modules = line.split(", (kernel modules provided by ")[1].rstrip(")")
            parts["offered"].append((name_part, modules))
        else:
            parts["offered"].append((name_part, ""))


def _parse_installed(parts, line):
    words = line.split()
    if len(words) == 2 and PKG_NAME.fullmatch(words[0]) and len(words[1]) > 1 and words[1][1] == 'i':
        parts["installed"].append(words[0])


def driver_facts(name):
    """Facts about a driver from its name."""
    suffix = name.removeprefix("nvidia-driver-")
    branch_match = re.search(r"\d+", suffix)
    branch = branch_match.group(0) if branch_match else ""
    is_open = suffix.endswith("-open")
    utils_suffix = "-server" if "-server" in suffix else ""
    utils = f"nvidia-utils-{branch}{utils_suffix}"
    return {"suffix": suffix, "branch": branch, "open": is_open, "utils": utils}


def driver_state(facts, name):
    """State string for a driver."""
    facts_d = driver_facts(name)
    suffix = facts_d["suffix"]
    pkg_driver = f"nvidia-driver-{suffix}"
    pkg_headless = f"nvidia-headless-no-dkms-{suffix}"
    installed_set = set(facts["installed"])
    if pkg_driver not in installed_set and pkg_headless not in installed_set:
        return ""
    running = facts["running"]
    branch = facts_d["branch"]
    if branch and running.startswith(branch + "."):
        return f"installed, running {running}"
    return "installed"


def choose(facts, wanted):
    """Choose a driver to install."""
    offered_names = [o[0] for o in facts["offered"]]
    if wanted:
        if wanted not in offered_names:
            return (None, f"{wanted} is not offered here: server-setup driver list says what is")
        d_facts = driver_facts(wanted)
        if not d_facts["open"]:
            return (None, f"{wanted} is not an open driver: the card needs the open kernel module")
        return (wanted, "named with --driver")

    for name in offered_names:
        d_facts = driver_facts(name)
        if d_facts["open"] and driver_state(facts, name):
            return (name, "installed already")

    candidates = []
    for name in offered_names:
        d_facts = driver_facts(name)
        if d_facts["suffix"].endswith("-server-open"):
            try:
                branch_num = int(d_facts["branch"])
                candidates.append((branch_num, name))
            except ValueError:
                pass
    if candidates:
        candidates.sort(reverse=True)
        return (candidates[0][1], "the newest -server-open offered")
    return (None, "no -server-open driver is offered: name one with --driver")


def install_script(suffix, utils):
    """The shell script for the install."""
    quoted_nvidia = shlex.quote(f"nvidia:{suffix}")
    quoted_utils = shlex.quote(utils)
    return (f"ubuntu-drivers install --gpgpu {quoted_nvidia} && DEBIAN_FRONTEND=noninteractive apt-get install -y "
            f"{quoted_utils}\n")


def _run_read(settings, server, name):
    """Run the read command; returns stdout or raises Refused-like logic via tuple."""
    argv = servers.ssh_argv(settings, server, READ)
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIME_LIMIT, text=True,
                              check=False)
    except subprocess.TimeoutExpired:
        print(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.",
              file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable from "
               "here; nothing was read.")
        print(msg, file=sys.stderr)
        return None, 203
    return done.stdout, 0


def _read_facts(settings, server, name, action):
    out, code = _run_read(settings, server, name)
    if code != 0:
        return None, None, code
    if action == "install" and serverplace.refused_under_layer(name, "driver install", out):
        return None, None, 244
    facts = read_drivers(out)
    hold_facts = serverhold.read_hold(out)
    if not facts["tool"]:
        print(f"server-setup: {name}: ubuntu-drivers is not on the server (Ubuntu's package ubuntu-drivers-common): "
              "nothing was changed", file=sys.stderr)
        return None, None, 211
    return facts, hold_facts, 0


def _do_list(name, facts):
    if not facts["offered"]:
        print(f"server-setup: {name}: no driver is offered (ubuntu-drivers list --gpgpu gives none)")
    else:
        for driver_name, modules in facts["offered"]:
            state = driver_state(facts, driver_name)
            if state:
                suffix = f": {state}"
            else:
                d_facts = driver_facts(driver_name)
                if not d_facts["open"]:
                    suffix = ": not open"
                else:
                    suffix = ""
            print(f"server-setup: {name}: driver: {driver_name} (modules {modules}){suffix}")
    
    chosen, why = choose(facts, None)
    if chosen:
        print(f"server-setup: {name}: driver install would choose {chosen} ({why})")
    else:
        print(f"server-setup: {name}: driver install would choose none: {why}")
    return 0


def _ask_ok(name, driver_name):
    words = (f"Install the NVIDIA driver {driver_name} on {name}? The card changes to it at the next reboot.")
    try:
        done = subprocess.run(["osascript", "-e", DIALOG[0], "-e", DIALOG[1], "-e", DIALOG[2], "--", words, "Install"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError as e:
        return False, f"the dialog could not be shown ({e})"
    
    stdout = done.stdout.strip()
    stderr = done.stderr.strip()
    
    if done.returncode == 0:
        if stdout == "button returned:Install, gave up:false":
            return True, ""
        if "gave up:true" in stdout:
            return False, "nobody answered the dialog in 5 minutes"
        return False, "the dialog's answer was not Install"
    
    if "(-128)" in stderr:
        return False, "the dialog was cancelled"
    return False, f"the dialog could not be shown ({stderr})"


def _run_install(settings, server, name, script):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    try:
        done = subprocess.run(argv, input=script, capture_output=True, timeout=INSTALL_TIME_LIMIT, text=True,
                              check=False)
    except subprocess.TimeoutExpired:
        print(f"server-setup: {name}: driver install: the server stopped answering during the install: it may or may "
              "not have been made; see server-setup driver list", file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        print(f"server-setup: {name}: driver install: the server stopped answering during the install: it may or may "
              "not have been made; see server-setup driver list", file=sys.stderr)
        return None, 203
    if done.returncode != 0:
        last_line = ""
        for line in done.stderr.splitlines():
            if line.strip():
                last_line = line.strip()
        if not last_line:
            last_line = "it said nothing"
        print(f"server-setup: {name}: driver install: the install failed on the server (exit {done.returncode}): "
              f"{last_line}", file=sys.stderr)
        return None, 214
    return done, 0


def _read_again(settings, server, name):
    argv = servers.ssh_argv(settings, server, READ)
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIME_LIMIT, text=True,
                              check=False)
    except subprocess.TimeoutExpired:
        print(f"server-setup: {name}: driver install: the install was made, but the server stopped answering before "
              "it could be read again; see server-setup driver list", file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        print(f"server-setup: {name}: driver install: the install was made, but the server stopped answering before "
              "it could be read again; see server-setup driver list", file=sys.stderr)
        return None, 203
    return read_drivers(done.stdout), 0


def _check_preconditions(name, facts, hold_facts, wanted):
    """Check choice, state, hold and card. Returns (chosen, exit_code)."""
    chosen, why = choose(facts, wanted)
    if not chosen:
        print(f"server-setup: {name}: {why}", file=sys.stderr)
        return None, 210
    if driver_state(facts, chosen):
        print(f"server-setup: {name}: driver install: {chosen} is installed already: nothing was installed")
        return None, 0
    if hold_facts["file"] is not None or any(n in hold_facts["held"] for n in serverhold.hold_set(hold_facts)):
        print(f"server-setup: {name}: the hold is on: run server-setup hold off first, and hold on after; nothing "
              "was installed", file=sys.stderr)
        return None, 209
    if facts["card"]:
        count = len(facts["card"])
        print(f"server-setup: {name}: the card is in use ({count} processes): nothing was installed", file=sys.stderr)
        return None, 212
    return chosen, 0


def _say_dry_run(name, chosen, d_facts):
    """Print what a dry run would do."""
    utils = d_facts["utils"]
    suffix = d_facts["suffix"]
    print(f"server-setup: {name}: driver install: would install {chosen} and {utils} (ubuntu-drivers install "
          f"--gpgpu nvidia:{suffix}, then apt-get install -y {utils})")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _finish_install(settings, server, name, chosen, utils):
    """Read again after install and report."""
    facts2, code2 = _read_again(settings, server, name)
    if code2 != 0:
        return code2
    if driver_state(facts2, chosen):
        print(f"server-setup: {name}: driver install: installed {chosen} and {utils}")
        print(f"server-setup: {name}: driver install: reboot for the new driver, then server-setup check, then "
              "server-setup hold on")
        return 0
    print(f"server-setup: {name}: driver install: the install ran, but {chosen} is not installed: see server-setup "
          "driver list", file=sys.stderr)
    return 214


def _do_install(settings, server, name, facts, hold_facts, wanted, dry_run):
    """Run driver install checks and action."""
    chosen, code = _check_preconditions(name, facts, hold_facts, wanted)
    if chosen is None:
        return code
    d_facts = driver_facts(chosen)
    if dry_run:
        _say_dry_run(name, chosen, d_facts)
        return 0
    ok, reason = _ask_ok(name, chosen)
    if not ok:
        print(f"server-setup: {name}: not approved: {reason}; nothing was installed", file=sys.stderr)
        return 213
    script = install_script(d_facts["suffix"], d_facts["utils"])
    _, code = _run_install(settings, server, name, script)
    if code != 0:
        return code
    return _finish_install(settings, server, name, chosen, d_facts["utils"])


def driver(settings, server, name, action, wanted=None, dry_run=False):
    """Run driver list or install on the server; returns the exit code."""
    facts, hold_facts, code = _read_facts(settings, server, name, action)
    if code != 0:
        return code

    if action == "list":
        return _do_list(name, facts)
    elif action == "install":
        return _do_install(settings, server, name, facts, hold_facts, wanted, dry_run)
    return 2
