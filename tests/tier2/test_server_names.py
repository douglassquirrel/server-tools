"""Tier 2: server-setup names start|stop|report against an invented server (Miao task 74c; Settled 112; PLAN.md
"server-setup: the offline kit"): a watch of every name looked up through systemd-resolved (resolvectl monitor). The
stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS). The three scripts below are the server's
side, proved on a test machine (13 December 2026); the watch's lines are invented in the shape it gave there."""
import pytest
from test_server_log import NOT_ANSWERING, Answers, as_user, said

from servertools import servernames, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


START = """\
set -eu
minutes=$1
if systemctl is-active --quiet server-tools-names; then echo @@already@@; exit 0; fi
systemctl reset-failed server-tools-names.service 2>/dev/null || true
cat > /run/server-tools-names-ended.sh <<'ENDED'
echo "$SERVICE_RESULT $EXIT_CODE" > /run/server-tools-names.how
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-names.ended
ENDED
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-names.since
rm -f /run/server-tools-names.ended /run/server-tools-names.how /run/server-tools-names.stopped
systemd-run --quiet --unit server-tools-names --property=RuntimeMaxSec="${minutes}m" --property=ExecStopPost="/bin/sh /run/server-tools-names-ended.sh" sh -c 'umask 077; rm -f /run/server-tools-names.txt; exec stdbuf -oL resolvectl monitor > /run/server-tools-names.txt 2>&1'
sleep 1
if ! systemctl is-active --quiet server-tools-names; then tail -n 1 /run/server-tools-names.txt >&2; exit 1; fi
echo @@started@@
"""
STOP = """\
set -eu
if systemctl is-active --quiet server-tools-names; then : > /run/server-tools-names.stopped; systemctl stop server-tools-names; echo @@stopped@@; else echo @@not-running@@; fi
"""
READ = """\
echo "@@running@@ $(systemctl is-active server-tools-names 2>/dev/null)"
echo "@@since@@ $(cat /run/server-tools-names.since 2>/dev/null)"
echo "@@ended@@ $(cat /run/server-tools-names.ended 2>/dev/null)"
echo "@@how@@ $(if [ -e /run/server-tools-names.stopped ]; then echo stopped; else cat /run/server-tools-names.how 2>/dev/null; fi)"
echo "@@watch@@"
cat /run/server-tools-names.txt 2>/dev/null
echo "@@end@@"
"""

WATCH = ("→ Q: huggingface.co IN A\n← S: timeout\n\n→ Q: huggingface.co IN AAAA\n← S: timeout\n\n"
         "→ Q: fonts.example.net IN A\n← S: timeout\n\n→ Q: huggingface.co IN A\n← S: timeout\n\n"
         "→ Q: naïve.example IN A\n← S: timeout\n")


def read_answer(running="active", since="2026-12-13T12:09:53Z", ended="", watch=WATCH):
    how = "timeout killed" if ended else ""
    return f"@@running@@ {running}\n@@since@@ {since}\n@@ended@@ {ended}\n@@how@@ {how}\n@@watch@@\n{watch}@@end@@\n"


def run(site, verb, **flags):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return getattr(servernames, verb)(settings, server, "gex", **flags)


def commands(site):
    return [call[-1] for call in site.ssh_calls()]


REPORT_LINES = [
    "names report: since 2026-12-13T12:09:53Z, still watching: 5 lookups of 3 names",
    "names report:    2  huggingface.co A",
    "names report:    1  huggingface.co AAAA",
    "names report:    1  fonts.example.net A",
    "names report:    1  naïve.example A",
]


def test_the_scripts_are_the_ones_proved_on_the_test_machine():
    assert (servernames.START, servernames.STOP, servernames.READ) == (START, STOP, READ)
    assert (servernames.MINUTES, servernames.TIME_LIMIT) == (90, 120)


def test_read_watch_reads_the_state_and_each_question():
    assert servernames.read_watch(read_answer()) == {
        "running": True, "since": "2026-12-13T12:09:53Z", "ended": "", "how": "", "last": "",
        "asked": [("huggingface.co", "A"), ("huggingface.co", "AAAA"), ("fonts.example.net", "A"),
                  ("huggingface.co", "A"), ("naïve.example", "A")]}


@pytest.mark.parametrize("state", ["inactive", "failed", ""])
def test_read_watch_counts_only_active_as_running(state):
    assert servernames.read_watch(read_answer(running=state))["running"] is False


def test_read_watch_of_nothing_and_of_lines_it_does_not_know():
    assert servernames.read_watch("") == {"running": False, "since": "", "ended": "", "how": "", "last": "", "asked": []}
    assert servernames.read_watch(read_answer(watch="→ Q: broken\nQ: x IN A\n"))["asked"] == []


def test_summary_counts_each_name_and_type_most_first():
    assert servernames.summary(servernames.read_watch(read_answer())) == REPORT_LINES


def test_summary_once_ended_and_with_nothing_asked():
    facts = servernames.read_watch(read_answer(running="inactive", ended="2026-12-13T13:39:53Z", watch=""))
    assert servernames.summary(facts) == [
        "names report: since 2026-12-13T12:09:53Z, until 2026-12-13T13:39:53Z: no name was looked up"]


def test_summary_of_one_lookup():
    facts = servernames.read_watch(read_answer(watch="→ Q: a.example IN A\n"))
    assert servernames.summary(facts)[0] == "names report: since 2026-12-13T12:09:53Z, still watching: 1 lookup of 1 name"


# ---- start and stop ----

def test_start_watches_for_90_minutes(site, answers, capfd):
    answers.call(1, "@@started@@\n")
    assert run(site, "names_start") == 0
    assert (commands(site), answers.sent(1)) == (["sh -s 90"], START)
    assert capfd.readouterr() == (said(
        "names start: watching every name looked up through systemd-resolved on gex, for 90 minutes; then it stops "
        "by itself (names stop to stop it, names report to see them)"), "")


def test_start_takes_its_minutes_and_goes_through_sudo_for_another_user(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, "@@started@@\n")
    assert run(site, "names_start", minutes=20) == 0
    assert commands(site) == ["sudo -n sh -s 20"]


def test_start_when_already_watching_changes_nothing(site, answers, capfd):
    answers.call(1, "@@already@@\n")
    assert run(site, "names_start") == 0
    assert capfd.readouterr().out == said("names start: already watching: nothing changed")


def test_stop_stops_the_watch(site, answers, capfd):
    answers.call(1, "@@stopped@@\n")
    assert run(site, "names_stop") == 0
    assert (commands(site), answers.sent(1)) == (["sh -s"], STOP)
    assert capfd.readouterr().out == said("names stop: stopped (names report to see what was looked up)")


def test_stop_when_not_running_says_so(site, answers, capfd):
    answers.call(1, "@@not-running@@\n")
    assert run(site, "names_stop") == 0
    assert capfd.readouterr().out == said("names stop: the watch was not running: nothing changed")


@pytest.mark.parametrize("verb, answer", [("names_start", "@@started@@\n"), ("names_stop", "@@stopped@@\n")])
def test_start_and_stop_that_fail_are_228(site, answers, capfd, verb, answer):
    answers.call(1, err="Failed to start transient service unit: Unit server-tools-names.service already exists.\n",
                 code=1)
    assert run(site, verb) == 228
    assert capfd.readouterr().err == said(
        f"{verb.replace('_', ' ')}: the change failed on the server (exit 1): Failed to start transient service unit: "
        "Unit server-tools-names.service already exists.; see server-setup names report")


def test_start_whose_answer_is_unknown_is_228(site, answers, capfd):
    answers.call(1, "")
    assert run(site, "names_start") == 228
    assert "names start: the change failed on the server (exit 0): it said nothing" in capfd.readouterr().err


@pytest.mark.parametrize("verb", ["names_start", "names_stop"])
def test_start_and_stop_not_answering_are_203(site, answers, capfd, verb):
    answers.call(1, code=255)
    assert run(site, verb) == 203
    assert capfd.readouterr().err == said(f"{verb.replace('_', ' ')}: the server did not answer: see server-setup "
                                          "names report")


def test_start_past_its_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(servernames, "TIME_LIMIT", 0.5)
    answers.call(1, hang=True)
    assert run(site, "names_start") == 203


# ---- report ----

def test_report_reads_once_and_says_each_line(site, answers, capfd):
    answers.call(1, read_answer())
    assert run(site, "names_report") == 0
    assert capfd.readouterr() == (said(*REPORT_LINES), "")
    assert (commands(site), answers.sent(1)) == (["sh -s"], READ)


def test_report_with_out_writes_the_lines_and_never_over_a_file(site, answers, tmp_path, capfd):
    answers.call(1, read_answer())
    answers.call(2, read_answer())
    out = tmp_path / "out here"
    assert run(site, "names_report", out=str(out)) == 0
    assert run(site, "names_report", out=str(out)) == 0
    first, second = out / "names-report-2026-12-13T120953Z.txt", out / "names-report-2026-12-13T120953Z-2.txt"
    assert first.read_text(encoding="utf-8") == "".join(line + "\n" for line in REPORT_LINES)
    assert second.read_text(encoding="utf-8") == first.read_text(encoding="utf-8")
    assert capfd.readouterr().out.splitlines()[-1] == f"server-setup: gex: names report: written to {second}"


def test_report_with_out_that_is_a_file_is_refused_before_reading(site, answers, tmp_path, capfd):
    a_file = tmp_path / "a file"
    a_file.write_text("x", encoding="utf-8")
    assert run(site, "names_report", out=str(a_file)) == 2
    assert capfd.readouterr() == ("", said(f"names report: {a_file} is not a folder"))
    assert site.ssh_calls() == []


def test_report_when_no_watch_has_run(site, answers, capfd):
    answers.call(1, read_answer(running="inactive", since="", watch=""))
    assert run(site, "names_report") == 0
    assert capfd.readouterr().out == said(
        "names report: no watch has run since the server last started: nothing to report")


def test_report_not_answering_is_203(site, answers, capfd):
    answers.call(1, code=255)
    assert run(site, "names_report") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_report_whose_read_fails_is_228(site, answers, capfd):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site, "names_report") == 228
    assert capfd.readouterr().err == said("names report: the read failed on the server (exit 1): sudo: a password is "
                                          "required")


# ---- the server's own name, never the tests' (found in round 1: "gex" written into the messages) ----

@pytest.mark.parametrize("verb, answer", [
    ("names_start", "@@started@@\n"), ("names_stop", "@@not-running@@\n"), ("names_report", None),
    ("names_report", "READ"), ("names_start", "FAIL")])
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
    getattr(servernames, verb)(settings, server, "lab")
    out, err = capfd.readouterr()
    assert "gex" not in out + err
    assert (out + err).startswith("server-setup: lab")


def test_the_names_that_were_looked_up_are_written_where_only_root_reads_them():
    """Finding 16 of the table of what runs as root: which names the machine asks for says what is done on it."""
    assert " sh -c 'umask 077; rm -f /run/server-tools-names.txt; exec stdbuf " in servernames.START
