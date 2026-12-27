"""server-boot: one program of a project's kept running from the machine's start, as a systemd unit of ours: added, looked at, stopped, started, and taken
away. On the machine itself. PLAN.md, Settled 155, says what it does; its groundwork is in serverbootbase.py, the program's log in serverbootlog.py."""
import json
import os
import re
import shlex
import sys
from collections import deque, namedtuple
from time import sleep
from types import SimpleNamespace

from servertools import plainfile, sandboxset, serverbootlog, serverbootroots
from servertools.serverbootbase import (
    PREFIX,
    _again,
    _by_name,
    _by_program,
    _called,
    _check_layered,
    _check_root,
    _check_sandbox,
    _fail,
    _Failed,
    _how_words,
    _line,
    _listed,
    _memory_not_mounted,
    _mount_failed,
    _not_mounted,
    _output_of,
    _output_path,
    _parse_meta,
    _passed_over,
    _quiet,
    _refused,
    _say,
    _show_unit,
    _shown,
    _there,
    _unit_name,
    _unit_path,
    _verb,
    _why_not,
)
from servertools.serverbootlog import IN_THE_LOG

# What add is given: env is a list of "KEY=VALUE", stop_wait whole seconds, argv the program's whole path and its arguments.
Program = namedtuple("Program", "who name user folder env stop_wait argv sandbox log_group only_if not_if", defaults=(None, None, None, None))

STOP_WAIT = 30          # seconds that a program is given to end, where add is not told
ESCAPES = {"\\": "\\\\", '"': '\\"', "%": "%%", "\n": "\\n", "\t": "\\t"}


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


def _unquoted(word):
    """What _quote was given for this word of a unit's line, without its double quotes."""
    names = {written[1]: char for char, written in ESCAPES.items() if written.startswith("\\")}

    def plain(found):
        mark = found.group(1)
        if mark is None:
            return "%"
        return chr(int(mark[1:], 16)) if len(mark) == 3 else names[mark]
    return re.sub(r'\\(x[0-9a-f]{2}|[\\"nt])|%%', plain, word)


def _env_of(unit_text):
    """The variables that add was given, as KEY=VALUE: they stand in the unit's own lines only."""
    return [_unquoted(line[len('Environment="'):-1]) for line in unit_text.splitlines()
            if line.startswith('Environment="') and not line.startswith(f'Environment="{serverbootlog.VARIABLE}=')]


def _given_too(unit_text, meta):
    """What add was given beside the account, the folder, the sandbox and the program, as it is typed: --stop-wait too stands in the unit's own lines only. "" if nothing."""
    words = [word for item in _env_of(unit_text) for word in ("--env", item)]
    for line in unit_text.splitlines():
        if line.startswith("TimeoutStopSec=") and line != f"TimeoutStopSec={STOP_WAIT}":
            words += ["--stop-wait", f"{line.partition('=')[2]}s"]
    for key, flag in (("log_group", "--log-group"), ("only_if", "--only-if-exists"), ("not_if", "--not-if-exists")):
        if meta.get(key):
            words += [flag, meta[key]]
    return shlex.join(words)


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
    if program.not_if:
        meta["not_if"] = program.not_if
    requires = "RequiresMountsFor=/data/work" + (f" {sset.memory}" if sset else "")
    lines = [f"{PREFIX}{json.dumps(meta)}", "# Written by server-tools' server-boot add: take it away with server-boot remove.", "[Unit]",
             f"Description=server-boot: {program.who}/{program.name}", requires]
    if program.only_if:
        lines.append(f"ConditionPathExists={program.only_if}")
    if program.not_if:
        lines.append(f"ConditionPathExists=!{program.not_if}")
    env = [*program.env, f"{serverbootlog.VARIABLE}={_shown(_output_path(program, sset))}"]         # ours is last, so it counts
    lines.extend(["StartLimitIntervalSec=60", "StartLimitBurst=5", "", "[Service]", f"User={program.user}",
                  f"WorkingDirectory={program.folder.replace('%', '%%')}", *(f"Environment={_quote(item)}" for item in env),
                  f"ExecStart={' '.join(_quote(word, dollar=True) for word in ['/bin/sh', '-c', IN_THE_LOG, 'sh', *program.argv])}", "Restart=always", "RestartSec=5",
                  f"TimeoutStopSec={program.stop_wait}"])
    if program.log_group:
        lines.append("UMask=0027")
    if sset:
        lines.extend(sandboxset.properties(sset))
    lines.extend(["StandardOutput=journal", "StandardError=inherit", "", "[Install]", "WantedBy=multi-user.target", ""])
    return "\n".join(lines)


def _write(program, unit_file, text, sset=None):
    """Write the unit, hand its log over to the program's account, and have systemd start it; the unit is taken back if that fails."""
    try:
        unit_file.write_text(text, encoding="utf-8")
    except OSError as error:
        raise _Failed(f"{_shown(unit_file)} cannot be written: {error.strerror}; nothing was changed") from None
    try:
        serverbootlog.hand_over(program, _output_path(program, sset), in_memory=bool(sset))
    except _Failed as failed:
        unit_file.unlink()
        raise _Failed(f"{failed.words}; the unit was taken back, so nothing is changed") from None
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
        words, running = _how_words(fields, _again(who, name))
    except _Failed as failed:
        raise _Failed(f"{failed.words}; it was added: look again with status" if added else failed.words) from None
    if not running:
        if _passed_over(fields):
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
        raise _refused(f"it is there already: {_line('restart', '--who', program.who, '--name', program.name)} starts it anew; to change it, remove it first")
    _why_not(program)
    sset = _check_sandbox(program) if program.sandbox else None
    serverbootroots.check(program, _output_path(program, sset), in_memory=bool(sset))
    if not sset:
        serverbootlog.check_neighbours(program, _output_path(program, sset))
        serverbootlog.check_folders(program, _output_path(program, sset))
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


def list_all(who):
    """Say how each program added is; the exit code."""
    found = _listed(who)
    if not found:
        print(f"server-boot: list: no program {f'of {who} ' if who else ''}is added")
        return 0
    for project, name in found:
        try:
            _say("list", project, name, _how_words(_show_unit(_unit_name(project, name)), _again(project, name))[0])
        except _Failed as failed:
            return _fail("list", project, name, failed.words, failed.code)
    return 0


def _say_who_could_change(who, name, meta, env, log):
    """Of a program that runs as root itself: whether another account could change what it runs. `add` refuses that; the unit may be older, or a folder have been given away since."""
    program = SimpleNamespace(user=meta["user"], argv=meta["program"], folder=meta["folder"], env=env)
    if not serverbootroots.runs_as_root(program):
        return
    if os.geteuid() != 0:          # what is the asker's own would count as root's
        _say("status", who, name, "it runs as root: asked by root, this says whether another account could change what it runs")
        return
    why = serverbootroots.why_not(program, log, bool(meta.get("memory")))
    if why:
        _say("status", who, name, f"NOT SAFE: {why}. Then remove it here and add it so")


@_verb("status", _by_name)
def status(who, name):
    """Say how a program is, and whether it starts with the machine; 0 only if it runs and does."""
    meta = _parse_meta(_there(who, name))
    fields = _show_unit(_unit_name(who, name))
    words, running = _how_words(fields, _again(who, name))
    memory = meta.get("memory")
    mem_failed = memory and _mount_failed(f"{memory.lstrip('/').replace('/', '-')}.mount")
    work_failed = _mount_failed()
    if not running:
        if mem_failed:
            words = f"not running: {_memory_not_mounted(memory, who, name)}"
        elif work_failed:
            words = f"not running: {_not_mounted(who, name)}"
    enabled = fields.get("UnitFileState", "") == "enabled"
    _say("status", who, name, words)
    if enabled:
        _say("status", who, name, f"starts with the machine, as {meta['user']}, in {meta['folder']}: {shlex.join(meta['program'])}")
    else:
        _say("status", who, name, f"does NOT start with the machine (systemd says {fields.get('UnitFileState', '')}): remove it and add it again")
    unit_text = _unit_path(who, name).read_text(encoding="utf-8")
    too = _given_too(unit_text, meta)
    if too:
        _say("status", who, name, f"to add it again as it is, give it too: {too}")
    sandbox = meta.get("sandbox")
    if sandbox:
        _say("status", who, name, f"sandboxed by {sandbox}: it may write only in the memory disk {memory} and where its set allows")
    out_path = _output_of(who, name)
    if memory:
        _say("status", who, name, f"its output goes to {_shown(out_path)} (memory: gone when the machine stops)")
    else:
        _say("status", who, name, f"its output goes to {_shown(out_path)}")
    if serverbootlog.is_opened_as_root(_unit_path(who, name)):
        _say("status", who, name, serverbootlog.AS_ROOT)
    _say_who_could_change(who, name, meta, _env_of(unit_text), out_path)
    if running and enabled:
        return 0
    if not running and _passed_over(fields):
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
    _say("stop", who, name, f"stopped, until the machine's next start or {_again(who, name)}")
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
            raise _Failed(_memory_not_mounted(memory, who, name)) from None
        if _mount_failed():
            raise _Failed(_not_mounted(who, name)) from None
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
            raise _Failed(_memory_not_mounted(memory, who, name)) from None
        if _mount_failed():
            raise _Failed(_not_mounted(who, name)) from None
        raise
    _say("restart", who, name, _after_start(who, name))
    return 0


@_verb("log", _by_name)
def log(who, name, lines):
    """Give the last lines of a program's output as they are."""
    _there(who, name)
    path = _output_of(who, name)
    try:
        with open(plainfile.open_plain(path), "rb") as file:          # the account's: a link in its place would have root show any file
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
