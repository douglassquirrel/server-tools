"""Tier 2: server-setup memlog start|stop|report against an invented server (Miao task 93a; Settled 138; qiang's Request 05; PLAN.md,
"server-setup memlog"): a record, every 5 seconds, of main memory in use, swap in use and the card's memory in use, with the peaks and
what the kernel killed for lack of memory. The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS). The three
scripts below are the server's side, tried on virtual Miao on 16 December 2026 (kept-scripts/memlog-try.sh); the samples are invented in
the shape it gave there. Skipped until the module is written (README "Giving Miao a task")."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from test_server_log import NOT_ANSWERING, Answers, as_user, said

from servertools import servermemlog, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


START = """\
set -eu
minutes=$1
if systemctl is-active --quiet server-tools-memlog; then echo @@already@@; exit 0; fi
systemctl reset-failed server-tools-memlog.service 2>/dev/null || true
cat > /run/server-tools-memlog.sh <<'SAMPLER'
while :; do
  t=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  m=$(awk '/^MemTotal/{t=$2} /^MemAvailable/{a=$2} /^SwapTotal/{st=$2} /^SwapFree/{sf=$2} END{printf "%d,%d", (t-a)/1024, (st-sf)/1024}' /proc/meminfo)
  c=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1)
  echo "$t,$m,${c:-none}"
  sleep 5
done
SAMPLER
echo 'date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-memlog.ended' > /run/server-tools-memlog-ended.sh
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-memlog.since
rm -f /run/server-tools-memlog.ended
: > /run/server-tools-memlog.csv
systemd-run --quiet --unit server-tools-memlog --property=RuntimeMaxSec="${minutes}m" --property=ExecStopPost="/bin/sh /run/server-tools-memlog-ended.sh" --property=StandardOutput=append:/run/server-tools-memlog.csv /bin/sh /run/server-tools-memlog.sh
echo @@started@@
"""
STOP = """\
set -eu
if systemctl is-active --quiet server-tools-memlog; then systemctl stop server-tools-memlog; echo @@stopped@@; else echo @@not-running@@; fi
"""
READ = """\
echo "@@running@@ $(systemctl is-active server-tools-memlog 2>/dev/null)"
echo "@@since@@ $(cat /run/server-tools-memlog.since 2>/dev/null)"
echo "@@ended@@ $(cat /run/server-tools-memlog.ended 2>/dev/null)"
echo "@@samples@@"
cat /run/server-tools-memlog.csv 2>/dev/null
echo "@@kills@@"
since=$(cat /run/server-tools-memlog.since 2>/dev/null)
if [ -n "$since" ]; then journalctl -k --since "$(date -u -d "$since" '+%Y-%m-%d %H:%M:%S') UTC" --no-pager 2>/dev/null | grep -i -E 'out of memory|killed process|oom-kill' || true; fi
echo "@@end@@"
"""

SAMPLES = ("2026-12-19T10:00:00Z,3402,0,0\n2026-12-19T10:00:05Z,81935,0,61200\n2026-12-19T10:00:10Z,120500,2,97012\n"
           "2026-12-19T10:00:15Z,120500,0,97012\n2026-12-19T10:00:20Z,90100,0,40000\n")
KILL = ("Dec 19 10:00:11 box kernel: Out of memory: Killed process 4242 (python) total-vm:200000000kB, "
        "anon-rss:150000000kB, file-rss:0kB")


def read_answer(running="active", since="2026-12-19T10:00:00Z", ended="", samples=SAMPLES, kills=""):
    return (f"@@running@@ {running}\n@@since@@ {since}\n@@ended@@ {ended}\n@@samples@@\n{samples}@@kills@@\n{kills}"
            "@@end@@\n")


def run(site, verb, **flags):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return getattr(servermemlog, verb)(settings, server, "gex", **flags)


def commands(site):
    return [call[-1] for call in site.ssh_calls()]


REPORT_LINES = [
    "memlog report: since 2026-12-19T10:00:00Z, still sampling: 5 samples, one every 5 seconds",
    "memlog report: main memory in use: peak 120500 MiB at 2026-12-19T10:00:10Z",
    "memlog report: swap in use: peak 2 MiB at 2026-12-19T10:00:10Z",
    "memlog report: the card's memory in use: peak 97012 MiB at 2026-12-19T10:00:10Z",
    "memlog report: kernel: nothing was killed for lack of memory",
]


def test_the_scripts_are_the_ones_tried_on_virtual_miao():
    assert (servermemlog.START, servermemlog.STOP, servermemlog.READ) == (START, STOP, READ)
    assert (servermemlog.MINUTES, servermemlog.TIME_LIMIT, servermemlog.INTERVAL) == (90, 120, 5)


def test_read_log_reads_the_state_each_sample_and_each_kill():
    assert servermemlog.read_log(read_answer(kills=KILL + "\n")) == {
        "running": True, "since": "2026-12-19T10:00:00Z", "ended": "",
        "samples": [("2026-12-19T10:00:00Z", 3402, 0, 0), ("2026-12-19T10:00:05Z", 81935, 0, 61200),
                    ("2026-12-19T10:00:10Z", 120500, 2, 97012), ("2026-12-19T10:00:15Z", 120500, 0, 97012),
                    ("2026-12-19T10:00:20Z", 90100, 0, 40000)],
        "kills": [KILL]}


def test_read_log_takes_a_card_that_is_none_as_no_card_and_passes_over_lines_it_does_not_know():
    facts = servermemlog.read_log(read_answer(samples="2026-12-19T10:00:00Z,100,0,none\nbroken\n2026-12-19T10:00:05Z,x,0,1\n"))
    assert facts["samples"] == [("2026-12-19T10:00:00Z", 100, 0, None)]


@pytest.mark.parametrize("state", ["inactive", "failed", ""])
def test_read_log_counts_only_active_as_running(state):
    assert servermemlog.read_log(read_answer(running=state))["running"] is False


def test_read_log_of_nothing():
    assert servermemlog.read_log("") == {"running": False, "since": "", "ended": "", "samples": [], "kills": []}


def test_peak_is_the_greatest_value_and_the_first_time_it_was_seen():
    samples = servermemlog.read_log(read_answer())["samples"]
    assert servermemlog.peak(samples, 1) == (120500, "2026-12-19T10:00:10Z")
    assert servermemlog.peak(samples, 3) == (97012, "2026-12-19T10:00:10Z")
    assert servermemlog.peak([], 1) is None
    assert servermemlog.peak([("t", 1, 0, None)], 3) is None


def test_summary_gives_the_peaks_and_says_nothing_was_killed():
    assert servermemlog.summary(servermemlog.read_log(read_answer())) == REPORT_LINES


def test_summary_once_ended_with_no_swap_used_no_card_and_a_kill():
    samples = "2026-12-19T10:00:00Z,100,0,none\n2026-12-19T10:00:05Z,300,0,none\n"
    facts = servermemlog.read_log(read_answer(running="inactive", ended="2026-12-19T10:10:00Z", samples=samples,
                                              kills=KILL + "\n"))
    assert servermemlog.summary(facts) == [
        "memlog report: since 2026-12-19T10:00:00Z, until 2026-12-19T10:10:00Z: 2 samples, one every 5 seconds",
        "memlog report: main memory in use: peak 300 MiB at 2026-12-19T10:00:05Z",
        "memlog report: swap in use: none",
        "memlog report: the card's memory in use: no card was seen",
        "memlog report: kernel: 1 program was killed for lack of memory:",
        f"memlog report:   {KILL}"]


def test_summary_with_two_kills_says_programs_and_with_no_sample_says_so():
    facts = servermemlog.read_log(read_answer(kills=KILL + "\n" + KILL + "\n"))
    assert servermemlog.summary(facts)[4] == "memlog report: kernel: 2 programs were killed for lack of memory:"
    assert servermemlog.summary(servermemlog.read_log(read_answer(samples=""))) == [
        "memlog report: since 2026-12-19T10:00:00Z, still sampling: no sample yet",
        "memlog report: kernel: nothing was killed for lack of memory"]


# ---- start and stop ----

def test_start_samples_for_90_minutes(site, answers, capfd):
    answers.call(1, "@@started@@\n")
    assert run(site, "memlog_start") == 0
    assert (commands(site), answers.sent(1)) == (["sh -s 90"], START)
    assert capfd.readouterr() == (said(
        "memlog start: sampling main memory, swap and the card's memory every 5 seconds on gex, for 90 minutes; then it "
        "stops by itself (memlog stop to stop it, memlog report to see the peaks)"), "")


def test_start_takes_its_minutes_and_goes_through_sudo_for_another_user(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, "@@started@@\n")
    assert run(site, "memlog_start", minutes=20) == 0
    assert commands(site) == ["sudo -n sh -s 20"]


def test_start_when_already_sampling_changes_nothing(site, answers, capfd):
    answers.call(1, "@@already@@\n")
    assert run(site, "memlog_start") == 0
    assert capfd.readouterr().out == said("memlog start: already sampling: nothing changed")


def test_stop_stops_the_sampling(site, answers, capfd):
    answers.call(1, "@@stopped@@\n")
    assert run(site, "memlog_stop") == 0
    assert (commands(site), answers.sent(1)) == (["sh -s"], STOP)
    assert capfd.readouterr().out == said("memlog stop: stopped (memlog report to see the peaks)")


def test_stop_when_not_running_says_so(site, answers, capfd):
    answers.call(1, "@@not-running@@\n")
    assert run(site, "memlog_stop") == 0
    assert capfd.readouterr().out == said("memlog stop: it was not sampling: nothing changed")


@pytest.mark.parametrize("verb", ["memlog_start", "memlog_stop"])
def test_start_and_stop_that_fail_are_228(site, answers, capfd, verb):
    answers.call(1, err="Failed to start transient service unit: Unit server-tools-memlog.service already exists.\n", code=1)
    assert run(site, verb) == 228
    assert capfd.readouterr().err == said(
        f"{verb.replace('_', ' ')}: the change failed on the server (exit 1): Failed to start transient service unit: "
        "Unit server-tools-memlog.service already exists.; see server-setup memlog report")


def test_start_whose_answer_is_unknown_is_228(site, answers, capfd):
    answers.call(1, "")
    assert run(site, "memlog_start") == 228
    assert "memlog start: the change failed on the server (exit 0): it said nothing" in capfd.readouterr().err


@pytest.mark.parametrize("verb", ["memlog_start", "memlog_stop"])
def test_start_and_stop_not_answering_are_203(site, answers, capfd, verb):
    answers.call(1, code=255)
    assert run(site, verb) == 203
    assert capfd.readouterr().err == said(f"{verb.replace('_', ' ')}: the server did not answer: see server-setup "
                                          "memlog report")


def test_start_past_its_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(servermemlog, "TIME_LIMIT", 0.5)
    answers.call(1, hang=True)
    assert run(site, "memlog_start") == 203


# ---- report ----

def test_report_reads_once_and_says_each_line(site, answers, capfd):
    answers.call(1, read_answer())
    assert run(site, "memlog_report") == 0
    assert capfd.readouterr() == (said(*REPORT_LINES), "")
    assert (commands(site), answers.sent(1)) == (["sh -s"], READ)


def test_report_with_out_writes_the_report_and_the_samples_and_never_over_a_file(site, answers, tmp_path, capfd):
    answers.call(1, read_answer())
    answers.call(2, read_answer())
    out = tmp_path / "out here"
    assert run(site, "memlog_report", out=str(out)) == 0
    assert run(site, "memlog_report", out=str(out)) == 0
    first, second = out / "memlog-report-2026-12-19T100000Z.txt", out / "memlog-report-2026-12-19T100000Z-2.txt"
    assert first.read_text(encoding="utf-8") == "".join(line + "\n" for line in REPORT_LINES)
    assert second.read_text(encoding="utf-8") == first.read_text(encoding="utf-8")
    csv_first, csv_second = out / "memlog-2026-12-19T100000Z.csv", out / "memlog-2026-12-19T100000Z-2.csv"
    assert csv_first.read_text(encoding="utf-8") == SAMPLES
    assert csv_second.read_text(encoding="utf-8") == SAMPLES
    last = capfd.readouterr().out.splitlines()[-2:]
    assert last == [f"server-setup: gex: memlog report: written to {second}",
                    f"server-setup: gex: memlog report: the samples are in {csv_second}"]


def test_report_with_out_that_is_a_file_is_refused_before_reading(site, answers, tmp_path, capfd):
    a_file = tmp_path / "a file"
    a_file.write_text("x", encoding="utf-8")
    assert run(site, "memlog_report", out=str(a_file)) == 2
    assert capfd.readouterr() == ("", said(f"memlog report: {a_file} is not a folder"))
    assert site.ssh_calls() == []


def test_report_when_no_sampling_has_run(site, answers, capfd):
    answers.call(1, read_answer(running="inactive", since="", samples=""))
    assert run(site, "memlog_report") == 0
    assert capfd.readouterr().out == said(
        "memlog report: no sampling has run since the server last started: nothing to report")


def test_report_not_answering_is_203(site, answers, capfd):
    answers.call(1, code=255)
    assert run(site, "memlog_report") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_report_whose_read_fails_is_228(site, answers, capfd):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site, "memlog_report") == 228
    assert capfd.readouterr().err == said("memlog report: the read failed on the server (exit 1): sudo: a password is "
                                          "required")


# ---- the server's own name, never the tests' ----

@pytest.mark.parametrize("verb, answer", [
    ("memlog_start", "@@started@@\n"), ("memlog_stop", "@@not-running@@\n"), ("memlog_report", None),
    ("memlog_report", "READ"), ("memlog_start", "FAIL")])
def test_messages_name_the_server_they_are_given(site, answers, capfd, verb, answer):
    if answer is None:
        answers.call(1, code=255)
    elif answer == "READ":
        answers.call(1, read_answer())
    elif answer == "FAIL":
        answers.call(1, err="no\n", code=1)
    else:
        answers.call(1, answer)
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    getattr(servermemlog, verb)(settings, server, "lab")
    out, err = capfd.readouterr()
    assert "gex" not in out + err
    assert (out + err).startswith("server-setup: lab")
