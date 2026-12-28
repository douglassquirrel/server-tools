"""server-job: a long run on the server, watched and stoppable: its server side (systemd-run transient units), the
reading of a run's state, and the verbs start, status, output, stop and list. PLAN.md, "server-job", says what it does.
"""

import json
import os
import shlex
import subprocess
import sys
from datetime import datetime

from servertools import drivemarks, servers
from servertools.serverjobscripts import LIST, OUTPUT, START, START_USER, STATUS, STOP

TIME_LIMIT = 60
STOP_TIME_LIMIT = 900
LINGER = "/var/lib/systemd/linger"   # an account with a file here keeps its own systemd manager when not signed in


def own_manager(server, run_as=None):
    """Whether a run goes in the account's own systemd manager (open question 131): server-job --here, run by an
    account that is not root and has linger, for itself (no --run-as of another). Its user manager outlives its sign-ins
    only with linger, so an account without it keeps the system unit through sudo, as before."""
    user = server["user"]
    return (bool(server.get("here")) and user != "root" and run_as in (None, user)
            and os.path.exists(os.path.join(LINGER, user)))


class JobError(Exception):
    def __init__(self, message, code):
        self.message = message
        self.code = code


def _ask_here(server, script, args, as_root, limit, name):
    program = ["sh", "-s"] + args
    used_sudo = False
    if as_root and server["user"] != "root":
        program = ["sudo", "-n"] + program
        used_sudo = True

    try:
        result = subprocess.run(program, input=script, capture_output=True, text=True, timeout=limit, check=False)
    except subprocess.TimeoutExpired:
        raise JobError(f"server-job: {name} did not answer within {limit:g} seconds: see server-job --here status", 241)
    except OSError as e:
        raise JobError(f"server-job: {name}: {program[0]} could not be started: {e.strerror}", 241)

    if used_sudo and result.returncode == 1 and "password" in result.stderr:
        raise JobError(f"server-job: {name}: this needs root, and sudo asks for a password: run it as root, or give "
                       f"{server['user']} sudo without a password", 241)

    last_line = "it said nothing"
    if result.stderr:
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        if lines:
            last_line = lines[-1].strip()
    return result.returncode, result.stdout, last_line


def _ask(settings, server, script, args, as_root=False, limit=None, name="", verb_name=""):
    if limit is None:
        limit = TIME_LIMIT

    if server.get("here"):
        return _ask_here(server, script, args, as_root, limit, name)

    command = servers.remote(["sh", "-s"] + args)
    if as_root and server["user"] != "root":
        command = "sudo -n " + command

    argv = servers.ssh_argv(settings, server, command)

    try:
        result = subprocess.run(argv, input=script, capture_output=True, text=True, timeout=limit, check=False)
    except subprocess.TimeoutExpired:
        raise JobError(f"server-job: {name} did not answer within {limit:g} seconds: see server-job status", 203)

    if result.returncode == 255:
        raise JobError(f"server-job: {name} is not answering over ssh: it may be stopped, starting, or unreachable "
                       "from here: see server-job status", 203)
    if result.returncode == servers.NOT_FIRST:
        raise JobError(f"server-job: {name}: {drivemarks.refusal(result.stderr) or 'nothing is to be done there now'}", servers.NOT_FIRST)

    last_line = "it said nothing"
    if result.stderr:
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        if lines:
            last_line = lines[-1].strip()
    return result.returncode, result.stdout, last_line


def read_status(text):
    facts = {key: "" for key in ("active", "started", "stopped", "boot", "result", "code", "status", "ended")}
    for line in text.splitlines():
        if line.startswith("@@") and "@@" in line[2:]:
            key_part, _, value = line.partition(" ")
            key = key_part[2:-2]
            if key in facts:
                facts[key] = value.strip()
    return facts


def read_list(text):
    boot = ""
    runs = []
    current_run_name = None
    current_facts_lines = []

    for line in text.splitlines():
        if line.startswith("@@boot@@"):
            boot = line.split(None, 1)[1].strip() if len(line.split()) > 1 else ""
        elif line.startswith("@@run@@"):
            if current_run_name is not None:
                facts = read_status("\n".join(current_facts_lines))
                facts["boot"] = boot
                runs.append((current_run_name, facts))
            parts = line.split(None, 1)
            current_run_name = parts[1].strip() if len(parts) > 1 else ""
            current_facts_lines = []
        elif current_run_name is not None:
            current_facts_lines.append(line)

    if current_run_name is not None:
        facts = read_status("\n".join(current_facts_lines))
        facts["boot"] = boot
        runs.append((current_run_name, facts))

    return boot, runs


def _describe_end(facts):
    E = facts["ended"]
    S = facts["started"]
    code = facts["code"]
    status = facts["status"]
    result = facts["result"]
    stopped = facts["stopped"]
    boot = facts["boot"]
    if code == "exited":
        return ("ended", f"ended {E} with exit {status} (started {S})")
    if stopped:
        return ("stopped", f"ended {E} by stop (started {S})")
    if result == "timeout":
        return ("limit", f"ended {E} at its limit (started {S})")
    if status == "TERM" and boot:
        try:
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            dt_ended = datetime.strptime(E, fmt)
            dt_boot = datetime.strptime(boot, fmt)
            delta = (dt_boot - dt_ended).total_seconds()
            if 0 <= delta <= 60:
                return ("restarted", f"ended {E} when the server restarted (started {S})")
        except ValueError:
            pass
    return ("signal", f"ended {E} by signal {status} (started {S})")


def describe(facts):
    S = facts.get("started", "")
    active = facts.get("active", "")
    result = facts.get("result", "")
    if active in ("active", "activating", "deactivating", "reloading"):
        return ("running", f"running since {S}" if S else "running, since when is not known")
    if active == "not-known":
        return ("unknown", f"not known whether it runs: the systemd that it was started in does not answer, and its end is not written (started {S})" if S
                else "not known whether a run of that name goes: systemd does not answer")
    if not S:
        return ("none", "no run of that name")
    if not result:
        if S < facts.get("boot", ""):          # both as 2026-12-25T10:00:00Z, by the server's own clock
            return ("gone", f"gone: the server restarted while it ran, and nothing recorded its end (started {S})")
        return ("gone", f"gone: it runs no more, and nothing recorded its end, though the server has not restarted since: was its disk full? (started {S})")
    return _describe_end(facts)


def read_run(settings, server, name, who, job):
    rc, out, last = _ask(settings, server, STATUS, [who, job], as_root=False, name=name)
    if rc != 0 and rc != 255:
        raise JobError(f"server-job: {name}: {who}/{job}: the read failed on the server (exit {rc}): {last}", 241)
    return read_status(out)


def _parse_start_answer(out):
    for line in out.splitlines():
        if line.startswith("@@already@@"):
            val = line.split(None, 1)[1].strip() if len(line.split()) > 1 else ""
            return "already", val
        if line.startswith("@@started@@"):
            val = line.split(None, 1)[1].strip() if len(line.split()) > 1 else ""
            return "started", val
    return "error", ""


def start(settings, server, name, who, job, limit, grace, argv, dry_run=False, run_as=None):
    """Start the job on the server, optionally as a specific user."""
    program = shlex.join(argv)
    prefix = f"server-job: {name}: {who}/{job}: "
    mine = own_manager(server, run_as)
    if dry_run:
        extra = f", as {run_as}" if run_as else ""
        extra += f", in {server['user']}'s own systemd manager" if mine else ""
        msg = f"would start, limit {limit:g}s, grace {grace:g}s{extra}: {program}; nothing was started"
        print(prefix + msg)
        return 0
    user = run_as if run_as else server["user"]
    args = [who, job, str(int(limit)), str(int(grace)), user] + argv
    try:
        rc, out, last = _ask(settings, server, START_USER if mine else START, args, as_root=not mine, name=name)
    except JobError as e:
        print(e.message, file=sys.stderr)
        return e.code
    if rc != 0:
        print(prefix + f"the start failed on the server (exit {rc}): {last}", file=sys.stderr)
        return 241
    kind, val = _parse_start_answer(out)
    if kind == "already":
        print(prefix + f"a run of it is going since {val}: nothing was started", file=sys.stderr)
        return 240
    if kind == "started":
        print(prefix + f"started {val}, limit {limit:g}s: {program}")
        print("server-job: a planned or an unattended stop of this server does not come before this run has ended, at the latest at its limit", file=sys.stderr)
        return 0
    print(prefix + "start failed unexpectedly", file=sys.stderr)
    return 241


def status(settings, server, name, who, job, as_json=False):
    prefix = f"server-job: {name}: {who}/{job}: "
    try:
        facts = read_run(settings, server, name, who, job)
    except JobError as e:
        print(e.message, file=sys.stderr)
        return e.code
    state, words = describe(facts)
    if as_json:
        exit_val = int(facts["status"]) if facts["code"] == "exited" else None
        signal_val = facts["status"] if facts["code"] in ("killed", "dumped") else None
        obj = {"who": who, "name": job, "state": state, "started": facts["started"] or None,
               "ended": facts["ended"] or None, "exit": exit_val, "signal": signal_val,
               "stopped": facts["stopped"] or None}
        print(json.dumps(obj))
        return 242 if state == "none" else 0
    if state == "none":
        print(prefix + words, file=sys.stderr)
        return 242
    print(prefix + words)
    return 0


def output(settings, server, name, who, job, lines):
    prefix = f"server-job: {name}: {who}/{job}: "
    try:
        rc, out, last = _ask(settings, server, OUTPUT, [who, job, str(lines)], as_root=False, name=name)
    except JobError as e:
        print(e.message, file=sys.stderr)
        return e.code

    if rc != 0:
        print(prefix + f"the read failed on the server (exit {rc}): {last}", file=sys.stderr)
        return 241

    if out.strip() == "@@no-log@@":
        print(prefix + "no run of that name", file=sys.stderr)
        return 242

    sys.stdout.write(out)
    return 0


def stop(settings, server, name, who, job, dry_run=False):
    prefix = f"server-job: {name}: {who}/{job}: "
    if dry_run:
        try:
            facts = read_run(settings, server, name, who, job)
        except JobError as e:
            print(e.message, file=sys.stderr)
            return e.code
        state, words = describe(facts)
        if state == "unknown":
            print(prefix + f"{words}; a stop now would fail; nothing was stopped", file=sys.stderr)
            return 241
        if state == "running":
            print(prefix + f"would stop it ({words}); nothing was stopped")
        else:
            print(prefix + "not running: nothing to stop")
        return 0
    try:
        rc, out, last = _ask(settings, server, STOP, [who, job], as_root=not own_manager(server),
                             limit=STOP_TIME_LIMIT, name=name)
    except JobError as e:
        print(e.message, file=sys.stderr)
        return e.code
    if rc != 0:
        by_hand = [line[len("@@by-hand@@ "):] for line in out.splitlines() if line.startswith("@@by-hand@@ ")]
        print(prefix + f"the stop failed on the server (exit {rc}): {last}" + (f" To stop it by hand, on the server: {by_hand[0]}" if by_hand else ""), file=sys.stderr)
        return 241
    if "@@not-running@@" in out:
        print(prefix + "not running: nothing to stop")
        return 0
    print(prefix + "stopped")
    if "@@unnoted@@" in out:
        print(prefix + f"that it was stopped by hand could not be written down ({last}): status will not say so", file=sys.stderr)
    return 0


def list_runs(settings, server, name, who):
    prefix = f"server-job: {name}: {who}: "
    try:
        rc, out, last = _ask(settings, server, LIST, [who], as_root=False, name=name)
    except JobError as e:
        print(e.message, file=sys.stderr)
        return e.code

    if rc != 0:
        print(prefix + f"the read failed on the server (exit {rc}): {last}", file=sys.stderr)
        return 241

    _, runs = read_list(out)
    if not runs:
        print(prefix + "no runs")
        return 0
    for job_name, facts in runs:
        _, words = describe(facts)
        print(f"server-job: {name}: {who}/{job_name}: {words}")
    return 0
