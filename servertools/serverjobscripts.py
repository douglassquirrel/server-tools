"""The server side of server-job: the sh scripts that are sent to the server, or run on it with --here. serverjob sends them and reads what they answer: lines that begin with @@NAME@@. PLAN.md, "server-job", says what it does.

The folder of the runs, /data/work/WHO/jobs, is often an account's own, and START and STOP run as root. An account can put a link, or a file of its own, in the place of any name there, or its whole folder in the place of that one. So root runs no file of it,
and reads and writes there only as its owner."""
from servertools.rootsown import SAYS_ROOTS, WAY_SH

# work, above: the folder that holds all projects, /data/work, and the one that holds it. owner: the account that could change what lies in the folder of the runs $dir of the project's folder $top, by its own folder or one above it, or root if no other could. places: those folders; links are followed, and where one is on the way, all that way counts.
# as_owner COMMAND: run it as that account where root would run it. show FILE: its text, nothing if it is not there; never through a link, as one may have been left in a folder that is root's now.
AS_ITS_OWNER = WAY_SH + r"""
owner=root; work=${top%/*}; above=${work%/*}
places="$above
$work
$top
$dir"
[ "$(readlink -f "$dir")" = "$dir" ] || places="$places
$(way "$dir")"
while IFS= read -r folder; do
  theirs=$(stat -L -c %U "$folder" 2>/dev/null) || continue
  if [ "$theirs" != root ]; then owner=$theirs; break; fi
done <<PLACES
$places
PLACES
as_owner() { if [ "$(id -u)" = 0 ] && [ "$owner" != root ]; then runuser -u "$owner" -- "$@"; else "$@"; fi; }
show() { if [ -f "$1" ] && [ ! -L "$1" ]; then as_owner cat "$1" 2>/dev/null; fi; }
"""

# For the scripts that only read: a folder that cannot be read is not one that holds nothing.
KNOWN_OWNER = r"""
if [ "$(id -u)" = 0 ] && ! id "$owner" >/dev/null 2>&1; then
  echo "$dir belongs to an account that has no name here, and root reads nothing in it: read it as its owner" >&2; exit 3
fi
"""

# Where a run's unit is (open question 131): a run started by an account that is not root and has linger is a unit in that account's own systemd manager, marked by $dir/$name.user-unit (the account's name); any other is a unit of the machine's own systemd.
# The mark is the account's to write, so the machine's own systemd is asked first, and as root the mark counts only where a folder on the way is that account's own.
# whose_managers NAME: for root, the accounts in whose systemd manager the run may be: the owner of the folder of the runs, and that one.
# unit_state NAME UNIT prints the state as `systemctl is-active` does. A systemd that does not answer prints nothing, which is never taken for "inactive": then it goes by the files (ended once its end is written, or once the machine has started again since it began), and so
# for a run in the manager of another account, which only root may ask. If the files do not say either, that is "not-known", or "active" for whoever may not ask.
UNIT_STATE = r"""
NOT_KNOWN="whether a run of that name goes is not known: the systemd that it was started in does not answer"
is_going() { case $1 in active|activating|deactivating|reloading) ;; *) return 1 ;; esac; }
whose_managers() {
  near=$(stat -L -c %U "$dir" 2>/dev/null); marked=$(show "$dir/$1.user-unit")
  [ "$near" = root ] || echo "$near"
  case $marked in ""|root|"$near") return ;; esac
  for folder in "$top" "$work" "$above"; do
    if [ "$(stat -L -c %U "$folder" 2>/dev/null)" = "$marked" ]; then echo "$marked"; return; fi
  done
}
unit_state() {
  otherwise=not-known asked= silent=
  state=$(systemctl is-active "$2" 2>/dev/null)
  if is_going "$state"; then echo "$state"; return; fi
  [ -n "$state" ] || silent=yes
  if [ ! -f "$dir/$1.user-unit" ]; then
    if [ -z "$silent" ]; then echo "$state"; return; fi
  elif [ "$(id -u)" = 0 ]; then
    for u in $(whose_managers "$1"); do
      asked=yes state=$(systemctl --user --machine="$u@" is-active "$2" 2>/dev/null)
      if is_going "$state"; then echo "$state"; return; fi
      [ -n "$state" ] || silent=yes
    done
    [ -n "$(show "$dir/$1.user-unit")" ] || asked=yes          # a link, or an empty one, is no mark
    if [ -n "$asked" ] && [ -z "$silent" ]; then echo inactive; return; fi
  elif [ "$(id -un)" = "$(show "$dir/$1.user-unit")" ]; then
    state=$(XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" systemctl --user is-active "$2" 2>/dev/null)
    if [ -n "$state" ]; then echo "$state"; return; fi
  else
    otherwise=active
  fi
  began=$(show "$dir/$1.started")          # none is no time before the machine's start
  if [ -f "$dir/$1.end" ] || { [ -n "$began" ] && [ "$(expr "$began" \< \
      "$(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)")" = 1 ]; }; then
    echo inactive
  else
    echo "$otherwise"
  fi
}
"""

# What a unit made by root runs: it opens the log itself, as the account, and becomes the program. systemd would open a log named in the unit as root.
IN_THE_LOG = 'exec >> "$1" 2>&1 || exit 1; shift; exec "$@"'

# What systemd runs when a run has ended, as the run's account: it writes how that was in the file $1. The words stand in the unit itself, and no file of the folder is run. The unit gives them between single quotes, after a ":", which has systemd leave the $ to sh.
AT_THE_END = ('{ echo "@@result@@ $SERVICE_RESULT"; echo "@@code@@ $EXIT_CODE"; echo "@@status@@ $EXIT_STATUS"; echo "@@ended@@ $(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > "$1"')

# Run as the run's account, with DIR NAME NOW: every old name goes aside, links too, under the time of the run that it was of, or "before" the new one; then the new run's start is written.
NEW_FILES = r"""dir=$1 name=$2 now=$3 was=
if [ -f "$dir/$name.started" ] && [ ! -L "$dir/$name.started" ]; then was=$(tr -d ':' < "$dir/$name.started"); fi
case $was in
  [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) ;;
  *) was=before-$(echo "$now" | tr -d ':') ;;
esac
for part in log end stopped started user-unit; do
  if [ -e "$dir/$name.$part" ] || [ -L "$dir/$name.$part" ]; then
    rm -f "$dir/$name-$was.$part"; mv "$dir/$name.$part" "$dir/$name-$was.$part" || exit 1
  fi
done
rm -f "$dir/$name.end.sh"          # an older release's
echo "$now" > "$dir/$name.started" || exit 1
"""

# Refused, before anything is changed: a run in a folder that a third account could change, by owning it or by a right to write in it (the account's own group may; an access rule that names a third account shows as a right of the folder's group: rootsown.py), and one that would give its account the folder in which another's run goes on writing.
WHOSE_FOLDERS = r"""
while IFS= read -r folder; do
  theirs=$(stat -L -c %U "$folder" 2>/dev/null) || continue
  case $theirs in
    root|"$user") continue ;;
    UNKNOWN) way="start it under another --who" ;;
    *) way="start it with --run-as $theirs, or under another --who" ;;
  esac
  case $folder in "$top"|"$dir") ;; *) way="start it with --run-as $theirs, or give that folder to root" ;; esac
  echo "$folder belongs to $theirs, who could put anything in the place of what $user's run writes there: $way" >&2; exit 3
done <<PLACES
$places
PLACES
while IFS= read -r folder; do
  facts=$(stat -L -c '%U %G %A' "$folder" 2>/dev/null) || continue
  group=${facts#* }; group=${group%% *}
  case ${facts##* } in
    ????????w*) may=everybody ;;
    ?????w*) case $group in root) may="the group root, or an account that an access rule (setfacl) names" ;; "$(id -gn "$user")") continue ;; *) may="the group $group" ;; esac ;;
    *) continue ;;
  esac
  echo "$folder may be written in by $may, who could put anything in the place of what $user's run writes there; first: sudo chmod go-w $folder" >&2; exit 3
done <<PLACES
$places
PLACES
other=$(systemctl show --property=Id,User,WorkingDirectory,ActiveState "server-job-$who-*.service" 2>/dev/null | awk -v top="$top" -v user="$user" '
  function look() { if (of["WorkingDirectory"] == top && of["User"] != user && of["ActiveState"] ~ /^(active|activating|deactivating|reloading)$/) { sub(/\.service$/, "", of["Id"]); print of["Id"] ", a run of " of["User"] "\047s"; exit } }
  $0 == "" { look(); split("", of); next }
  { at = index($0, "="); of[substr($0, 1, at - 1)] = substr($0, at + 1) }
  END { look() }' | head -1)
if [ -n "$other" ]; then
  echo "$other, goes in $dir, which would be $user's then: start it once that has ended, or under another --who" >&2; exit 3
fi
"""


def _one_at_a_time(folder, sudo=""):
    """From the first look to the end one start of a name at a time: a second one would else put the first's files aside, and take its marks away. The lock is gone with this shell. Whoever can open a file can lock it, so no other account can open this one."""
    return f"""
mask=$(umask); umask 077
exec 9> "{folder}/server-job-$who-$name.lock" || exit 3
umask "$mask"
flock -w 30 9 || {{ echo "another start of that name is at work: look at its status; if that shows none, see who holds the lock: {sudo}lslocks | grep server-job" >&2; exit 3; }}
"""


# Before anything is made: a run that is started once the machine was asked to shut down is cut off within minutes. systemd takes the file away when the shutdown is called off. One that only warns (`shutdown -k`) looks the same there, and is over by itself.
NOT_WHILE_STOPPING = r"""
if [ -e /run/systemd/shutdown/scheduled ]; then
  case $(cat /run/systemd/shutdown/scheduled) in *MODE=reboot*|*MODE=kexec*|*MODE=soft-reboot*) will=restart ;; *) will=stop ;; esac
  echo "this server is to $will soon, as was asked of it (shutdown): a run would be cut off, so nothing was started. See when: cat /run/systemd/shutdown/scheduled; to call it off, as root: shutdown -c" >&2; exit 3
fi
"""

START = r"""set -u
who=$1 name=$2 limit=$3 grace=$4 user=$5
shift 5
top=/data/work/$who
dir=$top/jobs
unit=server-job-$who-$name
""" + NOT_WHILE_STOPPING + _one_at_a_time("/run", "sudo ") + AS_ITS_OWNER + UNIT_STATE + r"""
state=$(unit_state "$name" "$unit")
if is_going "$state"; then
  echo "@@already@@ $(show "$dir/$name.started")"
  exit 0
fi
[ "$state" != not-known ] || { echo "$NOT_KNOWN" >&2; exit 3; }
for folder in "$top" "$dir"; do
  [ ! -L "$folder" ] || { echo "$folder is a link: no run is started through one" >&2; exit 3; }
done
""" + WHOSE_FOLDERS + r"""
is_roots() { case $(stat -L -c '%U %G %A' "$1") in """ + SAYS_ROOTS + r""") ;; *) false ;; esac; }
could_move_it() { [ -e "$1" ] && ! is_roots "$1"; }
could_lead_it() {          # any folder on the way but the project's own two, which are looked at by themselves
  while IFS= read -r place; do
    case $place in "$top"|"$dir"|"$(readlink -f "$top")"|"$(readlink -f "$dir")") continue ;; esac
    if could_move_it "$place"; then return 0; fi
  done <<PLACES
$places
PLACES
  return 1
}
if could_lead_it || { [ -e "$top" ] && [ "$(stat -c %U "$top")" != root ]; }; then
  # The account's own folder, or one that it could move away: it makes the folder of its runs itself, and is given nothing, as what lies there may have been put in that place by it.
  runuser -u "$user" -- mkdir -p "$dir" || { echo "$user cannot make $dir: give it $top, or start the run under another --who" >&2; exit 3; }
  [ "$(stat -c %U "$dir")" = "$user" ] || { echo "$dir is not $user's, in a folder that is: look at what lies in it, and move it aside first" >&2; exit 3; }
else
  # Only a folder that this start makes is given away whole. One of root's that was there may be the models', the logs' or a project's with a release in it: there the account gets only the folder of its runs.
  made=
  [ -d "$top" ] || { mkdir -p "$work" && mkdir "$top" && made=yes; } || exit 3
  mkdir -p "$dir" || exit 3
  chown -h "$user" "$dir" || exit 3
  [ -z "$made" ] || chown -h "$user" "$top" || exit 3
fi
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
runuser -u "$user" -- sh -s "$dir" "$name" "$now" <<'FILES' || exit 3
""" + NEW_FILES + r"""FILES
systemd-run --quiet --unit "$unit" --collect --expand-environment=no --uid "$user" \
  --property=RuntimeMaxSec="$limit" --property=TimeoutStopSec="$grace" --property=KillMode=control-group \
  --property=WorkingDirectory="$top" \
  --property=ExecStopPost=":/bin/sh -c '"'""" + AT_THE_END + r"""'"' sh $dir/$name.end" \
  -- /bin/sh -c '""" + IN_THE_LOG + r"""' sh "$dir/$name.log" "$@" || {
  state=$(unit_state "$name" "$unit")
  [ "$state" = not-known ] || is_going "$state" || runuser -u "$user" -- rm -f "$dir/$name.started"
  exit 4
}
echo "@@started@@ $now"
"""

# START for an account that is not root and has linger: the run is a unit in the account's own systemd manager, made
# with no sudo and nothing as root; its folders are the account's own already (open question 131).
START_USER = r"""set -u
who=$1 name=$2 limit=$3 grace=$4 user=$5
shift 5
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
top=/data/work/$who
dir=$top/jobs
unit=server-job-$who-$name
""" + NOT_WHILE_STOPPING + _one_at_a_time("$XDG_RUNTIME_DIR") + AS_ITS_OWNER + UNIT_STATE + r"""
state=$(unit_state "$name" "$unit")
if is_going "$state" || systemctl --user is-active --quiet "$unit"; then
  echo "@@already@@ $(show "$dir/$name.started")"
  exit 0
fi
[ "$state" != not-known ] || { echo "$NOT_KNOWN" >&2; exit 3; }
mkdir -p "$dir" || exit 3
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)
sh -s "$dir" "$name" "$now" <<'FILES' || exit 3
""" + NEW_FILES + r"""FILES
echo "$user" > "$dir/$name.user-unit"
systemd-run --user --quiet --unit "$unit" --collect --expand-environment=no \
  --property=RuntimeMaxSec="$limit" --property=TimeoutStopSec="$grace" --property=KillMode=control-group \
  --property=WorkingDirectory="$top" \
  --property=StandardOutput="append:$dir/$name.log" --property=StandardError="append:$dir/$name.log" \
  --property=ExecStopPost=":/bin/sh -c '"'""" + AT_THE_END + r"""'"' sh $dir/$name.end" -- "$@" || {
  state=$(systemctl --user is-active "$unit" 2>/dev/null)
  [ -z "$state" ] || is_going "$state" || rm -f "$dir/$name.started" "$dir/$name.user-unit"
  exit 4
}
echo "@@started@@ $now"
"""

STATUS = r"""set -u
who=$1 name=$2
top=/data/work/$who
dir=$top/jobs
""" + AS_ITS_OWNER + KNOWN_OWNER + UNIT_STATE + r"""
echo "@@active@@ $(unit_state "$name" "server-job-$who-$name")"
echo "@@started@@ $(show "$dir/$name.started")"
echo "@@stopped@@ $(show "$dir/$name.stopped")"
echo "@@boot@@ $(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)"
show "$dir/$name.end"
echo "@@end@@"
"""

STOP = r"""set -u
who=$1 name=$2
top=/data/work/$who
dir=$top/jobs
unit=server-job-$who-$name
""" + AS_ITS_OWNER + UNIT_STATE + r"""
state=$(unit_state "$name" "$unit")
[ "$state" != not-known ] || { echo "$NOT_KNOWN" >&2; exit 5; }
if ! is_going "$state"; then echo "@@not-running@@"; exit 0; fi
if is_going "$(systemctl is-active "$unit" 2>/dev/null)"; then
  set -- systemctl
elif [ "$(id -u)" = 0 ]; then
  for u in $(whose_managers "$name"); do
    if is_going "$(systemctl --user --machine="$u@" is-active "$unit" 2>/dev/null)"; then break; fi
  done
  set -- systemctl --user --machine="$u@"
else
  u=$(show "$dir/$name.user-unit")
  if [ "$(id -un)" = "$u" ]; then
    set -- env XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}" systemctl --user
  else
    echo "the run is in $u's own systemd manager: stop it as $u or as root" >&2; exit 5
  fi
fi
if [ "$(id -u)" = 0 ]; then sudo="sudo "; else sudo=; fi
as_owner sh -c 'rm -f "$1"; date -u +%Y-%m-%dT%H:%M:%SZ > "$1"' sh "$dir/$name.stopped" &
noting=$!          # written beside the stop, which waits for no disk
"$@" stop "$unit" || { echo "@@by-hand@@ $sudo$* stop $unit"; exit 4; }
wait "$noting" || echo "@@unnoted@@"
echo "@@stopped@@"
"""

OUTPUT = r"""set -u
top=/data/work/$1
dir=$top/jobs
log=$dir/$2.log
""" + AS_ITS_OWNER + KNOWN_OWNER + r"""
[ ! -L "$log" ] || { echo "$log is a link: it is not read" >&2; exit 3; }
[ -f "$log" ] || { echo "@@no-log@@"; exit 0; }
if [ "$3" = all ]; then as_owner cat "$log"; else as_owner tail -n "$3" "$log"; fi
"""

LIST = r"""set -u
top=/data/work/$1
dir=$top/jobs
""" + AS_ITS_OWNER + KNOWN_OWNER + UNIT_STATE + r"""
echo "@@boot@@ $(date -u -d "@$(awk '/^btime/{print $2}' /proc/stat)" +%Y-%m-%dT%H:%M:%SZ)"
for f in "$dir"/*.started; do
  [ -e "$f" ] || continue
  name=$(basename "$f" .started)
  case $name in *-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) continue ;; esac
  echo "@@run@@ $name"
  echo "@@active@@ $(unit_state "$name" "server-job-$1-$name")"
  echo "@@started@@ $(show "$f")"
  echo "@@stopped@@ $(show "$dir/$name.stopped")"
  show "$dir/$name.end"
done
echo "@@end@@"
"""
