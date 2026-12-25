"""Tier 2: server-setup log on and log off against an invented server (Miao task 67b; Settled 107; PLAN.md
"server-setup log (planned)", "How it is built", 67b). The stand-in ssh answers each call in turn from a folder
(AFTER_TEST_SSH_ANSWERS) and keeps what each was sent; the OK's dialog is the stand-in osascript, which opens nothing.
Call 1 is the read, call 2 the change, call 3 (on) the proof over a new ssh call, and the last the read again."""
import errno
import os
import shlex
import subprocess

import pytest
from test_server_log import (  # the invented server's answers, shared with 67a's tests
    COMPLETE,
    COMPLETE_LINES,
    FILES,
    FRESH,
    NOT_ANSWERING,
    PAM_OFF,
    PAM_ON,
    READ,
    RULES,
    RULES_TEXT,
    SAVED,
    SSHD,
    SSHD_ROOT,
    TMPFILES,
    TMPFILES_TEXT,
    WRAPPER,
    WRAPPER_TEXT,
    Answers,
    as_user,
    read_answer,
    said,
)

from servertools import serverdriver, serverlogchange, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)

PROVE = "systemctl stop server-tools-log-revert.timer && echo @@kept@@"
WORDS = ("Turn the command log on for gex? Every ssh session of root then goes through our wrapper, tlog records "
         "people at a terminal, auditd records every program, and Ubuntu's message of the day is turned off.")
SAVED_VALUES = (("max_log_file", "8"), ("num_logs", "5"), ("max_log_file_action", "ROTATE"))
AFTER_OFF = read_answer(files={}, utmp="yes", setuid="yes", loaded="no", conf=("max_log_file = 8", "num_logs = 5",
                                                                              "max_log_file_action = ROTATE"),
                        pam=tuple(PAM_ON))


class Dialog:
    """The stand-in osascript: its answer, and the calls it was given."""

    def __init__(self, folder):
        self.folder = folder
        (folder / "calls").mkdir()
        (folder / "answers").mkdir()
        self.answer()

    def answer(self, out="button returned:Turn on, gave up:false\n", err="", code=0):
        (self.folder / "answers" / "osascript.out").write_text(out, encoding="utf-8")
        (self.folder / "answers" / "osascript.err").write_text(err, encoding="utf-8")
        (self.folder / "answers" / "osascript.exit").write_text(str(code), encoding="utf-8")

    def calls(self):
        found = sorted(self.folder.glob("calls/osascript.[0-9]*"))
        return [p.read_bytes().decode("utf-8").split("\0")[:-1] for p in found]


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    return Dialog(folder)


def run(site, action, dry_run=False):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    change = serverlogchange.log_on if action == "on" else serverlogchange.log_off
    return change(settings, server, "gex", dry_run)


def write_lines(path, text, mode):
    lines = " ".join(shlex.quote(line) for line in text.splitlines())
    return [f"printf '%s\\n' {lines} > {path}.new", f"chmod {mode} {path}.new", f"mv {path}.new {path}"]


def on_script(missing=("tlog", "auditd"), user="root"):
    lines = ["set -e", "export DEBIAN_FRONTEND=noninteractive"]
    if missing:
        lines.append(f"apt-get install -y -q {' '.join(missing)} >/dev/null")
    lines += write_lines(WRAPPER, WRAPPER_TEXT, "755")
    lines += write_lines(TMPFILES, TMPFILES_TEXT, "644")
    lines += write_lines(RULES, RULES_TEXT, "640")
    lines += [
        f"systemd-tmpfiles --create {TMPFILES}",
        ("dpkg-statoverride --list /usr/bin/tlog-rec-session >/dev/null || "
        "dpkg-statoverride --update --add _tlog _tlog 6755 /usr/bin/tlog-rec-session"),
        (f"[ -e {SAVED} ] || {{ grep -E '^ *(max_log_file|num_logs|max_log_file_action) *=' /etc/audit/auditd.conf "
        f"> {SAVED}.new || true; mv {SAVED}.new {SAVED}; }}"),
        ("sed -i -E -e 's/^ *max_log_file *=.*/max_log_file = 200/' -e 's/^ *num_logs *=.*/num_logs = 10/' "
        "-e 's/^ *max_log_file_action *=.*/max_log_file_action = ROTATE/' /etc/audit/auditd.conf"),
        "augenrules --load >/dev/null",
        "systemctl restart auditd",
        ("sed -i -E 's/^(session[[:space:]]+optional[[:space:]]+pam_motd\\.so.*)$/#server-tools-log# \\1/' "
        "/etc/pam.d/sshd"),
        "systemctl stop server-tools-log-revert.timer 2>/dev/null || true",
        "systemctl reset-failed server-tools-log-revert.service server-tools-log-revert.timer 2>/dev/null || true",
        ("systemd-run --quiet --unit server-tools-log-revert --on-active=120 --timer-property=AccuracySec=1s "
         f"sh -c 'rm -f {SSHD}; systemctl reload ssh'")]
    lines += write_lines(SSHD, SSHD_ROOT.replace("User root", f"User {user}"), "644")
    lines += [(f"if ! sshd -t; then rm -f {SSHD}; systemctl stop server-tools-log-revert.timer; echo 'sshd -t refused "
              "our ssh setting: it was taken out again, and nothing was reloaded' >&2; exit 3; fi"),
              "systemctl reload ssh"]
    return "\n".join(lines) + "\n"


def off_script(saved=SAVED_VALUES):
    lines = ["set -e", f"rm -f -- {SSHD}", "sshd -t", "systemctl reload ssh",
             "systemctl stop server-tools-log-revert.timer 2>/dev/null || true",
             f"rm -f -- {WRAPPER} {TMPFILES} {RULES}"]
    if saved:
        lines.append("sed -i -E " + " ".join(f"-e 's/^ *{k} *=.*/{k} = {v}/'" for k, v in saved)
                     + " /etc/audit/auditd.conf")
    lines += [f"rm -f -- {SAVED}", "dpkg-statoverride --remove /usr/bin/tlog-rec-session >/dev/null 2>&1 || true",
              "sed -i -E 's/^#server-tools-log# //' /etc/pam.d/sshd", "augenrules --load >/dev/null",
              "systemctl restart auditd"]
    return "\n".join(lines) + "\n"


CHANGED_ON = ("log on: the change was made; our ssh setting is taken out again by itself in two minutes unless a new "
              "ssh call proves it")
KEPT = "log on: a new ssh call came through our wrapper: our ssh setting is kept"


def on_answers(answers, first=FRESH, after=COMPLETE):
    answers.call(1, first)
    answers.call(2)
    answers.call(3, "@@kept@@\n")
    answers.call(4, after)


def test_the_time_limits_are_the_plans():
    assert (serverlogchange.TIME_LIMIT, serverlogchange.INSTALL_TIME_LIMIT) == (120, 900)
    assert serverlogchange.PROVE == PROVE


# log on: nothing to do, and the dry run

def test_on_when_complete_changes_nothing_and_asks_nothing(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    assert run(site, "on") == 0
    assert capfd.readouterr() == (said("log on: already complete (9 of 9): nothing changed"), "")
    assert len(site.ssh_calls()) == 1 and dialog.calls() == []


def test_on_dry_run_of_a_fresh_server_says_each_thing_it_would_do(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    assert run(site, "on", dry_run=True) == 0
    assert capfd.readouterr() == (said(
        "log on: would install: tlog, auditd",
        f"log on: would write {WRAPPER}", f"log on: would write {SSHD}", f"log on: would write {TMPFILES}",
        f"log on: would write {RULES}",
        "log on: would let tlog record (/run/utmp at every boot; tlog-rec-session setuid _tlog)",
        "log on: would load our audit rule and restart auditd",
        "log on: would set the audit log's ceiling: 10 files of 200 MB, rotated (auditd.conf's values kept for log off)",
        "log on: would turn Ubuntu's message of the day off for ssh sessions",
        "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1 and dialog.calls() == []


def test_on_dry_run_names_only_what_is_missing(site, answers, dialog, capfd):
    files = dict(FILES)
    files[WRAPPER] = "#!/bin/sh\n"
    answers.call(1, read_answer(files=files, pam=tuple(PAM_ON)))
    assert run(site, "on", dry_run=True) == 0
    assert capfd.readouterr().out == said(f"log on: would write {WRAPPER}",
                                          "log on: would turn Ubuntu's message of the day off for ssh sessions",
                                          "--dry-run: nothing was changed")


# log on: the OK

def test_on_asks_the_ok_in_a_dialog_naming_the_server_and_its_user(site, answers, dialog, capfd):
    on_answers(answers)
    run(site, "on")
    [call] = dialog.calls()
    assert call == ["-e", serverdriver.DIALOG[0], "-e", serverdriver.DIALOG[1], "-e", serverdriver.DIALOG[2], "--",
                    WORDS, "Turn on"]


@pytest.mark.parametrize("out, err, code, why", [
    ("", "execution error: User cancelled. (-128)\n", 1, "the dialog was cancelled"),
    ("button returned:, gave up:true\n", "", 0, "nobody answered the dialog in 5 minutes"),
    ("", "osascript: cannot reach the window server\n", 1,
     "the dialog could not be shown (osascript: cannot reach the window server)"),
    ("button returned:Something else, gave up:false\n", "", 0, "the dialog's answer was not Turn on")])
def test_on_without_the_ok_is_223_and_changes_nothing(site, answers, dialog, capfd, out, err, code, why):
    answers.call(1, FRESH)
    dialog.answer(out, err, code)
    assert run(site, "on") == 223
    assert capfd.readouterr() == ("", f"server-setup: gex: not approved: {why}; nothing was changed\n")
    assert len(site.ssh_calls()) == 1


# log on: the change, the proof and the read again

def test_on_sends_the_change_then_proves_it_then_reads_again(site, answers, dialog, capfd):
    on_answers(answers)
    assert run(site, "on") == 0
    assert capfd.readouterr() == (said(CHANGED_ON, KEPT, *COMPLETE_LINES, "log complete (9 of 9)"), "")
    calls = site.ssh_calls()
    assert [call[-1] for call in calls] == ["sh -s", "sh -s", PROVE, "sh -s"]
    assert all(call[-2] == "root@203.0.113.7" and "StrictHostKeyChecking=yes" in call for call in calls)
    assert (answers.sent(1), answers.sent(2), answers.sent(3), answers.sent(4)) == (READ, on_script(), "", READ)


def test_on_installs_only_the_package_missing(site, answers, dialog, capfd):
    on_answers(answers, first=read_answer(packages=("tlog ii ", "auditd rc "), files={}, pam=tuple(PAM_ON)))
    assert run(site, "on") == 0
    assert answers.sent(2) == on_script(missing=("auditd",))


def test_on_with_both_installed_runs_no_apt_get_and_mends_the_rest(site, answers, dialog, capfd):
    on_answers(answers, first=read_answer(files={}, pam=tuple(PAM_ON)))
    assert run(site, "on") == 0
    assert answers.sent(2) == on_script(missing=())


def test_on_as_another_user_goes_through_sudo_and_names_that_user(site, answers, dialog, capfd):
    as_user(site, "claude-test")
    files = dict(FILES)
    files[SSHD] = SSHD_ROOT.replace("User root", "User claude-test")
    on_answers(answers, after=read_answer(files=files))
    assert run(site, "on") == 0
    calls = site.ssh_calls()
    assert [call[-1] for call in calls] == ["sudo -n sh -s", "sudo -n sh -s", f"sudo -n {PROVE}", "sudo -n sh -s"]
    assert answers.sent(2) == on_script(user="claude-test")
    assert dialog.calls()[0][-2] == WORDS.replace("session of root", "session of claude-test")


def test_a_change_that_fails_is_221_with_its_last_words_and_no_proof(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, code=3, err="sshd -t refused our ssh setting: it was taken out again, and nothing was reloaded\n")
    assert run(site, "on") == 221
    assert capfd.readouterr() == ("", ("server-setup: gex: log on: the change failed on the server (exit 3): sshd -t "
                                      "refused our ssh setting: it was taken out again, and nothing was reloaded; "
                                      "see server-setup log status\n"))
    assert len(site.ssh_calls()) == 2


def test_a_change_that_fails_saying_nothing_says_so(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, code=100)
    assert run(site, "on") == 221
    assert capfd.readouterr().err == ("server-setup: gex: log on: the change failed on the server (exit 100): it "
                                      "said nothing; see server-setup log status\n")


@pytest.mark.parametrize("how", ["lost", "time limit"])
def test_a_change_not_answering_is_203_and_may_or_may_not_be_made(site, answers, dialog, capfd, monkeypatch, how):
    answers.call(1, FRESH)
    if how == "lost":
        answers.call(2, code=255)
    else:
        monkeypatch.setattr(serverlogchange, "INSTALL_TIME_LIMIT", 0.3)
        answers.call(2, hang=True)
    assert run(site, "on") == 203
    assert capfd.readouterr() == ("", ("server-setup: gex: log on: the server stopped answering during the change: "
                                      "it may or may not have been made, and our ssh setting is taken out again by "
                                      "itself within two minutes; see server-setup log status\n"))
    assert len(site.ssh_calls()) == 2


def test_a_proof_that_does_not_answer_is_222_and_nothing_more_is_read(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2)
    answers.call(3, code=255)
    assert run(site, "on") == 222
    assert capfd.readouterr() == (said(CHANGED_ON), ("server-setup: gex: log on: a new ssh call did not come through "
                                  "our wrapper (it did not answer): our ssh setting is taken out again by itself "
                                  "within two minutes\n"))
    assert len(site.ssh_calls()) == 3


def test_a_proof_past_its_time_limit_is_222(site, answers, dialog, capfd, monkeypatch):
    monkeypatch.setattr(serverlogchange, "TIME_LIMIT", 0.3)
    answers.call(1, FRESH)
    answers.call(2)
    answers.call(3, hang=True)
    assert run(site, "on") == 222
    assert "(it did not answer)" in capfd.readouterr().err


# what the server says may be no text, and ssh itself may not start: words, never a traceback, as the change may have been made

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("action, first", [("on", FRESH), ("off", COMPLETE)])
def test_a_change_that_fails_in_words_that_are_no_text_says_them(site, answers, dialog, capfd, action, first):
    answers.call(1, first)
    answers.call(2, code=3)
    (answers.folder / "2.err").write_bytes(b"caf\xe9: refused\n")
    assert run(site, action) == 221
    assert capfd.readouterr().err == (f"server-setup: gex: log {action}: the change failed on the server (exit 3): caf\ufffd: refused; "
                                      "see server-setup log status\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_proof_in_words_that_are_no_text_says_them(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2)
    answers.call(3, code=5)
    (answers.folder / "3.err").write_bytes(b"caf\xe9\n")
    assert run(site, "on") == 222
    assert "(exit 5: caf\ufffd)" in capfd.readouterr().err


@pytest.fixture
def ssh_starts(monkeypatch):
    """ssh starts for the first so many calls, and cannot be started after them."""
    real, begun = subprocess.run, []

    def only(number):
        def run(argv, *args, **more):
            if "ssh" in os.path.basename(argv[0]):
                if len(begun) == number:
                    raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
                begun.append(argv)
            return real(argv, *args, **more)
        monkeypatch.setattr(subprocess, "run", run)
    return only


CANNOT = "ssh cannot be started (Resource temporarily unavailable)"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_read_whose_ssh_cannot_be_started_is_203(site, answers, dialog, capfd, ssh_starts):
    ssh_starts(0)
    assert run(site, "on") == 203
    assert capfd.readouterr() == ("", f"server-setup: gex: log: {CANNOT}: nothing was read\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("action, first", [("on", FRESH), ("off", COMPLETE)])
def test_a_change_whose_ssh_cannot_be_started_is_203_and_was_not_made(site, answers, dialog, capfd, ssh_starts, action, first):
    answers.call(1, first)
    ssh_starts(1)
    assert run(site, action) == 203
    assert capfd.readouterr().err == f"server-setup: gex: log {action}: {CANNOT}: nothing was changed\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_proof_whose_ssh_cannot_be_started_is_222(site, answers, dialog, capfd, ssh_starts):
    answers.call(1, FRESH)
    answers.call(2)
    ssh_starts(2)
    assert run(site, "on") == 222
    assert capfd.readouterr().err == (f"server-setup: gex: log on: a new ssh call did not come through our wrapper ({CANNOT}): our ssh setting is "
                                      "taken out again by itself within two minutes\n")


def test_a_proof_that_answers_without_kept_is_222_with_its_words(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2)
    answers.call(3, code=5, err="Failed to stop server-tools-log-revert.timer: Unit not loaded.\n")
    assert run(site, "on") == 222
    assert capfd.readouterr().err == ("server-setup: gex: log on: a new ssh call did not come through our wrapper "
                                      "(exit 5: Failed to stop server-tools-log-revert.timer: Unit not loaded.): our "
                                      "ssh setting is taken out again by itself within two minutes\n")


def test_a_proof_exiting_0_without_kept_is_not_a_proof(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2)
    answers.call(3, "something else\n")
    assert run(site, "on") == 222
    assert "(exit 0: it said nothing)" in capfd.readouterr().err


def test_a_read_again_not_complete_is_221_naming_what_is_not(site, answers, dialog, capfd):
    on_answers(answers, after=read_answer(pam=tuple(PAM_ON)))
    assert run(site, "on") == 221
    out = capfd.readouterr().out
    assert out.endswith(said(
        "log: Ubuntu's message of the day is on for ssh sessions (2 pam_motd lines not marked)",
        "log not complete (8 of 9)"))


def test_a_first_read_not_answering_is_203_and_asks_nothing(site, answers, dialog, capfd):
    answers.call(1, code=255)
    assert run(site, "on") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)
    assert dialog.calls() == []


# log off

def test_off_with_nothing_of_ours_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    assert run(site, "off") == 0
    assert capfd.readouterr() == (said("log off: already off (none of our files; Ubuntu's message of the day not "
                                       "marked): nothing changed"), "")
    assert len(site.ssh_calls()) == 1


def test_off_dry_run_says_each_thing_it_would_do(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    assert run(site, "off", dry_run=True) == 0
    assert capfd.readouterr() == (said(
        f"log off: would remove {WRAPPER}", f"log off: would remove {SSHD}", f"log off: would remove {TMPFILES}",
        f"log off: would remove {RULES}", "log off: would put back auditd.conf's values as log on found them",
        "log off: would turn Ubuntu's message of the day back on for ssh sessions",
        "log off: tlog and auditd stay installed", "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1


def test_off_takes_the_ssh_setting_out_first_puts_back_the_values_and_reads_again(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    answers.call(2)
    answers.call(3, AFTER_OFF)
    assert run(site, "off") == 0
    assert capfd.readouterr() == (said("log off: the change was made",
                                       "log off: done: none of our files, Ubuntu's message of the day on again; tlog "
                                       "and auditd stay installed"), "")
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s", "sh -s", "sh -s"]
    assert (answers.sent(1), answers.sent(2), answers.sent(3)) == (READ, off_script(), READ)
    assert dialog.calls() == []


def test_off_without_saved_values_puts_none_back(site, answers, dialog, capfd):
    files = dict(FILES)
    files[SAVED] = None
    answers.call(1, read_answer(files=files))
    answers.call(2)
    answers.call(3, AFTER_OFF)
    assert run(site, "off") == 0
    assert answers.sent(2) == off_script(saved=())


def test_off_puts_back_only_saved_values_that_are_plain_words(site, answers, dialog, capfd):
    files = dict(FILES)
    files[SAVED] = "max_log_file = 8\nnum_logs = 5; rm -rf /\nmax_log_file_action=keep_logs\nspace_left = 75\n"
    answers.call(1, read_answer(files=files))
    answers.call(2)
    answers.call(3, AFTER_OFF)
    assert run(site, "off") == 0
    assert answers.sent(2) == off_script(saved=(("max_log_file", "8"), ("max_log_file_action", "keep_logs")))


def test_off_with_only_the_message_of_the_day_marked_still_unmarks_it(site, answers, dialog, capfd):
    answers.call(1, read_answer(files={}, pam=tuple(PAM_OFF)))
    answers.call(2)
    answers.call(3, AFTER_OFF)
    assert run(site, "off") == 0
    assert answers.sent(2) == off_script(saved=())


def test_off_as_another_user_goes_through_sudo(site, answers, dialog, capfd):
    as_user(site, "claude-test")
    answers.call(1, COMPLETE)
    answers.call(2)
    answers.call(3, AFTER_OFF)
    assert run(site, "off") == 0
    assert [call[-1] for call in site.ssh_calls()] == ["sudo -n sh -s"] * 3


def test_off_left_not_complete_is_221_naming_what_is_left(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    answers.call(2)
    answers.call(3, read_answer(files={WRAPPER: WRAPPER_TEXT, SAVED: "max_log_file = 8\n"}, pam=tuple(PAM_OFF)))
    assert run(site, "off") == 221
    assert capfd.readouterr().out == said("log off: the change was made", f"log off: still there: {WRAPPER}",
                                          f"log off: still there: {SAVED}",
                                          "log off: Ubuntu's message of the day is still off for ssh sessions",
                                          "log off: not complete")


def test_off_change_failing_is_221_with_its_last_words(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    answers.call(2, code=1, err="Job for ssh.service failed.\n")
    assert run(site, "off") == 221
    assert capfd.readouterr() == ("", ("server-setup: gex: log off: the change failed on the server (exit 1): Job for "
                                      "ssh.service failed.; see server-setup log status\n"))
    assert len(site.ssh_calls()) == 2


def test_off_change_not_answering_is_203(site, answers, dialog, capfd):
    answers.call(1, COMPLETE)
    answers.call(2, code=255)
    assert run(site, "off") == 203
    assert capfd.readouterr() == ("", ("server-setup: gex: log off: the server stopped answering during the change: it "
                                      "may or may not have been made; see server-setup log status\n"))


