"""server-job: a long run on the server, watched and stoppable: its server side (systemd-run transient units), the
reading of a run's state, and the verbs start, status, output, stop and list. PLAN.md, "server-job", says what it does.
"""

import json
import os
import shlex
import subprocess
import sys
from datetime import datetime

from servertools import servers

# Where a run's unit is (open question 131): a run started by an account that is not root and has linger is a unit in
# that account's own systemd manager, marked by $dir/$name.user-unit (the account's name). unit_state DIR NAME UNIT prints
# its state as `systemctl is-active` does: from its owner's own manager; as root, from the owner's manager; for anyone
# else, from its files (ended once its end is written, or once the machine has started again since it began).
UNIT_STATE = r"""
unit_state() {
  if [ -f "$1/$2.user-unit" ]; then
    u=$(cat "$1/$2.user-unit")
    if [ "$(id -un)" = "$u" ]; then
      XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" systemctl --user is-active "$3" 2>/dev/null
    elif [ "$(id -u)" = 0 ]; then
      systemctl --user --machine="$u@" is-active "$3" 2>/dev/null
    elif [ -f "$1/$2.end" ]; then
      echo inactive
    elif [ "$(expr "$(cat "$1/$2.started" 2>/dev/null)" \< \
        "$(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)")" = 1 ]; then
      echo inactive
    else
      echo active
    fi
  else
    systemctl is-active "$3" 2>/dev/null
  fi
}
"""

# What a unit made by root runs: it opens the log itself, as the account, and becomes the program. systemd would open a log named in the unit as root.
IN_THE_LOG = 'exec >> "$1" 2>&1 || exit 1; shift; exec "$@"'

START = r"""set -u
who=$1 name=$2 limit=$3 grace=$4 user=$5
shift 5
dir=/data/work/$who/jobs
unit=server-job-$who-$name
""" + UNIT_STATE + r"""
if [ "$(unit_state "$dir" "$name" "$unit")" = active ]; then
  echo "@@already@@ $(cat "$dir/$name.started" 2>/dev/null)"
  exit 0
fi
# The folder of the runs is the account's own, and this runs as root, who would follow any link that lies in it: root makes the folder and the unit, and all that is written in the folder is written as the account.
[ ! -L "$dir" ] || { echo "$dir is a link: no run is started through one" >&2; exit 3; }
mkdir -p "$dir" || exit 3
chown -h "$user" "$dir" || exit 3
# Whoever owns a folder with a release in it can put another in its place: there the account gets only the folder of its runs.
if [ ! -e "/data/work/$who/releases" ] && [ ! -L "/data/work/$who/current" ]; then chown -h "$user" "/data/work/$who" || exit 3; fi
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
runuser -u "$user" -- sh -s "$dir" "$name" "$now" <<'FILES' || exit 3
dir=$1 name=$2 now=$3
if [ -f "$dir/$name.started" ]; then
  was=$(tr -d ':' < "$dir/$name.started")
  for part in log end stopped started user-unit; do
    [ -e "$dir/$name.$part" ] && mv "$dir/$name.$part" "$dir/$name-$was.$part"
  done
fi
rm -f "$dir/$name.started" "$dir/$name.end.sh"
cat > "$dir/$name.end.sh" <<HOOK || exit 1
#!/bin/sh
printf '@@result@@ %s\n@@code@@ %s\n@@status@@ %s\n@@ended@@ %s\n' "\$SERVICE_RESULT" "\$EXIT_CODE" "\$EXIT_STATUS" "\$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$dir/$name.end"
HOOK
echo "$now" > "$dir/$name.started"
FILES
systemd-run --quiet --unit "$unit" --collect --expand-environment=no --uid "$user" \
  --property=RuntimeMaxSec="$limit" --property=TimeoutStopSec="$grace" --property=KillMode=control-group \
  --property=WorkingDirectory="/data/work/$who" \
  --property=ExecStopPost="/bin/sh $dir/$name.end.sh" \
  -- /bin/sh -c '""" + IN_THE_LOG + r"""' sh "$dir/$name.log" "$@" || { rm -f "$dir/$name.started"; exit 4; }
echo "@@started@@ $now"
"""

# START for an account that is not root and has linger: the run is a unit in the account's own systemd manager, made
# with no sudo and nothing as root; its folders are the account's own already (open question 131).
START_USER = r"""set -u
who=$1 name=$2 limit=$3 grace=$4 user=$5
shift 5
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
dir=/data/work/$who/jobs
unit=server-job-$who-$name
""" + UNIT_STATE + r"""
if [ "$(unit_state "$dir" "$name" "$unit")" = active ] || systemctl --user is-active --quiet "$unit"; then
  echo "@@already@@ $(cat "$dir/$name.started" 2>/dev/null)"
  exit 0
fi
mkdir -p "$dir" || exit 3
if [ -f "$dir/$name.started" ]; then
  was=$(tr -d ':' < "$dir/$name.started")
  for part in log end stopped started user-unit; do
    [ -e "$dir/$name.$part" ] && mv "$dir/$name.$part" "$dir/$name-$was.$part"
  done
fi
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
cat > "$dir/$name.end.sh" <<HOOK
#!/bin/sh
printf '@@result@@ %s\n@@code@@ %s\n@@status@@ %s\n@@ended@@ %s\n' "\$SERVICE_RESULT" "\$EXIT_CODE" "\$EXIT_STATUS" "\$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$dir/$name.end"
HOOK
echo "$now" > "$dir/$name.started"
echo "$user" > "$dir/$name.user-unit"
systemd-run --user --quiet --unit "$unit" --collect --expand-environment=no \
  --property=RuntimeMaxSec="$limit" --property=TimeoutStopSec="$grace" --property=KillMode=control-group \
  --property=WorkingDirectory="/data/work/$who" \
  --property=StandardOutput="append:$dir/$name.log" --property=StandardError="append:$dir/$name.log" \
  --property=ExecStopPost="/bin/sh $dir/$name.end.sh" -- "$@" \
  || { rm -f "$dir/$name.started" "$dir/$name.user-unit"; exit 4; }
echo "@@started@@ $now"
"""

STATUS = r"""set -u
who=$1 name=$2
dir=/data/work/$who/jobs
""" + UNIT_STATE + r"""
echo "@@active@@ $(unit_state "$dir" "$name" "server-job-$who-$name")"
echo "@@started@@ $(cat "$dir/$name.started" 2>/dev/null)"
echo "@@stopped@@ $(cat "$dir/$name.stopped" 2>/dev/null)"
echo "@@boot@@ $(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)"
[ -f "$dir/$name.end" ] && cat "$dir/$name.end"
echo "@@end@@"
"""

STOP = r"""set -u
who=$1 name=$2
dir=/data/work/$who/jobs
unit=server-job-$who-$name
""" + UNIT_STATE + r"""
if [ "$(unit_state "$dir" "$name" "$unit")" != active ]; then echo "@@not-running@@"; exit 0; fi
if [ -f "$dir/$name.user-unit" ]; then
  u=$(cat "$dir/$name.user-unit")
  if [ "$(id -un)" = "$u" ]; then
    set -- env XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" systemctl --user
  elif [ "$(id -u)" = 0 ]; then
    set -- systemctl --user --machine="$u@"
  else
    echo "the run is in $u's own systemd manager: stop it as $u or as root" >&2; exit 5
  fi
else
  set -- systemctl
fi
note='rm -f "$1"; date -u +%Y-%m-%dT%H:%M:%SZ > "$1"'          # as the folder's owner: root would follow a link that lies there
if [ "$(id -u)" = 0 ]; then sudo="sudo "; runuser -u "$(stat -c %U "$dir")" -- sh -c "$note" sh "$dir/$name.stopped" & else sudo=; sh -c "$note" sh "$dir/$name.stopped" & fi
noting=$!          # written beside the stop, which waits for no disk
"$@" stop "$unit" || { echo "@@by-hand@@ $sudo$* stop $unit"; exit 4; }
wait "$noting" || echo "@@unnoted@@"
echo "@@stopped@@"
"""

OUTPUT = r"""set -u
log=/data/work/$1/jobs/$2.log
[ -f "$log" ] || { echo "@@no-log@@"; exit 0; }
if [ "$3" = all ]; then cat "$log"; else tail -n "$3" "$log"; fi
"""

LIST = r"""set -u
dir=/data/work/$1/jobs
""" + UNIT_STATE + r"""
echo "@@boot@@ $(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)"
for f in "$dir"/*.started; do
  [ -e "$f" ] || continue
  name=$(basename "$f" .started)
  case $name in *-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) continue ;; esac
  echo "@@run@@ $name"
  echo "@@active@@ $(unit_state "$dir" "$name" "server-job-$1-$name")"
  echo "@@started@@ $(cat "$f")"
  echo "@@stopped@@ $(cat "$dir/$name.stopped" 2>/dev/null)"
  [ -f "$dir/$name.end" ] && cat "$dir/$name.end"
done
echo "@@end@@"
"""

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
    if not S:
        return ("none", "no run of that name")
    if active in ("active", "activating", "deactivating", "reloading"):
        return ("running", f"running since {S}")
    if not result:
        return ("gone", f"gone: the server restarted while it ran, and nothing recorded its end (started {S})")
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
