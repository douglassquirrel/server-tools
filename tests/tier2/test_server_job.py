"""Tier 2: serverjob, server-job's verbs against an invented server (Miao task 77a; Settled 115; PLAN.md "server-job").
The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS) and keeps what each was sent. The five
scripts below are the server's side, proved on a test machine (13 December 2026) before they were written here (the run in
its own user manager, START_USER and unit_state, added 23 December 2026 for open question 131, then tried on Ning); the
answers are invented in the shape they gave there."""
import json
import shlex

import pytest
from test_server_log import NOT_ANSWERING, Answers, as_user

from servertools import serverjob, servers

# Where a run's unit is (open question 131, 23 December 2026): a run of an account with linger is in its own user
# manager, marked by NAME.user-unit; every script that asks systemd asks through unit_state.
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

BOOT = "2026-12-13T09:00:00Z"
T0 = "2026-12-13T18:00:35Z"
T1 = "2026-12-13T18:30:00Z"


def answer(active="inactive", started=T0, stopped="", boot=BOOT, end=None):
    """The status read's answer as the server prints it; end is (result, code, status, ended) or None."""
    text = f"@@active@@ {active}\n@@started@@ {started}\n@@stopped@@ {stopped}\n@@boot@@ {boot}\n"
    if end:
        text += "@@result@@ {}\n@@code@@ {}\n@@status@@ {}\n@@ended@@ {}\n".format(*end)
    return text + "@@end@@\n"


RUNNING = answer(active="active")
EXITED_3 = answer(end=("exit-code", "exited", "3", T1))
EXITED_0 = answer(end=("success", "exited", "0", T1))
STOPPED = answer(stopped="2026-12-13T18:29:58Z", end=("success", "killed", "TERM", T1))
AT_LIMIT = answer(end=("timeout", "killed", "TERM", T1))
RESTARTED = answer(boot="2026-12-13T18:30:20Z", end=("success", "killed", "TERM", T1))
SIGNAL = answer(end=("signal", "killed", "KILL", T1))
GONE = answer(boot="2026-12-13T19:00:00Z")
NONE = answer(started="")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


def server_of(site):
    settings = servers.read_settings(site.settings, "server-job")
    return settings, servers.check_server(settings, "gex", "server-job")


def said(*lines):
    return "".join(f"server-job: gex: {line}\n" for line in lines)


def command(site, number=0):
    return site.ssh_calls()[number][-1]


ARGV = ["/usr/bin/python3", "-u", "ctl.py", "--film", "a b"]


def start(site, argv=ARGV, **flags):
    settings, server = server_of(site)
    return serverjob.start(settings, server, "gex", "in-house-tools", "ctl", 3600, 30, argv, **flags)


def verb(site, function, *args, **flags):
    settings, server = server_of(site)
    return function(settings, server, "gex", "in-house-tools", "ctl", *args, **flags)


# ---- the scripts and the reading ----

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_scripts_are_the_ones_proved_on_the_test_machine():
    assert (serverjob.START, serverjob.STATUS, serverjob.STOP, serverjob.OUTPUT, serverjob.LIST) == (
        START, STATUS, STOP, OUTPUT, LIST)
    assert (serverjob.TIME_LIMIT, serverjob.STOP_TIME_LIMIT) == (60, 900)


def test_read_status_reads_each_line_and_passes_over_others():
    facts = serverjob.read_status(STOPPED + "noise\n")
    assert facts == {"active": "inactive", "started": T0, "stopped": "2026-12-13T18:29:58Z", "boot": BOOT,
                     "result": "success", "code": "killed", "status": "TERM", "ended": T1}


def test_read_status_of_nothing_gives_every_fact_empty():
    assert serverjob.read_status("") == {key: "" for key in
                                         ("active", "started", "stopped", "boot", "result", "code", "status", "ended")}


def test_read_list_gives_the_boot_and_each_run_in_order():
    text = (f"@@boot@@ {BOOT}\n@@run@@ done-1\n@@active@@ inactive\n@@started@@ {T0}\n@@stopped@@ \n"
            f"@@result@@ exit-code\n@@code@@ exited\n@@status@@ 1\n@@ended@@ {T1}\n"
            f"@@run@@ going\n@@active@@ active\n@@started@@ {T0}\n@@stopped@@ \n@@end@@\n")
    boot, runs = serverjob.read_list(text)
    assert boot == BOOT
    assert [name for name, _ in runs] == ["done-1", "going"]
    assert runs[0][1]["status"] == "1" and runs[0][1]["boot"] == BOOT
    assert runs[1][1]["active"] == "active" and runs[1][1]["ended"] == ""


@pytest.mark.parametrize("text, state, words", [
    (RUNNING, "running", f"running since {T0}"),
    (answer(active="deactivating"), "running", f"running since {T0}"),
    (EXITED_3, "ended", f"ended {T1} with exit 3 (started {T0})"),
    (EXITED_0, "ended", f"ended {T1} with exit 0 (started {T0})"),
    (STOPPED, "stopped", f"ended {T1} by stop (started {T0})"),
    (AT_LIMIT, "limit", f"ended {T1} at its limit (started {T0})"),
    (RESTARTED, "restarted", f"ended {T1} when the server restarted (started {T0})"),
    (SIGNAL, "signal", f"ended {T1} by signal KILL (started {T0})"),
    (answer(boot="2026-12-13T19:31:00Z", end=("success", "killed", "TERM", T1)), "signal",
     f"ended {T1} by signal TERM (started {T0})"),
    (GONE, "gone", f"gone: the server restarted while it ran, and nothing recorded its end (started {T0})"),
    (NONE, "none", "no run of that name"),
])
def test_describe_says_each_state(text, state, words):
    assert serverjob.describe(serverjob.read_status(text)) == (state, words)


# ---- start ----

def test_start_sends_the_program_and_its_arguments_each_as_given_and_says_it_started(site, answers, capfd):
    answers.call(1, f"@@started@@ {T0}\n")
    assert start(site) == 0
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: started {T0}, limit 3600s: "
                                       "/usr/bin/python3 -u ctl.py --film 'a b'"), "")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools", "ctl", "3600", "30", "root", *ARGV]
    assert answers.sent(1) == START


def test_start_as_another_user_goes_through_sudo_and_runs_as_that_user(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, f"@@started@@ {T0}\n")
    start(site, argv=["/bin/true"])
    assert shlex.split(command(site)) == ["sudo", "-n", "sh", "-s", "in-house-tools", "ctl", "3600", "30", "ubuntu",
                                          "/bin/true"]


def test_arguments_with_quotes_backslashes_newlines_dollars_and_non_ascii_arrive_unchanged(site, answers):
    awkward = ["/usr/bin/printf", "%s|\\n", "it's", 'say "hi"', "back\\slash", "two\nlines", "$HOME", "`date`",
               "</script>", "naïve café", ""]
    answers.call(1, f"@@started@@ {T0}\n")
    start(site, argv=awkward)
    assert shlex.split(command(site))[7:] == awkward


def test_start_of_a_name_already_going_is_240_and_starts_nothing(site, answers, capfd):
    answers.call(1, f"@@already@@ {T0}\n")
    assert start(site) == 240
    assert capfd.readouterr() == ("", said(f"in-house-tools/ctl: a run of it is going since {T0}: nothing was started"))


def test_a_start_that_fails_on_the_server_is_241(site, answers, capfd):
    answers.call(1, "", err="Failed to start transient service unit: Access denied\n\n", code=4)
    assert start(site) == 241
    assert capfd.readouterr() == ("", said("in-house-tools/ctl: the start failed on the server (exit 4): Failed to "
                                           "start transient service unit: Access denied"))


def test_a_start_that_fails_saying_nothing_says_so(site, answers, capfd):
    answers.call(1, "", code=3)
    assert start(site) == 241
    assert capfd.readouterr().err == said("in-house-tools/ctl: the start failed on the server (exit 3): it said "
                                          "nothing")


def test_start_with_dry_run_says_what_it_would_start_and_calls_nothing(site, answers, capfd):
    assert start(site, dry_run=True) == 0
    assert capfd.readouterr() == (said("in-house-tools/ctl: would start, limit 3600s, grace 30s: /usr/bin/python3 -u "
                                       "ctl.py --film 'a b'; nothing was started"), "")
    assert site.ssh_calls() == []


def test_start_not_answering_is_203(site, answers, capfd):
    answers.call(1, "", code=255)
    assert start(site) == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING.replace("server-setup", "server-job").replace(
        "; nothing was read.", ": see server-job status"))


def test_start_past_its_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverjob, "TIME_LIMIT", 0.3)
    answers.call(1, "", hang=True)
    assert start(site) == 203
    assert capfd.readouterr().err == "server-job: gex did not answer within 0.3 seconds: see server-job status\n"


# ---- status, output, list ----

@pytest.mark.parametrize("text, line", [
    (RUNNING, f"running since {T0}"),
    (EXITED_3, f"ended {T1} with exit 3 (started {T0})"),
    (STOPPED, f"ended {T1} by stop (started {T0})"),
])
def test_status_says_the_runs_state(site, answers, capfd, text, line):
    answers.call(1, text)
    assert verb(site, serverjob.status) == 0
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: {line}"), "")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools", "ctl"]
    assert answers.sent(1) == STATUS


def test_status_of_no_run_is_242(site, answers, capfd):
    answers.call(1, NONE)
    assert verb(site, serverjob.status) == 242
    assert capfd.readouterr() == ("", said("in-house-tools/ctl: no run of that name"))


def test_status_as_json_gives_the_facts_as_one_object(site, answers, capfd):
    answers.call(1, EXITED_3)
    assert verb(site, serverjob.status, as_json=True) == 0
    assert json.loads(capfd.readouterr().out) == {
        "who": "in-house-tools", "name": "ctl", "state": "ended", "started": T0, "ended": T1, "exit": 3,
        "signal": None, "stopped": None}


def test_status_as_json_of_a_stopped_run_and_of_no_run(site, answers, capfd):
    answers.call(1, STOPPED)
    answers.call(2, NONE)
    verb(site, serverjob.status, as_json=True)
    assert json.loads(capfd.readouterr().out) == {
        "who": "in-house-tools", "name": "ctl", "state": "stopped", "started": T0, "ended": T1, "exit": None,
        "signal": "TERM", "stopped": "2026-12-13T18:29:58Z"}
    assert verb(site, serverjob.status, as_json=True) == 242
    assert json.loads(capfd.readouterr().out) == {
        "who": "in-house-tools", "name": "ctl", "state": "none", "started": None, "ended": None, "exit": None,
        "signal": None, "stopped": None}


def test_a_status_read_that_fails_is_241(site, answers, capfd):
    answers.call(1, "", err="sh: 1: cannot open /proc/stat\n", code=2)
    assert verb(site, serverjob.status) == 241
    assert capfd.readouterr().err == said("in-house-tools/ctl: the read failed on the server (exit 2): sh: 1: cannot "
                                          "open /proc/stat")


@pytest.mark.parametrize("lines, wanted", [(20, "20"), (5, "5"), ("all", "all")])
def test_output_passes_on_the_log_as_it_comes(site, answers, capfd, lines, wanted):
    answers.call(1, "line 1\nline 2\nto stderr\n")
    assert verb(site, serverjob.output, lines) == 0
    assert capfd.readouterr() == ("line 1\nline 2\nto stderr\n", "")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools", "ctl", wanted]
    assert answers.sent(1) == OUTPUT


def test_output_of_no_run_is_242(site, answers, capfd):
    answers.call(1, "@@no-log@@\n")
    assert verb(site, serverjob.output, 20) == 242
    assert capfd.readouterr() == ("", said("in-house-tools/ctl: no run of that name"))


def test_list_says_each_run_in_a_line(site, answers, capfd):
    answers.call(1, f"@@boot@@ {BOOT}\n@@run@@ done-1\n@@active@@ inactive\n@@started@@ {T0}\n@@stopped@@ \n"
                    f"@@result@@ exit-code\n@@code@@ exited\n@@status@@ 1\n@@ended@@ {T1}\n"
                    f"@@run@@ going\n@@active@@ active\n@@started@@ {T0}\n@@stopped@@ \n@@end@@\n")
    settings, server = server_of(site)
    assert serverjob.list_runs(settings, server, "gex", "in-house-tools") == 0
    assert capfd.readouterr() == (said(f"in-house-tools/done-1: ended {T1} with exit 1 (started {T0})",
                                       f"in-house-tools/going: running since {T0}"), "")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools"]
    assert answers.sent(1) == LIST


def test_list_with_no_runs_says_so(site, answers, capfd):
    answers.call(1, f"@@boot@@ {BOOT}\n@@end@@\n")
    settings, server = server_of(site)
    assert serverjob.list_runs(settings, server, "gex", "in-house-tools") == 0
    assert capfd.readouterr() == (said("in-house-tools: no runs"), "")


# ---- stop ----

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_stops_a_running_run_as_root(site, answers, capfd):
    answers.call(1, "@@stopped@@\n")
    assert verb(site, serverjob.stop) == 0
    assert capfd.readouterr() == (said("in-house-tools/ctl: stopped"), "")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools", "ctl"]
    assert answers.sent(1) == STOP


def test_stop_as_another_user_goes_through_sudo(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, "@@stopped@@\n")
    verb(site, serverjob.stop)
    assert shlex.split(command(site)) == ["sudo", "-n", "sh", "-s", "in-house-tools", "ctl"]


def test_stop_of_a_run_not_running_says_so_and_is_0(site, answers, capfd):
    answers.call(1, "@@not-running@@\n")
    assert verb(site, serverjob.stop) == 0
    assert capfd.readouterr() == (said("in-house-tools/ctl: not running: nothing to stop"), "")


def test_a_stop_that_fails_on_the_server_is_241(site, answers, capfd):
    answers.call(1, "", err="Job for server-job-in-house-tools-ctl.service canceled.\n", code=4)
    assert verb(site, serverjob.stop) == 241
    assert capfd.readouterr().err == said("in-house-tools/ctl: the stop failed on the server (exit 4): Job for "
                                          "server-job-in-house-tools-ctl.service canceled.")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_that_fails_gives_the_line_to_stop_it_by_hand(site, answers, capfd):
    answers.call(1, "@@by-hand@@ sudo systemctl stop server-job-in-house-tools-ctl\n", err="Job canceled.\n", code=4)
    assert verb(site, serverjob.stop) == 241
    assert capfd.readouterr().err == said("in-house-tools/ctl: the stop failed on the server (exit 4): Job canceled. "
                                          "To stop it by hand, on the server: sudo systemctl stop server-job-in-house-tools-ctl")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_stop_whose_note_could_not_be_written_is_a_stop_and_says_what_status_will_miss(site, answers, capfd):
    answers.call(1, "@@unnoted@@\n@@stopped@@\n", err="sh: 1: cannot create ctl.stopped: No space left on device\n")
    assert verb(site, serverjob.stop) == 0
    assert capfd.readouterr() == (said("in-house-tools/ctl: stopped"), said(
        "in-house-tools/ctl: that it was stopped by hand could not be written down (sh: 1: cannot create ctl.stopped: No space left on device): "
        "status will not say so"))


def test_stop_has_the_longer_time_limit(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverjob, "STOP_TIME_LIMIT", 0.3)
    monkeypatch.setattr(serverjob, "TIME_LIMIT", 100)
    answers.call(1, "", hang=True)
    assert verb(site, serverjob.stop) == 203
    assert capfd.readouterr().err == "server-job: gex did not answer within 0.3 seconds: see server-job status\n"


@pytest.mark.parametrize("text, line", [
    (RUNNING, f"would stop it (running since {T0}); nothing was stopped"),
    (EXITED_3, "not running: nothing to stop"),
])
def test_stop_with_dry_run_reads_the_status_only(site, answers, capfd, text, line):
    answers.call(1, text)
    assert verb(site, serverjob.stop, dry_run=True) == 0
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: {line}"), "")
    assert answers.sent(1) == STATUS


# ---- for wait ----

def test_read_run_gives_the_facts_of_a_run(site, answers):
    answers.call(1, EXITED_3)
    assert verb(site, serverjob.read_run)["status"] == "3"


@pytest.mark.parametrize("code, err, message, exit_code", [
    (255, "", ("server-job: gex is not answering over ssh: it may be stopped, starting, or unreachable from here: "
               "see server-job status"), 203),
    (2, "boom\n", "server-job: gex: in-house-tools/ctl: the read failed on the server (exit 2): boom", 241),
])
def test_read_run_raises_what_went_wrong_without_saying_it(site, answers, capfd, code, err, message, exit_code):
    answers.call(1, "", err=err, code=code)
    with pytest.raises(serverjob.JobError) as raised:
        verb(site, serverjob.read_run)
    assert (raised.value.message, raised.value.code) == (message, exit_code)
    assert capfd.readouterr() == ("", "")


# ---- the server's name ----

@pytest.mark.parametrize("text", [RUNNING, NONE])
def test_messages_name_the_server_they_are_given(site, answers, capfd, text):
    answers.call(1, text)
    settings, server = server_of(site)
    serverjob.status(settings, server, "lab", "in-house-tools", "ctl")
    out, err = capfd.readouterr()
    assert (out + err).startswith("server-job: lab: ") and "gex" not in out + err


# --run-as: the user the run goes as, in place of the login (qiang's Request 22, the survey; Settled 191): on Miao the jobs belong to `miao`, not to the login `squirrel`.
# The user is the fifth word of what the start script is given: it chowns the run's folder to it and runs the unit with --uid. Written by Miao (task 162).

def test_run_as_names_the_user_the_run_goes_as_in_place_of_the_login(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, f"@@started@@ {T0}\n")
    assert start(site, argv=["/bin/true"], run_as="miao") == 0
    assert shlex.split(command(site)) == ["sudo", "-n", "sh", "-s", "in-house-tools", "ctl", "3600", "30", "miao", "/bin/true"]


def test_run_as_also_with_a_login_that_is_root(site, answers):
    answers.call(1, f"@@started@@ {T0}\n")
    start(site, argv=["/bin/true"], run_as="miao")
    assert shlex.split(command(site)) == ["sh", "-s", "in-house-tools", "ctl", "3600", "30", "miao", "/bin/true"]


def test_without_run_as_the_login_is_the_user_as_before(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, f"@@started@@ {T0}\n")
    start(site, argv=["/bin/true"], run_as=None)
    assert shlex.split(command(site))[8] == "ubuntu"


def test_a_dry_run_with_run_as_says_who_and_starts_nothing(site, answers, capfd):
    assert start(site, argv=["/bin/true"], dry_run=True, run_as="miao") == 0
    assert capfd.readouterr() == (said("in-house-tools/ctl: would start, limit 3600s, grace 30s, as miao: /bin/true; nothing was started"), "")
    assert site.ssh_calls() == []
