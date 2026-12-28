"""server-setup hold: hold a server's NVIDIA driver and the kernel it was built for, so that no update replaces them
unasked; and let them go again. `hold status` reads only; `hold on` and `hold off` change the holds and our own apt
file, `/etc/apt/apt.conf.d/52server-tools-hold`, and nothing else. PLAN.md, "server-setup", "Phase 2", 2a, says what
it does.
"""
import re
import shlex
import subprocess
import sys

from servertools import serverplace, servers

TIME_LIMIT = 120
HOLD_FILE = "/etc/apt/apt.conf.d/52server-tools-hold"
PKG_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*")

READ = ("k=$(readlink /boot/vmlinuz 2>/dev/null | sed 's|.*vmlinuz-||'); echo \"@@next@@ $k\"; "
        "echo @@packages@@; dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' '*nvidia*' 2>/dev/null; "
        "echo @@kernel@@; if [ -n \"$k\" ]; then apt-cache rdepends --installed --recurse \"linux-image-$k\" "
        "\"linux-headers-$k\" 2>/dev/null; fi; echo @@held@@; apt-mark showhold; "
        "if command -v snap >/dev/null 2>&1; then if snap refresh --time 2>/dev/null | grep -q '^hold:'; then "
        "echo '@@snap@@ held'; else echo '@@snap@@ not-held'; fi; else echo '@@snap@@ none'; fi; "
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
    parts = {"next": "", "packages": [], "kernel": [], "held": [], "file": None, "snap": None}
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
        elif line.startswith("@@snap@@"):
            _parse_snap(parts, line[len("@@snap@@"):])
            current = None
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


def change_script(action, names, lines, path, snap_action=None):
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
    if snap_action == "hold":
        parts.append("snap refresh --hold=forever >/dev/null")
    elif snap_action == "unhold":
        parts.append("snap refresh --unhold >/dev/null")
    return " && ".join(parts) + "\n"


def run_read(settings, server, name, quiet=False):
    """Run the read command; returns stdout or raises Refused-like logic via tuple."""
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
    if done.returncode != 0:          # the read itself ends with 0 whatever it finds
        print(f"server-setup: {name}: hold: the read failed on the server (exit {done.returncode}): {serverplace.last_line(done.stderr)}; what it had read is not used", file=sys.stderr)
        return None, 220
    return done.stdout, 0


def _parse_snap(parts, line):
    s = line.strip()
    if s == "held":
        parts["snap"] = "held"
    elif s == "not-held":
        parts["snap"] = "not-held"
    else:
        parts["snap"] = None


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


def _status_reason(h_count, total, file_is_right, facts):
    if facts["file"] is None:
        reason = "; our file not there"
    elif not file_is_right:
        reason = "; our file not as it should be"
    else:
        reason = ", and our file"
    if facts.get("snap") == "not-held":
        reason += "; snap refreshes not held"
    return reason


def do_status(name, facts, target_set):
    """Print status and return exit code."""
    held_list = facts["held"]
    for n in target_set:
        prefix = "held" if n in held_list else "NOT held"
        print(f"server-setup: {name}: {prefix}: {n}")
    file_is_right = _print_file_status(name, facts, target_set)
    snap = facts.get("snap")
    if snap is not None:
        print(f"server-setup: {name}: snap refreshes: {'held' if snap == 'held' else 'NOT held'}")
    h_count = sum(1 for n in target_set if n in held_list)
    total = len(target_set)
    snap_ok = (snap == "held") or (snap is None)
    if h_count == total and file_is_right and snap_ok:
        if snap is not None:
            msg = f"hold complete ({total} of {total} held, our file, and the snap refresh hold)"
        else:
            msg = f"hold complete ({total} of {total} held, and our file)"
        print(f"server-setup: {name}: {msg}")
        return 0
    reason = _status_reason(h_count, total, file_is_right, facts)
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
    done = servers.run_ssh(argv, TIME_LIMIT, input=script)
    if done is None or done.returncode == 255:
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
    snap_to_hold = facts.get("snap") == "not-held"
    return to_hold, expected_file, file_to_write, snap_to_hold


def is_whole(facts):
    """Whether the hold is on as `hold on` would leave it; so it is, too, where there is nothing to hold."""
    names = hold_set(facts)
    to_hold, _, write, snap = _plan_on("", facts, names)
    return not names or not (to_hold or write or snap)


def _say_dry_run_on(name, to_hold, target_set, file_to_write, snap_to_hold):
    if to_hold:
        print(f"server-setup: {name}: hold on: would hold {len(to_hold)}: {', '.join(to_hold)}")
    else:
        print(f"server-setup: {name}: hold on: nothing to hold: all {len(target_set)} held already")
    if file_to_write:
        print(f"server-setup: {name}: hold on: would write our file {HOLD_FILE}")
    else:
        print(f"server-setup: {name}: hold on: our file {HOLD_FILE} is there already, as it should be")
    if snap_to_hold:
        print(f"server-setup: {name}: hold on: would hold the snap refreshes")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _report_after_change_on(name, facts, target_set):
    held_list = facts["held"]
    expected_file = blacklist_text(target_set)
    file_is_right = (facts["file"] is not None and facts["file"].splitlines() == expected_file.splitlines())
    h_count = sum(1 for n in target_set if n in held_list)
    total = len(target_set)
    snap = facts.get("snap")
    snap_ok = (snap == "held") or (snap is None)
    if h_count == total and file_is_right and snap_ok:
        if snap is not None:
            msg = f"hold complete ({total} of {total} held, our file, and the snap refresh hold)"
        else:
            msg = f"hold complete ({total} of {total} held, and our file)"
        print(f"server-setup: {name}: {msg}")
        return 0
    for n in target_set:
        if n not in held_list:
            print(f"server-setup: {name}: NOT held: {n}")
    _print_file_status(name, facts, target_set)
    if snap is not None:
        print(f"server-setup: {name}: snap refreshes: {'held' if snap == 'held' else 'NOT held'}")
    reason = _status_reason(h_count, total, file_is_right, facts)
    print(f"server-setup: {name}: hold not complete ({h_count} of {total} held{reason})")
    return 207


def _read_after(settings, server, name, action, was, quiet=False):
    """The read again after a change, as run_read; an ssh that cannot be started is said with what `was` done before it."""
    try:
        return run_read(settings, server, name, quiet)
    except servers.SshNotStarted as failed:
        print(f"server-setup: {name}: hold {action}: {was}, but {failed}, so it could not be read again; see server-setup hold status", file=sys.stderr)
        return None, None


def _report_failed_change(settings, server, name, action, report_fn, target_set):
    """After a change that failed: how the hold stands now, said; the exit code."""
    out, code = _read_after(settings, server, name, action, "some of it may have been made")
    if code != 0:
        return code or 203
    report_fn(name, read_hold(out), target_set)
    return 207


def _finish_action(settings, server, name, action, report_fn, target_set):
    out2, code2 = _read_after(settings, server, name, action, "the change was made", quiet=True)
    if code2 is None:
        return 203
    if code2 not in (0, 203):          # 203: no answer; else run_read has said what failed there
        print(f"server-setup: {name}: hold {action}: the change was made, but it could not be read again, as said above; see server-setup hold status", file=sys.stderr)
        return code2
    if code2 != 0:
        print(f"server-setup: {name}: hold {action}: the change was made, but the server stopped answering before it "
              "could be read again; see server-setup hold status", file=sys.stderr)
        return 203
    facts2 = read_hold(out2)
    return report_fn(name, facts2, target_set)


def _do_on(settings, server, name, facts, target_set, dry_run):
    to_hold, expected_file, file_to_write, snap_to_hold = _plan_on(name, facts, target_set)
    if not to_hold and not file_to_write and not snap_to_hold:
        if facts.get("snap") is not None:
            msg = (f"hold on: already complete ({len(target_set)} of {len(target_set)} held, our file, and the snap "
                   "refresh hold): nothing changed")
        else:
            msg = (f"hold on: already complete ({len(target_set)} of {len(target_set)} held, and our file): "
                   "nothing changed")
        print(f"server-setup: {name}: {msg}")
        return 0
    if dry_run:
        _say_dry_run_on(name, to_hold, target_set, file_to_write, snap_to_hold)
        return 0
    lines = expected_file.splitlines() if file_to_write else None
    snap_act = "hold" if snap_to_hold else None
    script = change_script("on", to_hold, lines, HOLD_FILE, snap_act)
    _done, code = _run_change(settings, server, name, "on", script)
    if code == 203:
        return 203
    if code == 1:
        return _report_failed_change(settings, server, name, "on", _report_after_change_on, target_set)
    if to_hold:
        print(f"server-setup: {name}: hold on: held {len(to_hold)}: {', '.join(to_hold)}")
    if file_to_write:
        print(f"server-setup: {name}: hold on: wrote our file {HOLD_FILE}")
    if snap_to_hold:
        print(f"server-setup: {name}: hold on: held the snap refreshes")
    return _finish_action(settings, server, name, "on", _report_after_change_on, target_set)


def _plan_off(name, facts, target_set):
    held_set = set(facts["held"])
    to_unhold = [n for n in target_set if n in held_set]
    file_exists = facts["file"] is not None
    snap_to_release = facts.get("snap") == "held"
    return to_unhold, file_exists, snap_to_release


def _say_dry_run_off(name, to_unhold, target_set, file_exists, snap_to_release):
    if to_unhold:
        print(f"server-setup: {name}: hold off: would unhold {len(to_unhold)}: {', '.join(to_unhold)}")
    else:
        print(f"server-setup: {name}: hold off: nothing to unhold: none of {len(target_set)} held")
    if file_exists:
        print(f"server-setup: {name}: hold off: would remove our file {HOLD_FILE}")
    else:
        print(f"server-setup: {name}: hold off: no file of ours to remove")
    if snap_to_release:
        print(f"server-setup: {name}: hold off: would release the snap refreshes")
    print(f"server-setup: {name}: --dry-run: nothing was changed")


def _report_after_change_off(name, facts, target_set):
    held_list = facts["held"]
    still_held = [n for n in target_set if n in held_list]
    file_still_there = facts["file"] is not None
    snap = facts.get("snap")
    snap_still_held = (snap == "held")
    if not still_held and not file_still_there and not snap_still_held:
        if snap is not None:
            msg = f"hold off (none of {len(target_set)} held, no file of ours, and the snap refreshes free)"
        else:
            msg = f"hold off (none of {len(target_set)} held, no file of ours)"
        print(f"server-setup: {name}: {msg}")
        return 0
    for n in still_held:
        print(f"server-setup: {name}: held: {n}")
    if file_still_there:
        print(f"server-setup: {name}: our file {HOLD_FILE} is still there")
    if snap_still_held:
        print(f"server-setup: {name}: snap refreshes: still held")
    h_count = len(still_held)
    total = len(target_set)
    suffix = ""
    if file_still_there:
        suffix += "; our file still there"
    if snap_still_held:
        suffix += "; snap refreshes still held"
    suffix += ")"
    print(f"server-setup: {name}: hold off not complete ({h_count} of {total} still held{suffix}")
    return 207


def _do_off(settings, server, name, facts, target_set, dry_run):
    to_unhold, file_exists, snap_to_release = _plan_off(name, facts, target_set)
    if not to_unhold and not file_exists and not snap_to_release:
        if facts.get("snap") is not None:
            msg = (f"hold off: already off (none of {len(target_set)} held, no file of ours, and the snap refreshes "
                   "free): nothing changed")
        else:
            msg = (f"hold off: already off (none of {len(target_set)} held, no file of ours): "
                   "nothing changed")
        print(f"server-setup: {name}: {msg}")
        return 0
    if dry_run:
        _say_dry_run_off(name, to_unhold, target_set, file_exists, snap_to_release)
        return 0
    snap_act = "unhold" if snap_to_release else None
    script = change_script("off", to_unhold, file_exists, HOLD_FILE, snap_act)
    _done, code = _run_change(settings, server, name, "off", script)
    if code == 203:
        return 203
    if code == 1:
        return _report_failed_change(settings, server, name, "off", _report_after_change_off, target_set)
    if to_unhold:
        print(f"server-setup: {name}: hold off: unheld {len(to_unhold)}: {', '.join(to_unhold)}")
    if file_exists:
        print(f"server-setup: {name}: hold off: removed our file {HOLD_FILE}")
    if snap_to_release:
        print(f"server-setup: {name}: hold off: released the snap refreshes")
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
