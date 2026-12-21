"""server-boot: one program of a project's kept running from the machine's start, as a systemd unit of ours: added, looked at, stopped, started, and taken
away. On the machine itself. PLAN.md, Settled 155, says what it does."""
import contextlib
import functools
import grp
import json
import os
import pwd
import shlex
import signal
import subprocess
import sys
from collections import deque, namedtuple
from datetime import datetime, timezone
from pathlib import Path
from time import sleep

from servertools import sandboxset, servernetworkoff
from servertools.serverplace import last_line

ROOT = Path("/")
# What add is given: env is a list of "KEY=VALUE", stop_wait whole seconds, argv the program's whole path and its arguments.
Program = namedtuple("Program", "who name user folder env stop_wait argv sandbox log_group only_if", defaults=(None, None, None))
UNITS = "etc/systemd/system"
PREFIX = "# server-boot "
SHOW = "ActiveState,SubState,UnitFileState,ActiveEnterTimestamp,MainPID,NRestarts,ExecMainCode,ExecMainStatus,ConditionResult"
AGAIN = "server-boot --here start"
NOT_THERE = "there is no such program: server-boot --here list says what there is"
NOT_MOUNTED = "/data/work is not mounted (systemd says data-work.mount failed), so this was not started: mount the disk (restart the machine), then server-boot --here start"
ESCAPES = {"\\": "\\\\", '"': '\\"', "%": "%%", "\n": "\\n", "\t": "\\t"}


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
        raise _Failed(NOT_THERE, 249)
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
                       "server-setup read-only off first, and restart")


def _show_unit(unit):
    """What systemd says of a unit, as a dict."""
    fields = {}
    for line in _called("show", unit, "-p", SHOW, "--timestamp=unix").splitlines():
        key, equals, value = line.partition("=")
        if equals:
            fields[key] = value
    with contextlib.suppress(_Failed):
        meta = _parse_meta(_unit_path(*unit[len("server-boot-"):-len(".service")].split(".", 1)))
        if "only_if" in meta:
            fields["OnlyIf"] = meta["only_if"]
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


def _memory_not_mounted(memory):
    """Words for when a memory disk is not mounted."""
    return (f"{memory} is not mounted, so this was not started: server-boot --here mount status --path {memory} says why, "
            "then server-boot --here start")


def _how_words(fields):
    """How a unit is doing, in words, and whether it runs."""
    active, sub = fields.get("ActiveState", ""), fields.get("SubState", "")
    if active == "active":
        return _running_words(fields), True
    how = _how_end(_number(fields, "ExecMainCode"), _number(fields, "ExecMainStatus"))
    if active == "activating" and sub == "auto-restart":
        return f"not running: it ended ({how}), and is started again in a few seconds", False
    if active == "failed":
        return f"not running: it ended 5 times within a minute (the last time {how}), and is left stopped: {AGAIN} tries again", False
    if active == "inactive":
        if fields.get("ConditionResult") == "no" and "OnlyIf" in fields:
            path = fields["OnlyIf"]
            return f"not started: {path} is not there: it is started once the file is there", False
        return f"not running: stopped, until the machine's next start or {AGAIN}", False
    return f"not running: systemd says {active}, {sub}: look again in a moment", False


def _quote(text, dollar=False):
    """Text as one word of a unit's line: in double quotes, with what systemd reads written so that it comes through as it was."""
    out = []
    for char in text:
        if char in ESCAPES:
            out.append(ESCAPES[char])
        elif char == "$" and dollar:
            out.append("$$")
        elif ord(char) < 32 or ord(char) == 127:
            out.append(f"\\x{ord(char):02x}")
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def _unit_text(program, sset=None):
    """The unit's file for a program."""
    meta = {"who": program.who, "name": program.name, "user": program.user, "folder": program.folder, "program": program.argv}
    if sset:
        meta["sandbox"] = program.sandbox
        meta["memory"] = sset.memory
    if program.log_group:
        meta["log_group"] = program.log_group
    if program.only_if:
        meta["only_if"] = program.only_if
    requires = "RequiresMountsFor=/data/work" + (f" {sset.memory}" if sset else "")
    lines = [f"{PREFIX}{json.dumps(meta)}", "# Written by server-tools' server-boot add: take it away with server-boot remove.", "[Unit]",
             f"Description=server-boot: {program.who}/{program.name}", requires]
    if program.only_if:
        lines.append(f"ConditionPathExists={program.only_if}")
    lines.extend(["StartLimitIntervalSec=60", "StartLimitBurst=5", "", "[Service]", f"User={program.user}",
                  f"WorkingDirectory={program.folder.replace('%', '%%')}", *(f"Environment={_quote(item)}" for item in program.env),
                  f"ExecStart={' '.join(_quote(word, dollar=True) for word in program.argv)}", "Restart=always", "RestartSec=5",
                  f"TimeoutStopSec={program.stop_wait}"])
    if program.log_group:
        lines.append("UMask=0027")
    if sset:
        lines.extend(sandboxset.properties(sset))
    lines.append(f"StandardOutput=append:{_shown(_output_path(program, sset))}")
    lines.extend(["StandardError=inherit", "", "[Install]", "WantedBy=multi-user.target", ""])
    return "\n".join(lines)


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
        raise _refused(f"{sset.memory} is not a memory disk added by server-boot: server-boot --here mount add --path {sset.memory} first")
    try:
        first_line = mount_file.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        first_line = ""
    if not first_line.startswith("# server-boot mount "):
        raise _refused(f"{sset.memory} is not a memory disk added by server-boot: server-boot --here mount add --path {sset.memory} first")
    state_out = _called("show", f"{mount_name}.mount", "-p", "ActiveState")
    active_state = ""
    for line in state_out.splitlines():
        key, _, value = line.partition("=")
        if key == "ActiveState":
            active_state = value
            break
    if active_state != "active":
        raise _refused(f"{sset.memory} is not mounted (systemd says {active_state}): server-boot --here mount status --path {sset.memory} says why")
    for allowed in sset.allow:
        if not (ROOT / allowed.lstrip("/")).is_dir():
            raise _refused(f"{program.sandbox}'s ALLOW {allowed} is not there on this machine: make it, or take it out of {program.sandbox}.conf")
    return sset


def _write(program, unit_file, text, sset=None):
    """Write the unit and the folder of its output, and have systemd start it; the unit is taken back if that fails."""
    try:
        unit_file.write_text(text, encoding="utf-8")
    except OSError as error:
        raise _Failed(f"{_shown(unit_file)} cannot be written: {error.strerror}; nothing was changed") from None
    if not sset:
        boot_folder = _log_path(program.who, program.name).parent
        try:
            boot_folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            unit_file.unlink()
            raise _Failed(f"/data/work/{program.who}/boot cannot be made: {error.strerror}; the unit was taken back, so nothing is changed") from None
        if program.log_group:
            try:
                gid = grp.getgrnam(program.log_group).gr_gid
                os.chown(boot_folder, -1, gid)
                os.chmod(boot_folder, 0o2750)
            except OSError as error:
                unit_file.unlink()
                raise _Failed(f"/data/work/{program.who}/boot cannot be given to the group {program.log_group}: {error.strerror}; the unit was taken back, so nothing is changed") from None
    unit = _unit_name(program.who, program.name)
    try:
        _called("daemon-reload")
        _called("enable", "--now", unit)
    except _Failed as failed:
        _quiet("disable", "--now", unit)
        unit_file.unlink()
        _quiet("daemon-reload")
        raise _Failed(f"{failed.words}; the unit was taken back, so nothing is changed") from None


def _after_start(who, name, added=False):
    """Look at the program a moment after it was started: how it is, in words; a _Failed (250) if it does not run."""
    sleep(3)
    try:
        fields = _show_unit(_unit_name(who, name))
        words, running = _how_words(fields)
    except _Failed as failed:
        raise _Failed(f"{failed.words}; it was added: look again with status" if added else failed.words) from None
    if not running:
        if fields.get("ConditionResult") == "no" and "OnlyIf" in fields:
            return words
        raise _Failed(f"{words}; its output: {_shown(_output_of(who, name))}", 250)
    return words


@_verb("add", _by_program)
def add(program, dry_run):
    """Write the unit for a program, and start it; with dry_run, show it. The exit code."""
    _check_root()
    _check_layered()
    unit_file = _unit_path(program.who, program.name)
    if unit_file.exists():
        raise _refused("it is there already: server-boot --here restart starts it anew; to change it, remove it first")
    _why_not(program)
    sset = _check_sandbox(program) if program.sandbox else None
    text = _unit_text(program, sset)
    if dry_run:
        _say("add", program.who, program.name, f"would write {_shown(unit_file)}:")
        print(text, end="")
        _say("add", program.who, program.name, "--dry-run: nothing was changed")
        return 0
    _write(program, unit_file, text, sset)
    if sset:
        _say("add", program.who, program.name, f"wrote {_shown(unit_file)}: it starts with the machine, as {program.user}, in {program.folder}, "
             f"sandboxed by {program.sandbox} (it may write only in {sset.memory} and where its set allows): {shlex.join(program.argv)}")
        _say("add", program.who, program.name, f"its output goes to {_shown(_output_path(program, sset))} (memory: gone when the machine stops)")
    else:
        _say("add", program.who, program.name, f"wrote {_shown(unit_file)}: it starts with the machine, as {program.user}, in {program.folder}: "
             f"{shlex.join(program.argv)}")
        _say("add", program.who, program.name, f"its output goes to {_shown(_output_path(program, sset))}")
    _say("add", program.who, program.name, _after_start(program.who, program.name, added=True))
    return 0


def _listed(who):
    """The (who, name) of each program added, in order; only WHO's if given."""
    found = []
    for file in (ROOT / UNITS).glob("server-boot-*.service"):
        project, dot, name = file.name[len("server-boot-"):-len(".service")].partition(".")
        if dot and (who is None or project == who):
            found.append((project, name))
    return sorted(found)


def list_all(who):
    """Say how each program added is; the exit code."""
    found = _listed(who)
    if not found:
        print(f"server-boot: list: no program {f'of {who} ' if who else ''}is added")
        return 0
    for project, name in found:
        try:
            _say("list", project, name, _how_words(_show_unit(_unit_name(project, name)))[0])
        except _Failed as failed:
            return _fail("list", project, name, failed.words, failed.code)
    return 0


@_verb("status", _by_name)
def status(who, name):
    """Say how a program is, and whether it starts with the machine; 0 only if it runs and does."""
    meta = _parse_meta(_there(who, name))
    fields = _show_unit(_unit_name(who, name))
    words, running = _how_words(fields)
    memory = meta.get("memory")
    mem_failed = memory and _mount_failed(f"{memory.lstrip('/').replace('/', '-')}.mount")
    work_failed = _mount_failed()
    if not running:
        if mem_failed:
            words = f"not running: {_memory_not_mounted(memory)}"
        elif work_failed:
            words = f"not running: {NOT_MOUNTED}"
    enabled = fields.get("UnitFileState", "") == "enabled"
    _say("status", who, name, words)
    if enabled:
        _say("status", who, name, f"starts with the machine, as {meta['user']}, in {meta['folder']}: {shlex.join(meta['program'])}")
    else:
        _say("status", who, name, f"does NOT start with the machine (systemd says {fields.get('UnitFileState', '')}): remove it and add it again")
    sandbox = meta.get("sandbox")
    if sandbox:
        _say("status", who, name, f"sandboxed by {sandbox}: it may write only in the memory disk {memory} and where its set allows")
    out_path = _output_of(who, name)
    if memory:
        _say("status", who, name, f"its output goes to {_shown(out_path)} (memory: gone when the machine stops)")
    else:
        _say("status", who, name, f"its output goes to {_shown(out_path)}")
    if running and enabled:
        return 0
    if not running and fields.get("ConditionResult") == "no" and "OnlyIf" in fields:
        return 0
    return 250


@_verb("stop", _by_name)
def stop(who, name):
    """Stop a program until the machine's next start or start."""
    _check_root()
    _there(who, name)
    unit = _unit_name(who, name)
    if _show_unit(unit).get("ActiveState") == "inactive":
        _say("stop", who, name, "nothing to do: it is stopped already")
        return 0
    _called("stop", unit)
    _quiet("reset-failed", unit)
    _say("stop", who, name, f"stopped, until the machine's next start or {AGAIN}")
    return 0


@_verb("start", _by_name)
def start(who, name):
    """Start a program that is stopped, or that keeps ending."""
    _check_root()
    _there(who, name)
    unit = _unit_name(who, name)
    if _show_unit(unit).get("ActiveState") == "active":
        _say("start", who, name, "nothing to do: it runs already")
        return 0
    _quiet("reset-failed", unit)
    try:
        _called("start", unit)
    except _Failed:
        try:
            meta = _parse_meta(_unit_path(who, name))
        except _Failed:
            meta = {}
        memory = meta.get("memory")
        if memory and _mount_failed(f"{memory.lstrip('/').replace('/', '-')}.mount"):
            raise _Failed(_memory_not_mounted(memory)) from None
        if _mount_failed():
            raise _Failed(NOT_MOUNTED) from None
        raise
    _say("start", who, name, _after_start(who, name))
    return 0


@_verb("restart", _by_name)
def restart(who, name):
    """Start a program anew."""
    _check_root()
    _there(who, name)
    unit = _unit_name(who, name)
    _quiet("reset-failed", unit)
    try:
        _called("restart", unit)
    except _Failed:
        try:
            meta = _parse_meta(_unit_path(who, name))
        except _Failed:
            meta = {}
        memory = meta.get("memory")
        if memory and _mount_failed(f"{memory.lstrip('/').replace('/', '-')}.mount"):
            raise _Failed(_memory_not_mounted(memory)) from None
        if _mount_failed():
            raise _Failed(NOT_MOUNTED) from None
        raise
    _say("restart", who, name, _after_start(who, name))
    return 0


@_verb("log", _by_name)
def log(who, name, lines):
    """Give the last lines of a program's output as they are."""
    _there(who, name)
    path = _output_of(who, name)
    try:
        with path.open("rb") as file:
            last = deque(file, maxlen=lines)
    except FileNotFoundError:
        last = deque()
    except OSError as error:
        raise _Failed(f"{_shown(path)} cannot be read: {error.strerror}") from None
    if not last:
        raise _Failed("it has written nothing yet", 0)
    sys.stdout.buffer.write(b"".join(last))
    sys.stdout.buffer.flush()
    return 0


@_verb("remove", _by_name)
def remove(who, name, dry_run):
    """Stop a program for good and take its unit away; its output is kept."""
    _check_root()
    _check_layered()
    unit_file = _there(who, name)
    meta = _parse_meta(unit_file)
    out_path = _output_of(who, name)
    if dry_run:
        _say("remove", who, name, f"would take away {_shown(unit_file)}: it would be stopped, and start with the machine no more")
        _say("remove", who, name, "--dry-run: nothing was changed")
        return 0
    unit = _unit_name(who, name)
    try:
        _called("disable", "--now", unit)
    except _Failed as failed:
        raise _Failed(f"{failed.words}; nothing was taken away") from None
    done = "it is stopped, and starts with the machine no more"
    try:
        unit_file.unlink()
    except OSError as error:
        raise _Failed(f"{_shown(unit_file)} cannot be taken away: {error.strerror}; {done}") from None
    _quiet("daemon-reload")
    _quiet("reset-failed", unit)
    _say("remove", who, name, f"took away {_shown(unit_file)}: {done}")
    memory = meta.get("memory")
    if memory:
        _say("remove", who, name, f"its output is kept until the machine's next stop: {_shown(out_path)}")
    else:
        _say("remove", who, name, f"its output is kept: {_shown(out_path)}")
    return 0
