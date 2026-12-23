"""Tier 2: server-setup log status against an invented server, and the texts it judges by (Miao task 67a; Settled
107; PLAN.md "server-setup log (planned)", "How it is built", 67a). The stand-in ssh answers each call in turn from a
folder (AFTER_TEST_SSH_ANSWERS) and keeps what each was sent; the wrapper itself is run here under sh."""
import subprocess

import pytest
from conftest import STUBS

from servertools import serverlog, servers

WRAPPER = "/usr/local/sbin/server-tools-session"
SSHD = "/etc/ssh/sshd_config.d/60-server-tools-log.conf"
TMPFILES = "/etc/tmpfiles.d/server-tools-utmp.conf"
RULES = "/etc/audit/rules.d/60-server-tools.rules"
SAVED = "/etc/audit/server-tools-auditd-before.conf"

WRAPPER_TEXT = (
    "#!/bin/sh\n"
    "# server-tools' command log (server-setup log on): a session that asks for a command runs it as sshd would; one"
    " that\n"
    "# asks for none (a person at a terminal) is recorded by tlog, or, when tlog cannot record, given a shell"
    " unrecorded.\n"
    'if [ -n "$SSH_ORIGINAL_COMMAND" ]; then\n'
    '  exec "$SHELL" -c "$SSH_ORIGINAL_COMMAND"\n'
    "fi\n"
    "if [ -e /run/utmp ] && [ -u /usr/bin/tlog-rec-session ]; then\n"
    "  exec /usr/bin/tlog-rec-session\n"
    "fi\n"
    'echo "server-tools: this session is not recorded: tlog cannot record now" >&2\n'
    'logger -t server-tools-session "a terminal session of $(id -un) is not recorded: tlog cannot record now"\n'
    'exec "$SHELL" -l\n')
SSHD_ROOT = ("# server-tools' command log (server-setup log on): every ssh session of this user goes through our"
             " wrapper.\n"
             "Match User root\n"
             "    ForceCommand /usr/local/sbin/server-tools-session\n")
TMPFILES_TEXT = ("# server-tools' command log (server-setup log on): tlog needs /run/utmp, which Ubuntu 26.04 does not"
                 " make.\n"
                 "f /run/utmp 0664 root utmp -\n")
RULES_TEXT = ("## server-tools' command log (server-setup log on): every program started by a logged-in user.\n"
              "-a always,exit -F arch=b64 -S execve,execveat -F auid>=0 -F auid!=unset -k server-tools-exec\n")
READ = (
    "echo @@packages@@\n"
    "dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' tlog auditd 2>/dev/null\n"
    f"for f in {WRAPPER} {SSHD} {TMPFILES} {RULES} {SAVED}; do\n"
    '  if [ -f "$f" ]; then echo "@@file@@ $f"; awk 1 "$f"; else echo "@@nofile@@ $f"; fi\n'
    "done\n"
    "if [ -e /run/utmp ]; then echo '@@utmp@@ yes'; else echo '@@utmp@@ no'; fi\n"
    "if [ -u /usr/bin/tlog-rec-session ]; then echo '@@setuid@@ yes'; else echo '@@setuid@@ no'; fi\n"
    "if auditctl -l 2>/dev/null | grep -q 'key=server-tools-exec'; then echo '@@loaded@@ yes'; "
    "else echo '@@loaded@@ no'; fi\n"
    'echo "@@auditd@@ $(systemctl is-active auditd 2>/dev/null)"\n'
    "echo @@auditconf@@\n"
    "grep -E '^ *(max_log_file|num_logs|max_log_file_action) *=' /etc/audit/auditd.conf 2>/dev/null\n"
    "echo @@pam@@\n"
    "grep pam_motd /etc/pam.d/sshd 2>/dev/null\n"
    'echo "@@layer@@ $(findmnt -no FSTYPE / 2>/dev/null)"\n'
    "true\n")
OURS_CONF = ["max_log_file = 200", "num_logs = 10", "max_log_file_action = ROTATE"]
UBUNTU_CONF = ["max_log_file = 8", "num_logs = 5", "max_log_file_action = ROTATE"]
PAM_ON = ["# Print the message of the day upon successful login.",
          "session    optional     pam_motd.so  motd=/run/motd.dynamic",
          "session    optional     pam_motd.so noupdate"]
PAM_OFF = ["# Print the message of the day upon successful login.",
           "#server-tools-log# session    optional     pam_motd.so  motd=/run/motd.dynamic",
           "#server-tools-log# session    optional     pam_motd.so noupdate"]
FILES = {WRAPPER: WRAPPER_TEXT, SSHD: SSHD_ROOT, TMPFILES: TMPFILES_TEXT, RULES: RULES_TEXT,
         SAVED: "".join(f"{line}\n" for line in UBUNTU_CONF)}
NOT_ANSWERING = ("server-setup: gex is not answering over ssh: it may be stopped, starting, or unreachable from here; "
                 "nothing was read.\n")


def read_answer(packages=("tlog ii ", "auditd ii "), files=None, utmp="yes", setuid="yes", loaded="yes",
                auditd="active", conf=tuple(OURS_CONF), pam=tuple(PAM_OFF)):
    """The log read's answer as the server prints it: by default, the log complete."""
    files = FILES if files is None else files
    text = "@@packages@@\n" + "".join(f"{p}\n" for p in packages)
    for path in (WRAPPER, SSHD, TMPFILES, RULES, SAVED):
        body = files.get(path)
        text += f"@@nofile@@ {path}\n" if body is None else f"@@file@@ {path}\n{body}"
    text += f"@@utmp@@ {utmp}\n@@setuid@@ {setuid}\n@@loaded@@ {loaded}\n@@auditd@@ {auditd}\n"
    text += "@@auditconf@@\n" + "".join(f"{c}\n" for c in conf)
    return text + "@@pam@@\n" + "".join(f"{p}\n" for p in pam)


COMPLETE = read_answer()
FRESH = read_answer(packages=(), files={}, utmp="no", setuid="no", loaded="no", auditd="inactive",
                    conf=tuple(UBUNTU_CONF), pam=tuple(PAM_ON))
COMPLETE_LINES = [
    "log: tlog and auditd are installed",
    f"log: our session wrapper {WRAPPER} is there, as log on writes it",
    f"log: our ssh setting {SSHD} is there, as log on writes it",
    f"log: our utmp line {TMPFILES} is there, as log on writes it",
    f"log: our audit rule {RULES} is there, as log on writes it",
    "log: tlog can record: /run/utmp is there and tlog-rec-session is setuid",
    "log: auditd is running with our rule (key server-tools-exec)",
    "log: the audit log's ceiling is ours: 10 files of 200 MB, rotated",
    "log: Ubuntu's message of the day is off for ssh sessions (2 pam_motd lines marked)"]


class Answers:
    """The stand-in ssh's answers, one for each call in turn, and what each call was sent."""

    def __init__(self, folder):
        self.folder = folder

    def call(self, number, out="", err="", code=0, hang=False):
        (self.folder / str(number)).write_text(out, encoding="utf-8")
        (self.folder / f"{number}.err").write_text(err, encoding="utf-8")
        (self.folder / f"{number}.code").write_text(str(code), encoding="utf-8")
        if hang:
            (self.folder / f"{number}.hang").write_text("", encoding="utf-8")

    def sent(self, number):
        return (self.folder / f"{number}.in").read_text(encoding="utf-8")


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


def as_user(site, user):
    text = site.settings.read_text(encoding="utf-8").replace("user = root\n", f"user = {user}\n")
    site.settings.write_text(text, encoding="utf-8")


def status(site):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverlog.status(settings, server, "gex")


def said(*lines):
    return "".join(f"server-setup: gex: {line}\n" for line in lines)


def with_line(index, line):
    lines = list(COMPLETE_LINES)
    lines[index] = line
    return lines


# the texts it writes and judges by

def test_the_wrapper_sshd_setting_utmp_line_and_rule_are_the_plans():
    assert serverlog.WRAPPER_TEXT == WRAPPER_TEXT
    assert serverlog.sshd_text("root") == SSHD_ROOT
    assert serverlog.sshd_text("claude-test") == SSHD_ROOT.replace("User root", "User claude-test")
    assert serverlog.TMPFILES_TEXT == TMPFILES_TEXT
    assert serverlog.RULES_TEXT == RULES_TEXT
    assert (serverlog.WRAPPER, serverlog.SSHD_FILE, serverlog.TMPFILES_FILE, serverlog.RULES_FILE,
            serverlog.SAVED_FILE) == (WRAPPER, SSHD, TMPFILES, RULES, SAVED)


def test_the_ceiling_and_the_mark_are_the_plans():
    assert serverlog.CEILING == {"max_log_file": "200", "num_logs": "10", "max_log_file_action": "ROTATE"}
    assert serverlog.MOTD_MARK == "#server-tools-log# "


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_read_is_the_plans_and_writes_nothing():
    assert serverlog.READ == READ
    assert ">" not in READ.replace("2>/dev/null", "").replace(">&2", "")
    for word in ("rm ", "mv ", "tee ", "sed ", "systemctl reload", "systemctl restart"):
        assert word not in READ


def test_the_wrapper_runs_a_sessions_command_with_its_output_apart_and_its_exit(tmp_path):
    command = "printf '%s|' \"a b\" 'c$d'; echo ERR >&2; exit 3"
    done = subprocess.run(["sh", "-c", serverlog.WRAPPER_TEXT], capture_output=True, text=True, check=False,
                          env={"PATH": "/usr/bin:/bin", "SHELL": "/bin/sh", "SSH_ORIGINAL_COMMAND": command})
    assert (done.returncode, done.stdout, done.stderr) == (3, "a b|c$d|", "ERR\n")


def test_the_wrapper_without_tlog_able_to_record_warns_logs_and_gives_a_shell(tmp_path):
    # This Mac has no /run/utmp, so tlog cannot record: the wrapper must fail open.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "logger").symlink_to(STUBS / "record-args")
    record = tmp_path / "logger args"
    done = subprocess.run(["sh", "-c", serverlog.WRAPPER_TEXT], capture_output=True, text=True, check=False,
                          env={"PATH": f"{bin_dir}:/usr/bin:/bin", "SHELL": "/bin/echo",
                               "CARD_TEST_RECORD": str(record)})
    assert (done.returncode, done.stdout) == (0, "-l\n")
    assert done.stderr == "server-tools: this session is not recorded: tlog cannot record now\n"
    user = subprocess.run(["id", "-un"], capture_output=True, text=True, check=True).stdout.strip()
    assert record.read_text(encoding="utf-8").split("\0")[:-1] == [
        "-t", "server-tools-session", f"a terminal session of {user} is not recorded: tlog cannot record now"]


# reading

def test_read_log_reads_every_part():
    facts = serverlog.read_log(COMPLETE)
    assert facts == {"packages": {"tlog": "ii", "auditd": "ii"},
                     "files": {path: FILES[path] for path in (WRAPPER, SSHD, TMPFILES, RULES, SAVED)},
                     "utmp": True, "setuid": True, "loaded": True, "auditd": "active",
                     "auditconf": {"max_log_file": "200", "num_logs": "10", "max_log_file_action": "ROTATE"},
                     "pam": {"on": 0, "off": 2}}


def test_read_log_of_a_fresh_server():
    facts = serverlog.read_log(FRESH)
    assert facts == {"packages": {}, "files": {WRAPPER: None, SSHD: None, TMPFILES: None, RULES: None, SAVED: None},
                     "utmp": False, "setuid": False, "loaded": False, "auditd": "inactive",
                     "auditconf": {"max_log_file": "8", "num_logs": "5", "max_log_file_action": "ROTATE"},
                     "pam": {"on": 2, "off": 0}}


def test_read_log_passes_over_other_packages_other_settings_and_pam_comments():
    text = read_answer(packages=("tlog ii ", "auditd rc ", "something-else ii ", "only-one-word"),
                       conf=("max_log_file=50", "  num_logs = 4", "max_log_file_action = keep_logs",
                             "space_left = 75"),
                       pam=("# pam_motd.so is what prints the message", "session optional pam_motd.so",
                            "#server-tools-log# session optional pam_motd.so noupdate"))
    facts = serverlog.read_log(text)
    assert facts["packages"] == {"tlog": "ii", "auditd": "rc"}
    assert facts["auditconf"] == {"max_log_file": "50", "num_logs": "4", "max_log_file_action": "keep_logs"}
    assert facts["pam"] == {"on": 1, "off": 1}


def test_read_log_of_nothing_says_every_file_missing_and_nothing_on():
    facts = serverlog.read_log("")
    assert facts["files"] == {WRAPPER: None, SSHD: None, TMPFILES: None, RULES: None, SAVED: None}
    assert (facts["utmp"], facts["setuid"], facts["loaded"], facts["auditd"]) == (False, False, False, "")
    assert (facts["packages"], facts["auditconf"], facts["pam"]) == ({}, {}, {"on": 0, "off": 0})


# status

def test_status_with_every_piece_on_says_each_and_is_complete(site, answers, capfd):
    answers.call(1, COMPLETE)
    assert status(site) == 0
    assert capfd.readouterr() == (said(*COMPLETE_LINES, "log complete (9 of 9)"), "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_makes_one_call_sending_the_read_to_sh_on_stdin(site, answers, capfd):
    answers.call(1, COMPLETE)
    status(site)
    [call] = site.ssh_calls()
    assert call[-1] == "sh -s" and call[-2] == "root@203.0.113.7"
    assert "StrictHostKeyChecking=yes" in call and "BatchMode=yes" in call
    assert answers.sent(1) == READ


def test_status_for_a_user_not_root_reads_through_sudo_and_wants_its_own_match(site, answers, capfd):
    as_user(site, "claude-test")
    files = dict(FILES)
    files[SSHD] = SSHD_ROOT.replace("User root", "User claude-test")
    answers.call(1, read_answer(files=files))
    assert status(site) == 0
    [call] = site.ssh_calls()
    assert call[-1] == "sudo -n sh -s" and call[-2] == "claude-test@203.0.113.7"
    assert capfd.readouterr().out == said(*COMPLETE_LINES, "log complete (9 of 9)")


def test_status_of_a_fresh_server_names_every_piece_and_is_219(site, answers, capfd):
    answers.call(1, FRESH)
    assert status(site) == 219
    assert capfd.readouterr() == (said(
        "log: not installed: tlog, auditd",
        f"log: our session wrapper {WRAPPER} is not there",
        f"log: our ssh setting {SSHD} is not there",
        f"log: our utmp line {TMPFILES} is not there",
        f"log: our audit rule {RULES} is not there",
        "log: tlog cannot record: /run/utmp is not there; tlog-rec-session is not setuid",
        "log: auditd: not running (systemctl says inactive); our rule is not loaded",
        "log: the audit log's ceiling is not ours: max_log_file 8, num_logs 5, max_log_file_action ROTATE",
        "log: Ubuntu's message of the day is on for ssh sessions (2 pam_motd lines not marked)",
        "log not complete (0 of 9)"), "")


def test_a_file_of_ours_changed_is_there_but_not_as_log_on_would_write_it(site, answers, capfd):
    files = dict(FILES)
    files[WRAPPER] = WRAPPER_TEXT + "# a line added by hand\n"
    answers.call(1, read_answer(files=files))
    assert status(site) == 219
    assert capfd.readouterr().out == said(
        *with_line(1, f"log: our session wrapper {WRAPPER} is there, but not as log on would write it"),
        "log not complete (8 of 9)")


def test_our_ssh_setting_for_another_user_is_not_as_log_on_would_write_it(site, answers, capfd):
    files = dict(FILES)
    files[SSHD] = SSHD_ROOT.replace("User root", "User ubuntu")
    answers.call(1, read_answer(files=files))
    assert status(site) == 219
    assert capfd.readouterr().out == said(
        *with_line(2, f"log: our ssh setting {SSHD} is there, but not as log on would write it"),
        "log not complete (8 of 9)")


def test_one_package_missing_and_one_not_wholly_installed_are_both_named(site, answers, capfd):
    answers.call(1, read_answer(packages=("auditd iU ",)))
    assert status(site) == 219
    assert capfd.readouterr().out == said(*with_line(0, "log: not installed: tlog, auditd"),
                                          "log not complete (8 of 9)")


def test_tlog_without_utmp_alone_names_only_that(site, answers, capfd):
    answers.call(1, read_answer(utmp="no"))
    assert status(site) == 219
    assert capfd.readouterr().out == said(*with_line(5, "log: tlog cannot record: /run/utmp is not there"),
                                          "log not complete (8 of 9)")


def test_auditd_running_without_our_rule_names_only_the_rule(site, answers, capfd):
    answers.call(1, read_answer(loaded="no"))
    assert status(site) == 219
    assert capfd.readouterr().out == said(*with_line(6, "log: auditd: our rule is not loaded"),
                                          "log not complete (8 of 9)")


def test_auditd_saying_nothing_is_not_running_with_nothing_said(site, answers, capfd):
    answers.call(1, read_answer(auditd=""))
    assert status(site) == 219
    assert capfd.readouterr().out == said(*with_line(6, "log: auditd: not running (systemctl says nothing)"),
                                          "log not complete (8 of 9)")


def test_a_ceiling_with_a_value_missing_says_none_for_it(site, answers, capfd):
    answers.call(1, read_answer(conf=("max_log_file = 200", "max_log_file_action = ROTATE")))
    assert status(site) == 219
    assert capfd.readouterr().out == said(
        *with_line(7, "log: the audit log's ceiling is not ours: max_log_file 200, num_logs none, "
                      "max_log_file_action ROTATE"),
        "log not complete (8 of 9)")


def test_the_message_of_the_day_partly_marked_is_still_on(site, answers, capfd):
    answers.call(1, read_answer(pam=(PAM_OFF[0], PAM_OFF[1], PAM_ON[2])))
    assert status(site) == 219
    assert capfd.readouterr().out == said(
        *with_line(8, "log: Ubuntu's message of the day is on for ssh sessions (1 pam_motd lines not marked)"),
        "log not complete (8 of 9)")


def test_no_pam_motd_line_at_all_counts_as_off(site, answers, capfd):
    answers.call(1, read_answer(pam=("# nothing about the message here",)))
    assert status(site) == 0
    assert capfd.readouterr().out == said(
        *with_line(8, "log: Ubuntu's message of the day is off for ssh sessions (no pam_motd line in "
                      "/etc/pam.d/sshd)"),
        "log complete (9 of 9)")


# failures

def test_a_server_not_answering_is_203_and_nothing_else_is_said(site, answers, capfd):
    answers.call(1, code=255, err="ssh: connect to host 203.0.113.7 port 22: Connection timed out\n")
    assert status(site) == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_a_server_not_answering_within_the_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverlog, "TIME_LIMIT", 0.3)
    answers.call(1, hang=True)
    assert status(site) == 203
    assert capfd.readouterr() == ("", "server-setup: gex did not answer within 0.3 seconds: nothing was read.\n")


def test_the_read_failing_on_the_server_is_220_with_its_last_line(site, answers, capfd):
    as_user(site, "claude-test")
    answers.call(1, code=1, err="sudo: a terminal is required\n\nsudo: a password is required  \n")
    assert status(site) == 220
    assert capfd.readouterr() == ("", ("server-setup: gex: log: the read failed on the server (exit 1): sudo: a "
                                       "password is required\n"))


def test_the_read_failing_and_saying_nothing_says_so(site, answers, capfd):
    answers.call(1, code=2)
    assert status(site) == 220
    assert capfd.readouterr().err == ("server-setup: gex: log: the read failed on the server (exit 2): it said "
                                      "nothing\n")
