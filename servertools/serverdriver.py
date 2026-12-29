"""server-setup driver: list the NVIDIA drivers Ubuntu offers a server, and install one, Ubuntu's own way
(`ubuntu-drivers install --gpgpu`), only with the hold off, the card idle and Squirrel's OK in a dialog. PLAN.md,
"server-setup", "Phase 2", 2b, says what it does.

With a folder of packages on the server (`driver install --packages FOLDER`; PLAN.md, "Packages from a drive") the driver comes from that folder
alone: the read asks `ubuntu-drivers list` with the folder as apt's only source, so the driver chosen is one the folder offers; a look at the
folder (serverfromfolder.py) comes before the OK; and the install gives ubuntu-drivers, and the apt-get it starts, that one source.
"""
import re
import shlex
import subprocess
import sys

from servertools import (
    rootsown,
    serverfromfolder,
    serverhold,
    serverplace,
    servers,
    serverunwhole,
    serverwork,
)

TIME_LIMIT = 120
INSTALL_TIME_LIMIT = 1800
INSTALL_FAILED = 214
DIALOG = ['on run argv',
          ('display dialog (item 1 of argv) buttons {"Cancel", (item 2 of argv)} default button "Cancel" '
           'cancel button "Cancel" with icon caution giving up after 300'),
          'end run']
LIST = ('{ said=$(ubuntu-drivers list --gpgpu 2>&1 1>&3); listed=$?; } 3>&1; [ "$listed" = 0 ] || echo "@@listfailed@@ $listed $(printf \'%s\\n\' "$said" | tail -1)"; ')
LISTED = "ubuntu-drivers list --gpgpu 2>&1 1>&3"
REST = (serverplace.LAYER_READ + "; echo \"@@tool@@ $(command -v ubuntu-drivers >/dev/null 2>&1 && echo yes || echo no)\"; "
        + LIST +
        "echo \"@@running@@ $(grep -o '[0-9]\\+\\.[0-9]\\+\\.[0-9]\\+' /proc/driver/nvidia/version 2>/dev/null "
        "| head -1)\"; echo @@installed@@; dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' "
        "'nvidia-headless-no-dkms-*' 'nvidia-driver-*' 'nvidia-utils-*' 'nvidia-dkms-*' 'linux-modules-nvidia-*' 2>/dev/null; "
        "echo @@card@@; nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null; "
        + serverhold.READ)
READ = serverunwhole.READ + REST          # update asks the first part itself, before apt

PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")
HINT = ("it offers a driver only when the folder holds the driver's own package (nvidia-driver-NAME: name it to server-setup packages fetch as "
        "well) and the driver is for this card")


def read_script():
    """The read for a folder of packages (the script's first argument): today's read, after the folder is made apt's one source for
    `ubuntu-drivers list` and for nothing else of the read. When apt cannot read the folder's index it says so in a line of its own, and reads on."""
    with_it = serverfromfolder.WITH
    lines = [*serverfromfolder.config_lines(),
             f'if ! {with_it} {serverfromfolder.INDEX} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; fi',
             READ.replace(LISTED, f"{with_it} {LISTED}")]
    return "\n".join(lines) + "\n"


def read_drivers(text):
    """Read the server's answer into facts. "index" is there only when the read from a folder said that apt could not read its index."""
    parts = {"tool": False, "offered": [], "running": "", "installed": [], "card": []}
    current = None
    for line in text.splitlines():
        if line.startswith("@@next@@"):
            break
        elif line.startswith("@@index@@"):
            parts["index"] = line[len("@@index@@"):].strip()
        elif line.startswith("@@listfailed@@"):
            _parse_list_failed(parts, line)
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


def _parse_list_failed(parts, line):
    """Keep the exit code and last line of a failed driver list."""
    rest = line[len("@@listfailed@@"):].strip()
    if not rest:
        return
    code_str, *words_parts = rest.split(maxsplit=1)
    try:
        code = int(code_str)
    except ValueError:
        return
    words = words_parts[0].strip() if words_parts else ""
    parts["list_failed"] = (code, words)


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


def lacking(facts, name):
    """Of what an install of this driver brings beside it, the packages that are not installed: the kernel's modules package that the list names, and the utilities, which come last."""
    return [package for package in _brought_with(facts, name) if package not in facts["installed"]]


def _brought_with(facts, name):
    modules = dict(facts["offered"]).get(name, "")
    return [*([modules] if PKG_NAME.fullmatch(modules) else []), driver_facts(name)["utils"]]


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
            return (name, "installed already, but not whole" if lacking(facts, name) else "installed already")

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


def install_script(suffix, utils, from_folder=False):
    """The shell script for the install. From a folder of packages (the script's first argument), every program it starts is given the folder as
    apt's only source, the folder's index is read first, and a step that fails ends it."""
    quoted_nvidia = shlex.quote(f"nvidia:{suffix}")
    quoted_utils = shlex.quote(utils)
    install = (f"ubuntu-drivers install --gpgpu {quoted_nvidia} && DEBIAN_FRONTEND=noninteractive apt-get install -y "
               f"{quoted_utils}\n")
    if not from_folder:
        return install
    lines = [*serverfromfolder.config_lines(), f"export {serverfromfolder.WITH}", f"{serverfromfolder.INDEX} >/dev/null && {install}"]
    return "\n".join(lines)


def _run_read(settings, server, name, folder=None):
    """Run the read command; returns stdout or raises Refused-like logic via tuple."""
    if folder:
        argv, sent = servers.ssh_argv(settings, server, servers.remote(["sh", "-s", "--", folder])), {"input": read_script()}
    else:
        argv, sent = servers.ssh_argv(settings, server, READ), {"stdin": subprocess.DEVNULL}
    done = servers.run_ssh(argv, TIME_LIMIT, **sent)
    if done is None:
        print(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.",
              file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable from "
               "here; nothing was read.")
        print(msg, file=sys.stderr)
        return None, 203
    if done.returncode == rootsown.NOT_ROOTS and folder:
        print(f"server-setup: {name}: driver install: {serverplace.last_line(done.stderr)}: {serverfromfolder.NOTHING}", file=sys.stderr)
        return None, serverfromfolder.NOT_LISTED
    if done.returncode != 0:             # the read itself ends with 0 whatever it finds
        print(f"server-setup: {name}: driver: the read failed on the server (exit {done.returncode}): {serverplace.last_line(done.stderr)}: "
              "so it is not known which drivers are offered; nothing was changed", file=sys.stderr)
        return None, 210
    return done.stdout, 0


def _read_facts(settings, server, name, action, folder=None):
    out, code = _run_read(settings, server, name, folder)
    if code != 0:
        return None, None, code
    if action == "install" and serverplace.refused_under_layer(name, "driver install", out):
        return None, None, 244
    facts = {**read_drivers(out), **serverunwhole.read(out)}
    hold_facts = serverhold.read_hold(out)
    if not facts["tool"]:
        print(f"server-setup: {name}: ubuntu-drivers is not on the server (Ubuntu's package ubuntu-drivers-common): "
              "nothing was changed", file=sys.stderr)
        return None, None, 211
    if "list_failed" in facts:
        code, words = facts["list_failed"]
        if not words:
            words = "it said nothing"
        print(f"server-setup: {name}: driver: ubuntu-drivers could not list the drivers on the server (exit {code}): "
              f"{words}: so it is not known which drivers are offered; nothing was changed", file=sys.stderr)
        return None, None, 210
    if folder and "index" in facts:
        print(f"server-setup: {name}: driver install: apt cannot read the index of {folder} on the server ({facts['index']}): "
              f"{serverfromfolder.NOTHING}", file=sys.stderr)
        return None, None, serverfromfolder.NOT_LISTED
    return facts, hold_facts, 0


def _do_list(name, facts):
    if not facts["offered"]:
        print(f"server-setup: {name}: no driver is offered (ubuntu-drivers list --gpgpu gives none)")
    else:
        for driver_name, modules in facts["offered"]:
            state = driver_state(facts, driver_name)
            if state:
                missing = lacking(facts, driver_name)
                suffix = f": {state}{', but not ' + ' and '.join(missing) if missing else ''}"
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


def _ask_ok(name, driver_name, folder=None):
    alone = f", from {folder} on the server alone" if folder else ""
    words = (f"Install the NVIDIA driver {driver_name} on {name}{alone}? The card changes to it at the next reboot.")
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


def _run_install(settings, server, name, script, folder=None):
    cmd = servers.remote(["sh", "-s", "--", folder]) if folder else "sh -s"
    argv = servers.ssh_argv(settings, server, cmd if server["user"] == "root" else f"sudo -n {cmd}")
    done = servers.run_ssh(argv, INSTALL_TIME_LIMIT, input=script)
    if done is None or done.returncode == 255:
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
        return None, INSTALL_FAILED
    return done, 0


def _read_again(settings, server, name):
    argv = servers.ssh_argv(settings, server, READ)
    try:
        done = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted as failed:
        print(f"server-setup: {name}: driver install: the install was made, but {failed}, so it could not be read again; see server-setup "
              "driver list", file=sys.stderr)
        return None, 203
    if done is None or done.returncode == 255:
        print(f"server-setup: {name}: driver install: the install was made, but the server stopped answering before "
              "it could be read again; see server-setup driver list", file=sys.stderr)
        return None, 203
    if done.returncode != 0:          # the read itself ends with 0 whatever it finds
        print(f"server-setup: {name}: driver install: the install was made, but the read after it failed on the server (exit {done.returncode}): {serverplace.last_line(done.stderr)}; see server-setup driver list", file=sys.stderr)
        return None, 210
    return {**read_drivers(done.stdout), **serverunwhole.read(done.stdout)}, 0


def _why_from_folder(folder, facts, wanted, why):
    """Why no driver was chosen, when the drivers offered are the folder's: a folder that offers none, or not the one named, lacks its package."""
    offered = [driver_name for driver_name, _ in facts["offered"]]
    if offered and (not wanted or wanted in offered):
        return why
    offers = f"{', '.join(offered)}, not {wanted}" if offered else "no driver"
    return f"driver install: from {folder} on the server ubuntu-drivers offers {offers}: {HINT}; {serverfromfolder.NOTHING}"


def _look_names(facts, chosen, d_facts):
    """The packages the install brings, which the folder must hold: what `ubuntu-drivers install --gpgpu` hands apt-get (the driver without its
    desktop parts, and the kernel's modules package the list names, if it names one) and the utilities."""
    return [f"nvidia-headless-no-dkms-{d_facts['suffix']}", *_brought_with(facts, chosen)]


def _check_preconditions(name, facts, hold_facts, wanted, folder=None):
    """Check that the packages there are whole, choice, state, hold and card. Returns (chosen, exit_code)."""
    if facts["unwhole"]:
        print(f"server-setup: {name}: driver install: {serverunwhole.words_for('driver install', facts, folder=folder)}", file=sys.stderr)
        return None, INSTALL_FAILED
    chosen, why = choose(facts, wanted)
    if not chosen:
        print(f"server-setup: {name}: {_why_from_folder(folder, facts, wanted, why) if folder else why}", file=sys.stderr)
        return None, 210
    if driver_state(facts, chosen):
        missing = lacking(facts, chosen)
        if not missing:
            print(f"server-setup: {name}: driver install: {chosen} is installed already: nothing was installed")
            return None, 0
        print(f"server-setup: {name}: driver install: {chosen} is installed, but not {' and '.join(missing)}: it is installed again")
    if hold_facts["file"] is not None or any(n in hold_facts["held"] for n in serverhold.hold_set(hold_facts)):
        print(f"server-setup: {name}: the hold is on: run server-setup hold off first, and hold on after; nothing "
              "was installed", file=sys.stderr)
        return None, 209
    if facts["card"]:
        count = len(facts["card"])
        print(f"server-setup: {name}: the card is in use ({count} processes): nothing was installed", file=sys.stderr)
        return None, 212
    return chosen, 0


def _say_dry_run(name, chosen, d_facts, folder=None, looked=None):
    """Print what a dry run would do."""
    utils = d_facts["utils"]
    suffix = d_facts["suffix"]
    how = f"ubuntu-drivers install --gpgpu nvidia:{suffix}, then apt-get install -y {utils}"
    if folder:
        would = looked["would"]
        how = (f", from {folder} on the server alone ({serverfromfolder.counted(would, 'package')} with what "
               f"{'it needs' if would == 1 else 'they need'}; {how})")
    else:
        how = f" ({how})"
    print(f"server-setup: {name}: driver install: would install {chosen} and {utils}{how}")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _finish_install(settings, server, name, chosen, utils, folder=None):
    """Read again after install and report."""
    facts2, code2 = _read_again(settings, server, name)
    if code2 != 0:
        return code2
    missing = [*([] if driver_state(facts2, chosen) else [chosen]), *lacking(facts2, chosen)]
    if not missing and not facts2["unwhole"]:
        print(f"server-setup: {name}: driver install: installed {chosen} and {utils}")
        print(f"server-setup: {name}: driver install: reboot for the new driver, then server-setup check, then "
              "server-setup hold on")
        return 0
    if facts2["unwhole"]:
        what = serverunwhole.words_for("driver install", facts2, "the install ran, but", folder)
    else:
        what = f"the install ran, but {missing[0]} is not installed: see server-setup driver list"
    print(f"server-setup: {name}: driver install: {what}", file=sys.stderr)
    return INSTALL_FAILED


def _do_install(settings, server, name, facts, hold_facts, wanted, dry_run, folder=None):
    """Run driver install checks and action. With a folder of packages on the server, a look at it comes after the checks and before the OK:
    it must be as listed and hold what the install brings."""
    chosen, code = _check_preconditions(name, facts, hold_facts, wanted, folder)
    if chosen is None:
        return code
    stop, unknown = serverwork.stop_coming(settings, server)
    if stop:
        print(f"server-setup: {name}: driver install: {stop}; nothing was installed", file=sys.stderr)
        return serverwork.GOES_DOWN
    if unknown:
        print(f"server-setup: {name}: driver install: note: {serverwork.NOT_TOLD.format('the server', unknown)}")
    d_facts = driver_facts(chosen)
    looked = None
    if folder:
        code, looked = serverfromfolder.look(serverplace.Place(name, settings, server), "driver install", folder,
                                             _look_names(facts, chosen, d_facts), serverfromfolder.NOT_LISTED)
        if code != 0:
            return code
    if dry_run:
        _say_dry_run(name, chosen, d_facts, folder, looked)
        return 0
    ok, reason = _ask_ok(name, chosen, folder)
    if not ok:
        print(f"server-setup: {name}: not approved: {reason}; nothing was installed", file=sys.stderr)
        return 213
    script = install_script(d_facts["suffix"], d_facts["utils"], bool(folder))
    _, code = _run_install(settings, server, name, script, folder)
    if code != 0:
        return code
    return _finish_install(settings, server, name, chosen, d_facts["utils"], folder)


def driver(settings, server, name, action, wanted=None, dry_run=False, packages=None):
    """Run driver list or install on the server; returns the exit code. With packages (a folder of packages on the server), install takes the
    driver from that folder alone."""
    facts, hold_facts, code = _read_facts(settings, server, name, action, packages)
    if code != 0:
        return code

    if action == "list":
        return _do_list(name, facts)
    elif action == "install":
        return _do_install(settings, server, name, facts, hold_facts, wanted, dry_run, packages)
    return 2
