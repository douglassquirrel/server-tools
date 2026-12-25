"""The server side of server-job: the sh scripts that are sent to the server, or run on it with --here. serverjob sends them and reads what they answer: lines that begin with @@NAME@@. PLAN.md, "server-job", says what it does."""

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
