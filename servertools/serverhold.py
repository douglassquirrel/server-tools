"""server-setup hold: hold a server's NVIDIA driver and the kernel it was built for, so that no update replaces them
unasked; and let them go again. `hold status` reads only; `hold on` and `hold off` change the holds and our own apt
file, `/etc/apt/apt.conf.d/52server-tools-hold`, and nothing else. PLAN.md, "server-setup", "Phase 2", 2a, says what
it does.
"""
import re
import shlex
import subprocess
import sys

from servertools import servers

TIME_LIMIT = 120
HOLD_FILE = "/etc/apt/apt.conf.d/52server-tools-hold"
PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")

READ = ("k=$(readlink /boot/vmlinuz 2>/dev/null | sed 's|.*vmlinuz-||'); echo \"@@next@@ $k\"; "
        "echo @@packages@@; dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' '*nvidia*' 2>/dev/null; "
        "echo @@kernel@@; if [ -n \"$k\" ]; then apt-cache rdepends --installed --recurse \"linux-image-$k\" "
        "\"linux-headers-$k\" 2>/dev/null; fi; echo @@held@@; apt-mark showhold; "
        f"if [ -e {HOLD_FILE} ]; then echo '@@file@@ there'; cat {HOLD_FILE}; else echo '@@file@@ none'; fi; true")


def _parse_packages(parts, line):
    words = line.split()
    if len(words) == 2 and PKG_NAME.fullmatch(words[0]):
        parts["packages"].append((words[0], words[1]))


def _parse_kernel(parts, line):
    s = line.strip().lstrip("|").strip()
    if s and s != "Reverse Depends:" and PKG_NAME.fullmatch(s):
        parts["kernel"].append(s)


def _parse_held(parts, line):
    s = line.strip()
    if s and PKG_NAME.fullmatch(s):
        parts["held"].append(s)


def read_hold(text):
    """Read the server's answer into facts."""
    parts = {"next": "", "packages": [], "kernel": [], "held": [], "file": None}
    current = None
    file_lines = []
    for line in text.splitlines():
        if line.startswith("@@next@@"):
            parts["next"] = line[len("@@next@@"):].strip()
            current = None
        elif line.startswith("@@packages@@"):
            current = "packages"
        elif line.startswith("@@kernel@@"):
            current = "kernel"
        elif line.startswith("@@held@@"):
            current = "held"
        elif line.startswith("@@file@@"):
            parts["file"] = None if "none" in line else ""
            current = "file"
        elif current == "packages":
            _parse_packages(parts, line)
        elif current == "kernel":
            _parse_kernel(parts, line)
        elif current == "held":
            _parse_held(parts, line)
        elif current == "file":
            file_lines.append(line)
    if parts["file"] is not None:
        parts["file"] = "\n".join(file_lines)
    return parts


def hold_set(facts):
    """The names to hold, sorted, unique."""
    names = set()
    for pkg, status in facts["packages"]:
        if len(status) > 1 and status[1] == 'i' and pkg.startswith(("nvidia", "libnvidia", "linux-modules-nvidia")):
            names.add(pkg)
    next_k = facts["next"]
    if next_k:
        for k in facts["kernel"]:
            if next_k not in k:
                names.add(k)
    return sorted(names)


def blacklist_text(names):
    """The text of our apt file."""
    lines = [
        "// server-tools' server-setup hold: written by hold on, removed by hold off; hold on writes it again.",
        "// Keeps unattended-upgrades from the NVIDIA driver and the kernel it was built for.",
        "Unattended-Upgrade::Package-Blacklist {",
        '    "nvidia-";',
        '    "libnvidia-";',
        '    "linux-modules-nvidia-";',
        '    "linux-image-";',
        '    "linux-headers-";'
    ]
    for name in names:
        esc = name.replace(".", "[.]").replace("+", "[+]")
        lines.append(f'    "{esc}$";')
    lines.append("};")
    return "".join(l + "\n" for l in lines)


def change_script(action, names, lines, path):
    """The shell script for the change."""
    parts = []
    if action == "on":
        if names:
            quoted_names = " ".join(shlex.quote(n) for n in names)
            parts.append(f"apt-mark hold -- {quoted_names} >/dev/null")
        if lines is not None:
            quoted_lines = " ".join(shlex.quote(l) for l in lines)
            new_path = shlex.quote(path + ".new")
            old_path = shlex.quote(path)
            parts.append(f"printf '%s\\n' {quoted_lines} > {new_path}")
            parts.append(f"mv {new_path} {old_path}")
    elif action == "off":
        if names:
            quoted_names = " ".join(shlex.quote(n) for n in names)
            parts.append(f"apt-mark unhold -- {quoted_names} >/dev/null")
        if lines:
            parts.append(f"rm -f -- {shlex.quote(path)}")
    return " && ".join(parts) + "\n"


def run_read(settings, server, name, quiet=False):
    """Run the read command; returns stdout or raises Refused-like logic via tuple."""
    argv = servers.ssh_argv(settings, server, READ)
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIME_LIMIT, text=True,
                              check=False)
    except subprocess.TimeoutExpired:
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
    return done.stdout, 0


def _print_file_status(name, facts, target_set):
    expected_file = blacklist_text(target_set)
    file_is_right = False
    if facts["file"] is not None and facts["file"].splitlines() == expected_file.splitlines():
        file_is_right = True
    if file_is_right:
        print(f"server-setup: {name}: our file {HOLD_FILE} is there, as hold on writes it")
    elif facts["file"] is not None:
        print(f"server-setup: {name}: our file {HOLD_FILE} is there, but not as hold on would write it now")
    else:
        print(f"server-setup: {name}: our file {HOLD_FILE} is not there")
    return file_is_right


def do_status(name, facts, target_set):
    """Print status and return exit code."""
    held_list = facts["held"]
    for n in target_set:
        prefix = "held" if n in held_list else "NOT held"
        print(f"server-setup: {name}: {prefix}: {n}")
    file_is_right = _print_file_status(name, facts, target_set)
    h_count = sum(1 for n in target_set if n in held_list)
    total = len(target_set)
    if h_count == total and file_is_right:
        print(f"server-setup: {name}: hold complete ({total} of {total} held, and our file)")
        return 0
    if facts["file"] is None:
        reason = "; our file not there"
    elif not file_is_right:
        reason = "; our file not as it should be"
    else:
        reason = ", and our file"
    print(f"server-setup: {name}: hold not complete ({h_count} of {total} held{reason})")
    return 206


def _read_facts(settings, server, name):
    out, code = run_read(settings, server, name)
    if code != 0:
        return None, code
    facts = read_hold(out)
    if not facts["next"]:
        print(f"server-setup: {name}: the kernel the server boots next cannot be read (/boot/vmlinuz): nothing was "
              "changed", file=sys.stderr)
        return None, 208
    target_set = hold_set(facts)
    if not target_set:
        print(f"server-setup: {name}: nothing to hold: no NVIDIA package and no package pulling in the next kernel is "
              "installed", file=sys.stderr)
        return None, 208
    return facts, 0


def _run_change(settings, server, name, action, script):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    try:
        done = subprocess.run(argv, input=script, capture_output=True, timeout=TIME_LIMIT, text=True, check=False)
    except subprocess.TimeoutExpired:
        print(f"server-setup: {name}: hold {action}: the server stopped answering during the change: it may or may not "
              "have been made; see server-setup hold status", file=sys.stderr)
        return None, 203
    if done.returncode == 255:
        print(f"server-setup: {name}: hold {action}: the server stopped answering during the change: it may or may not "
              "have been made; see server-setup hold status", file=sys.stderr)
        return None, 203
    if done.returncode != 0:
        last_line = ""
        for line in done.stderr.splitlines():
            if line.strip():
                last_line = line.strip()
        if not last_line:
            last_line = "it said nothing"
        print(f"server-setup: {name}: hold {action}: the change failed on the server (exit {done.returncode}): "
              f"{last_line}", file=sys.stderr)
        return done, 1
    return done, 0


def _plan_on(name, facts, target_set):
    held_set = set(facts["held"])
    to_hold = [n for n in target_set if n not in held_set]
    expected_file = blacklist_text(target_set)
    file_is_right = (facts["file"] is not None and facts["file"].splitlines() == expected_file.splitlines())
    file_to_write = not file_is_right
    return to_hold, expected_file, file_to_write


def _say_dry_run_on(name, to_hold, target_set, file_to_write):
    if to_hold:
        print(f"server-setup: {name}: hold on: would hold {len(to_hold)}: {', '.join(to_hold)}")
    else:
        print(f"server-setup: {name}: hold on: nothing to hold: all {len(target_set)} held already")
    if file_to_write:
        print(f"server-setup: {name}: hold on: would write our file {HOLD_FILE}")
    else:
        print(f"server-setup: {name}: hold on: our file {HOLD_FILE} is there already, as it should be")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _report_after_change_on(name, facts, target_set):
    held_list = facts["held"]
    expected_file = blacklist_text(target_set)
    file_is_right = (facts["file"] is not None and facts["file"].splitlines() == expected_file.splitlines())
    h_count = sum(1 for n in target_set if n in held_list)
    total = len(target_set)
    if h_count == total and file_is_right:
        print(f"server-setup: {name}: hold complete ({total} of {total} held, and our file)")
        return 0
    for n in target_set:
        if n not in held_list:
            print(f"server-setup: {name}: NOT held: {n}")
    _print_file_status(name, facts, target_set)
    if facts["file"] is None:
        reason = "; our file not there"
    elif not file_is_right:
        reason = "; our file not as it should be"
    else:
        reason = ", and our file"
    print(f"server-setup: {name}: hold not complete ({h_count} of {total} held{reason})")
    return 207


def _finish_action(settings, server, name, action, report_fn, target_set):
    out2, code2 = run_read(settings, server, name, quiet=True)
    if code2 != 0:
        print(f"server-setup: {name}: hold {action}: the change was made, but the server stopped answering before it "
              "could be read again; see server-setup hold status", file=sys.stderr)
        return 203
    facts2 = read_hold(out2)
    return report_fn(name, facts2, target_set)


def _do_on(settings, server, name, facts, target_set, dry_run):
    to_hold, expected_file, file_to_write = _plan_on(name, facts, target_set)
    if not to_hold and not file_to_write:
        print(f"server-setup: {name}: hold on: already complete ({len(target_set)} of {len(target_set)} held, and "
              "our file): nothing changed")
        return 0
    if dry_run:
        _say_dry_run_on(name, to_hold, target_set, file_to_write)
        return 0
    lines = expected_file.splitlines() if file_to_write else None
    script = change_script("on", to_hold, lines, HOLD_FILE)
    _done, code = _run_change(settings, server, name, "on", script)
    if code == 203:
        return 203
    if code == 1:
        out2, code2 = run_read(settings, server, name)
        if code2 != 0:
            return code2
        facts2 = read_hold(out2)
        _report_after_change_on(name, facts2, target_set)
        return 207
    if to_hold:
        print(f"server-setup: {name}: hold on: held {len(to_hold)}: {', '.join(to_hold)}")
    if file_to_write:
        print(f"server-setup: {name}: hold on: wrote our file {HOLD_FILE}")
    return _finish_action(settings, server, name, "on", _report_after_change_on, target_set)


def _plan_off(name, facts, target_set):
    held_set = set(facts["held"])
    to_unhold = [n for n in target_set if n in held_set]
    file_exists = facts["file"] is not None
    return to_unhold, file_exists


def _say_dry_run_off(name, to_unhold, target_set, file_exists):
    if to_unhold:
        print(f"server-setup: {name}: hold off: would unhold {len(to_unhold)}: {', '.join(to_unhold)}")
    else:
        print(f"server-setup: {name}: hold off: nothing to unhold: none of {len(target_set)} held")
    if file_exists:
        print(f"server-setup: {name}: hold off: would remove our file {HOLD_FILE}")
    else:
        print(f"server-setup: {name}: hold off: no file of ours to remove")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _report_after_change_off(name, facts, target_set):
    held_list = facts["held"]
    still_held = [n for n in target_set if n in held_list]
    file_still_there = facts["file"] is not None
    if not still_held and not file_still_there:
        print(f"server-setup: {name}: hold off (none of {len(target_set)} held, no file of ours)")
        return 0
    for n in still_held:
        print(f"server-setup: {name}: held: {n}")
    if file_still_there:
        print(f"server-setup: {name}: our file {HOLD_FILE} is still there")
    h_count = len(still_held)
    total = len(target_set)
    suffix = "; our file still there)" if file_still_there else ")"
    print(f"server-setup: {name}: hold off not complete ({h_count} of {total} still held{suffix}")
    return 207


def _do_off(settings, server, name, facts, target_set, dry_run):
    to_unhold, file_exists = _plan_off(name, facts, target_set)
    if not to_unhold and not file_exists:
        print(f"server-setup: {name}: hold off: already off (none of {len(target_set)} held, no file of ours): "
              "nothing changed")
        return 0
    if dry_run:
        _say_dry_run_off(name, to_unhold, target_set, file_exists)
        return 0
    script = change_script("off", to_unhold, file_exists, HOLD_FILE)
    _done, code = _run_change(settings, server, name, "off", script)
    if code == 203:
        return 203
    if code == 1:
        out2, code2 = run_read(settings, server, name)
        if code2 != 0:
            return code2
        facts2 = read_hold(out2)
        _report_after_change_off(name, facts2, target_set)
        return 207
    if to_unhold:
        print(f"server-setup: {name}: hold off: unheld {len(to_unhold)}: {', '.join(to_unhold)}")
    if file_exists:
        print(f"server-setup: {name}: hold off: removed our file {HOLD_FILE}")
    return _finish_action(settings, server, name, "off", _report_after_change_off, target_set)


def hold(settings, server, name, action, dry_run=False):
    """Run hold status, on or off on the server; returns the exit code."""
    facts, code = _read_facts(settings, server, name)
    if code != 0:
        return code
    target_set = hold_set(facts)
    if action == "status":
        return do_status(name, facts, target_set)
    if action == "on":
        return _do_on(settings, server, name, facts, target_set, dry_run)
    if action == "off":
        return _do_off(settings, server, name, facts, target_set, dry_run)
    return 2
