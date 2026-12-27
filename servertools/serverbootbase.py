"""server-boot's groundwork: where its units and logs are, systemd asked and told, a unit read back, what refuses a program, and the words."""
import contextlib
import functools
import grp
import json
import os
import pwd
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from servertools import sandboxset, servernetworkoff, typed
from servertools.serverplace import last_line

ROOT = Path("/")

UNITS = "etc/systemd/system"
PREFIX = "# server-boot "
SHOW = "ActiveState,SubState,UnitFileState,ActiveEnterTimestamp,MainPID,NRestarts,ExecMainCode,ExecMainStatus,ConditionResult"


class _Failed(Exception):
    """A step that could not be done: why, in words, and the exit code."""

    def __init__(self, words, code=248):
        super().__init__(words)
        self.words, self.code = words, code


def _refused(words):
    """A refusal: nothing was changed."""
    return _Failed(f"{words}; nothing was changed", 247)


def _by_program(program, *_):
    """Who and which program an add is about."""
    return program.who, program.name


def _by_name(who, name, *_):
    """Who and which program a verb is about."""
    return who, name


def _verb(verb, whose):
    """Make a verb of a function: what it raises as _Failed is said, with its exit code."""
    def decorate(work):
        @functools.wraps(work)
        def run(*args):
            try:
                return work(*args)
            except _Failed as failed:
                who, name = whose(*args)
                return _fail(verb, who, name, failed.words, failed.code)
        return run
    return decorate


def _say(verb, who, name, words):
    """Say a line of what was done."""
    print(f"server-boot: {verb}: {who}/{name}: {words}")


def _fail(verb, who, name, words, code):
    """Say a failure; gives its exit code back."""
    print(f"server-boot: {verb}: {who}/{name}: {words}", file=sys.stderr)
    return code


def _unit_name(who, name):
    """The unit's name: a dot between the two, which neither may hold."""
    return f"server-boot-{who}.{name}.service"


def _unit_path(who, name):
    """The unit's file."""
    return ROOT / UNITS / _unit_name(who, name)


def _log_path(who, name):
    """The program's output."""
    return ROOT / f"data/work/{who}/boot/{name}.log"


def _output_of(who, name):
    """The path where the program's output goes, from its unit's meta."""
    try:
        meta = _parse_meta(_unit_path(who, name))
    except _Failed:
        return _log_path(who, name)
    if "memory" in meta:
        return ROOT / meta["memory"].lstrip("/") / f"{who}-{name}.log"
    return _log_path(who, name)


def _output_path(program, sset):
    """The path where the program's output goes."""
    if sset:
        return ROOT / sset.memory.lstrip("/") / f"{program.who}-{program.name}.log"
    return _log_path(program.who, program.name)


def _shown(path):
    """A path as the machine itself says it."""
    return f"/{path.relative_to(ROOT)}"


def _there(who, name):
    """The unit's file; a _Failed (249) if there is none."""
    unit_file = _unit_path(who, name)
    if not unit_file.exists():
        raise _Failed(f"there is no such program: {_line('list')} says what there is", 249)
    return unit_file


def _systemctl(*args):
    """Run systemctl: (exit code, stdout, stderr); a _Failed if it cannot be started."""
    try:
        done = subprocess.run(["systemctl", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError as error:
        raise _Failed(f"systemctl: {error.strerror}") from None
    return done.returncode, done.stdout, done.stderr


def _called(*args):
    """Run systemctl and give its output; a _Failed if it fails."""
    code, out, err = _systemctl(*args)
    if code != 0:
        raise _Failed(f"systemctl: {last_line(err)}")
    return out


def _quiet(*args):
    """Run systemctl, whatever it says."""
    try:
        _systemctl(*args)
    except _Failed:
        pass


def _check_root():
    """Refuse when not root."""
    if os.geteuid() != 0:
        raise _refused("it needs root: run it with sudo in front")


def _check_layered():
    """Refuse while the system disk is read-only: what is written now would be gone at the next start."""
    if servernetworkoff.layered():
        raise _refused("the system disk is read-only under a layer in memory, so this would be undone at the next start: "
                       f"{typed.line('server-setup', 'read-only', 'off', '--here')} first, and restart")


def _show_unit(unit):
    """What systemd says of a unit, as a dict."""
    fields = {}
    for line in _called("show", unit, "-p", SHOW, "--timestamp=unix").splitlines():
        key, equals, value = line.partition("=")
        if equals:
            fields[key] = value
    with contextlib.suppress(_Failed):
        meta = _parse_meta(_unit_path(*unit[len("server-boot-"):-len(".service")].split(".", 1)))
        for key, field in (("only_if", "OnlyIf"), ("not_if", "NotIf")):
            if key in meta:
                fields[field] = meta[key]
    return fields


def _number(fields, key):
    """A whole number of systemd's answer; 0 if it is none."""
    try:
        return int(fields.get(key, 0))
    except ValueError:
        return 0


def _utc(stamp):
    """A timestamp of systemd's (@ and seconds) as UTC; nothing if there is none."""
    try:
        return datetime.fromtimestamp(float(stamp.lstrip("@")), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, OverflowError, OSError):
        return ""


def _how_end(code, status):
    """How the program ended, from systemd's ExecMainCode and ExecMainStatus."""
    if code == 1:
        why = {203: ": systemd could not run the program", 200: ": its user may not enter its folder"}.get(status, "")
        return f"exit {status}{why}"
    if code in (2, 3):
        try:
            return f"killed by {signal.Signals(status).name}"
        except ValueError:
            return f"signal {status}"
    return f"code {code}, status {status}"


def _running_words(fields):
    """How a unit that runs is doing."""
    words = f"running since {_utc(fields.get('ActiveEnterTimestamp', ''))} (process {_number(fields, 'MainPID')})"
    restarts = _number(fields, "NRestarts")
    if restarts:
        words += f"; it ended and was started again {'once' if restarts == 1 else str(restarts) + ' times'}"
    return words


def _mount_failed(unit="data-work.mount"):
    """True if the given mount unit is failed."""
    try:
        code, out, _ = _systemctl("show", unit, "-p", "ActiveState")
    except _Failed:
        return False
    if code != 0:
        return False
    for line in out.splitlines():
        key, equals, value = line.partition("=")
        if equals and key == "ActiveState" and value == "failed":
            return True
    return False


def _line(*words):
    """A line of server-boot's own that a person here is told to type."""
    return typed.line("server-boot", "--here", *words)


def _again(who, name):
    """The line that starts this program."""
    return _line("start", "--who", who, "--name", name)


def _not_mounted(who, name):
    """Words for when the work disk is not mounted."""
    return f"/data/work is not mounted (systemd says data-work.mount failed), so this was not started: mount the disk (restart the machine), then {_again(who, name)}"


def _memory_not_mounted(memory, who, name):
    """Words for when a memory disk is not mounted."""
    return (f"{memory} is not mounted, so this was not started: {_line('mount', 'status', '--path', memory)} says why, "
            f"then {_again(who, name)}")


def _passed_over(fields):
    """Whether systemd passed over the start because of a file that is there, or is not (add --only-if-exists, --not-if-exists)."""
    return fields.get("ConditionResult") == "no" and ("OnlyIf" in fields or "NotIf" in fields)


def _condition_words(fields, again):
    """Which file kept a program from being started."""
    if "NotIf" in fields:
        return f"not started: {fields['NotIf']} is there: it does not run while the file is there; once it is gone, it starts at the machine's next start or with {again}"
    return f"not started: {fields['OnlyIf']} is not there: it is started once the file is there"


def _how_words(fields, again):
    """How a unit is doing, in words, and whether it runs; again: the line that starts it."""
    active, sub = fields.get("ActiveState", ""), fields.get("SubState", "")
    if active == "active":
        return _running_words(fields), True
    how = _how_end(_number(fields, "ExecMainCode"), _number(fields, "ExecMainStatus"))
    if active == "activating" and sub == "auto-restart":
        return f"not running: it ended ({how}), and is started again in a few seconds", False
    if active == "failed":
        return f"not running: it ended 5 times within a minute (the last time {how}), and is left stopped: {again} tries again", False
    if active == "inactive":
        if _passed_over(fields):
            return _condition_words(fields, again), False
        return f"not running: stopped, until the machine's next start or {again}", False
    return f"not running: systemd says {active}, {sub}: look again in a moment", False


def _parse_meta(unit_file):
    """What the first line of the unit's file keeps; a _Failed if the file is not as we wrote it."""
    wrong = _Failed(f"{_shown(unit_file)} is not as server-boot wrote it: remove it and add it again")
    try:
        first = unit_file.read_text(encoding="utf-8").partition("\n")[0]
        meta = json.loads(first[len(PREFIX):]) if first.startswith(PREFIX) else None
    except (OSError, ValueError):
        raise wrong from None
    if not isinstance(meta, dict) or not {"user", "folder", "program"} <= set(meta) or not isinstance(meta["program"], list):
        raise wrong
    return meta


def _why_not(program):
    """What keeps a program from being added, beyond what any change needs; a _Failed with it."""
    if not program.sandbox and not (ROOT / f"data/work/{program.who}").is_dir():
        raise _refused(f"there is no folder /data/work/{program.who}, where its output goes: make it first")
    try:
        pwd.getpwnam(program.user)
    except KeyError:
        raise _refused(f"there is no user {program.user} on this machine") from None
    if not (ROOT / program.folder.lstrip("/")).is_dir():
        raise _refused(f"there is no folder {program.folder} to run it in")
    path = ROOT / program.argv[0].lstrip("/")
    if not path.is_file() or not os.access(path, os.X_OK):
        raise _refused(f"there is no program {program.argv[0]} that can be run")
    if program.log_group:
        try:
            grp.getgrnam(program.log_group)
        except KeyError:
            raise _refused(f"there is no group {program.log_group} on this machine") from None


def _check_sandbox(program):
    """Check the sandbox set and memory disk; returns the set or raises _Failed."""
    try:
        sset = sandboxset.read_set(program.sandbox)
    except sandboxset.SandboxSetError as error:
        raise _refused(error.message) from None
    mount_name = sset.memory.lstrip("/").replace("/", "-")
    mount_file = ROOT / UNITS / f"{mount_name}.mount"
    if not mount_file.exists():
        raise _refused(f"{sset.memory} is not a memory disk added by server-boot: add it first ({_line('mount', 'add', '--help')} says how)")
    try:
        first_line = mount_file.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        first_line = ""
    if not first_line.startswith("# server-boot mount "):
        raise _refused(f"{sset.memory} is not a memory disk added by server-boot: add it first ({_line('mount', 'add', '--help')} says how)")
    state_out = _called("show", f"{mount_name}.mount", "-p", "ActiveState")
    active_state = ""
    for line in state_out.splitlines():
        key, _, value = line.partition("=")
        if key == "ActiveState":
            active_state = value
            break
    if active_state != "active":
        raise _refused(f"{sset.memory} is not mounted (systemd says {active_state}): {_line('mount', 'status', '--path', sset.memory)} says why")
    for allowed in sset.allow:
        if not (ROOT / allowed.lstrip("/")).is_dir():
            raise _refused(f"{program.sandbox}'s ALLOW {allowed} is not there on this machine: make it, or take it out of {program.sandbox}.conf")
    return sset


def _listed(who):
    """The (who, name) of each program added, in order; only WHO's if given."""
    found = []
    for file in (ROOT / UNITS).glob("server-boot-*.service"):
        project, dot, name = file.name[len("server-boot-"):-len(".service")].partition(".")
        if dot and (who is None or project == who):
            found.append((project, name))
    return sorted(found)
