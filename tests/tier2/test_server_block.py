"""Tier 2: server-setup block on|keep|off|status against an invented server (Miao task 74a; Settled 112; PLAN.md
"server-setup: the offline kit"). The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS) and
keeps what each was sent; the OK's dialog is the stand-in osascript, which opens nothing. The four scripts below are the
server's side, proved on a test machine (13 December 2026) before they were written here."""
import pytest
from test_server_log import NOT_ANSWERING, Answers, as_user, said
from test_server_log_change import Dialog

from servertools import serverblock, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    stand_in = Dialog(folder)
    stand_in.answer("button returned:Block, gave up:false\n")
    return stand_in


KEEP = """\
set -eu
if ! nft list table inet server-tools-block >/dev/null 2>&1; then echo @@not-on@@; exit 0; fi
systemctl stop server-tools-block-off.timer 2>/dev/null || true
rm -f /run/server-tools-block.until
echo @@kept@@
"""
OFF = """\
set -eu
if nft list table inet server-tools-block >/dev/null 2>&1; then echo @@was-on@@; else echo @@was-off@@; fi
systemctl stop server-tools-block-off.timer 2>/dev/null || true
if [ -e /run/server-tools-block-off.sh ]; then /bin/sh /run/server-tools-block-off.sh; fi
echo @@off@@
"""
ON = """\
set -eu
minutes=$1
if nft list table inet server-tools-block >/dev/null 2>&1; then echo @@already@@; exit 0; fi
cat > /run/server-tools-block-off.sh <<'OFF'
nft delete table inet server-tools-block 2>/dev/null || true
auditctl -d always,exit -F arch=b64 -S connect -F a2=16 -F key=server-tools-connect >/dev/null 2>&1 || true
auditctl -d always,exit -F arch=b64 -S connect -F a2=28 -F key=server-tools-connect >/dev/null 2>&1 || true
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.ended
rm -f /run/server-tools-block.until
OFF
systemctl stop server-tools-block-off.timer 2>/dev/null || true
systemctl reset-failed server-tools-block-off.timer server-tools-block-off.service 2>/dev/null || true
systemd-run --quiet --unit server-tools-block-off --on-active="${minutes}m" --timer-property=AccuracySec=1s /bin/sh /run/server-tools-block-off.sh
date -u -d "+$minutes minutes" +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.until
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.since
rm -f /run/server-tools-block.ended
nft -f - <<'NFT'
table inet server-tools-block {
  chain out {
    type filter hook output priority 0; policy accept;
    oif "lo" accept
    ct state established,related accept
    udp sport 68 udp dport 67 accept
    limit rate 20/second burst 100 packets log prefix "SERVER-TOOLS-BLOCKED " flags skuid
    drop
  }
}
NFT
auditctl -a always,exit -F arch=b64 -S connect -F a2=16 -F key=server-tools-connect >/dev/null
auditctl -a always,exit -F arch=b64 -S connect -F a2=28 -F key=server-tools-connect >/dev/null
echo @@on@@
"""
STATUS = """\
if nft list table inet server-tools-block >/dev/null 2>&1; then echo "@@on@@ yes"; else echo "@@on@@ no"; fi
for part in since until ended; do echo "@@$part@@ $(cat /run/server-tools-block.$part 2>/dev/null)"; done
echo "@@rules@@ $(auditctl -l 2>/dev/null | grep -c 'key=server-tools-connect')"
"""

PROVE = "nft list table inet server-tools-block >/dev/null && echo @@through@@"
WORDS = ("Block every new outgoing connection from gex for 90 minutes? Every project's jobs there lose the internet "
         "meanwhile; answers to connections made to it (our ssh) still pass. It goes by itself after 90 minutes.")
ON_NOW = "@@on@@ yes\n@@since@@ 2026-12-13T11:53:59Z\n@@until@@ 2026-12-13T13:23:59Z\n@@ended@@ \n@@rules@@ 2\n"
KEPT_NOW = "@@on@@ yes\n@@since@@ 2026-12-13T11:53:59Z\n@@until@@ \n@@ended@@ \n@@rules@@ 2\n"
OFF_NOW = "@@on@@ no\n@@since@@ 2026-12-13T11:53:59Z\n@@until@@ \n@@ended@@ 2026-12-13T11:54:04Z\n@@rules@@ 0\n"
NEVER = "@@on@@ no\n@@since@@ \n@@until@@ \n@@ended@@ \n@@rules@@ 0\n"


def server_of(site):
    settings = servers.read_settings(site.settings, "server-setup")
    return settings, servers.check_server(settings, "gex", "server-setup")


def run(site, verb, **flags):
    settings, server = server_of(site)
    return getattr(serverblock, verb)(settings, server, "gex", **flags)


def commands(site):
    return [call[-1] for call in site.ssh_calls()]


# ---- the scripts and the read ----

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_scripts_are_the_ones_proved_on_the_test_machine():
    assert (serverblock.ON, serverblock.OFF, serverblock.KEEP, serverblock.STATUS, serverblock.PROVE) == (
        ON, OFF, KEEP, STATUS, PROVE)
    assert (serverblock.MINUTES, serverblock.TIME_LIMIT) == (90, 120)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_block_lets_the_machine_renew_its_address_and_lets_no_other_new_packet_out():
    """Ning, 24 December 2026: the block stopped the DHCP renewal (udp to port 67); an address lost takes ssh with it."""
    table = serverblock.ON.split("<<'NFT'\n")[1].split("\nNFT\n")[0]
    rules = [line.strip() for line in table.splitlines()][3:-2]
    assert rules == [
        'oif "lo" accept',
        "ct state established,related accept",
        "udp sport 68 udp dport 67 accept",
        'limit rate 20/second burst 100 packets log prefix "SERVER-TOOLS-BLOCKED " flags skuid',
        "drop",
    ]


@pytest.mark.parametrize("text, facts", [
    (ON_NOW, {"on": True, "since": "2026-12-13T11:53:59Z", "until": "2026-12-13T13:23:59Z", "ended": "", "rules": 2}),
    (OFF_NOW, {"on": False, "since": "2026-12-13T11:53:59Z", "until": "", "ended": "2026-12-13T11:54:04Z", "rules": 0}),
    ("", {"on": False, "since": "", "until": "", "ended": "", "rules": 0}),
    ("@@on@@ yes\n@@rules@@ many\nnoise\n", {"on": True, "since": "", "until": "", "ended": "", "rules": 0}),
])
def test_read_status_reads_the_marked_lines(text, facts):
    assert serverblock.read_status(text) == facts


# ---- status ----

@pytest.mark.parametrize("answer, out", [
    (ON_NOW, said("block: on since 2026-12-13T11:53:59Z; it goes by itself at 2026-12-13T13:23:59Z")),
    (KEPT_NOW, said("block: on since 2026-12-13T11:53:59Z, kept: it goes only with block off or a reboot")),
    (OFF_NOW, said("block: off (the last block ran from 2026-12-13T11:53:59Z to 2026-12-13T11:54:04Z)")),
    (NEVER, said("block: off")),
])
def test_status_says_how_the_block_stands(site, answers, capfd, answer, out):
    answers.call(1, answer)
    assert run(site, "status") == 0
    assert capfd.readouterr() == (out, "")
    assert answers.sent(1) == STATUS
    assert commands(site) == ["sh -s"]


def test_status_says_when_the_audit_rules_are_missing_while_on(site, answers, capfd):
    answers.call(1, ON_NOW.replace("@@rules@@ 2", "@@rules@@ 0"))
    assert run(site, "status") == 0
    assert capfd.readouterr().out == said(
        "block: on since 2026-12-13T11:53:59Z; it goes by itself at 2026-12-13T13:23:59Z",
        "block: but the audit rules that name the program behind each attempt are not loaded (0 of 2)")


def test_a_user_who_is_not_root_goes_through_sudo(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, NEVER)
    run(site, "status")
    assert commands(site) == ["sudo -n sh -s"]


def test_a_server_not_answering_is_203(site, answers, capfd):
    answers.call(1, err="ssh: connect to host 203.0.113.7 port 22: Connection timed out\n", code=255)
    assert run(site, "status") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_a_read_that_fails_is_225(site, answers, capfd):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site, "status") == 225
    assert capfd.readouterr().err == said("block: the read failed on the server (exit 1): sudo: a password is required")


def test_a_read_past_its_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverblock, "TIME_LIMIT", 0.5)
    answers.call(1, hang=True)
    assert run(site, "status") == 203
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.5 seconds: nothing was read.\n"


# ---- on ----

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_asks_then_blocks_for_90_minutes_and_proves_ssh_still_comes_through(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, "@@on@@\n")
    answers.call(3, "@@through@@\n")
    assert run(site, "block_on") == 0
    assert commands(site) == ["sh -s", "sh -s 90", PROVE]
    assert (answers.sent(1), answers.sent(2)) == (STATUS, ON)
    assert dialog.calls()[0][-2:] == [WORDS, "Block"]
    assert capfd.readouterr() == (said(
        "block on: every new outgoing connection from gex is blocked and logged, with the program behind it, for 90 "
        "minutes; then it goes by itself (block keep to keep it, block off to end it)",
        "block on: a new ssh call still comes through"), "")


def test_on_takes_its_minutes(site, answers, dialog):
    answers.call(1, NEVER)
    answers.call(2, "@@on@@\n")
    answers.call(3, "@@through@@\n")
    assert run(site, "block_on", minutes=15) == 0
    assert commands(site)[1] == "sh -s 15"
    assert "for 15 minutes?" in dialog.calls()[0][-2]


def test_on_as_another_user_goes_through_sudo_for_the_proof_too(site, answers, dialog):
    as_user(site, "ubuntu")
    answers.call(1, NEVER)
    answers.call(2, "@@on@@\n")
    answers.call(3, "@@through@@\n")
    assert run(site, "block_on") == 0
    assert commands(site) == ["sudo -n sh -s", "sudo -n sh -s 90", f"sudo -n {PROVE}"]


def test_on_when_already_on_changes_nothing_and_asks_nothing(site, answers, dialog, capfd):
    answers.call(1, ON_NOW)
    assert run(site, "block_on") == 0
    assert capfd.readouterr().out == said("block on: already on since 2026-12-13T11:53:59Z: nothing changed")
    assert dialog.calls() == []
    assert len(commands(site)) == 1


def test_on_dry_run_says_what_it_would_do_and_asks_nothing(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    assert run(site, "block_on", dry_run=True) == 0
    assert capfd.readouterr().out == said(
        "block on: would block and log every new outgoing connection from gex for 90 minutes, with the program behind "
        "it; nothing was changed")
    assert dialog.calls() == []
    assert len(commands(site)) == 1


@pytest.mark.parametrize("out, err, code, why", [
    ("button returned:Block, gave up:true\n", "", 0, "nobody answered the dialog in 5 minutes"),
    ("", "execution error: User canceled. (-128)\n", 1, "the dialog was cancelled"),
    ("button returned:Cancel, gave up:false\n", "", 0, "the dialog's answer was not Block"),
])
def test_on_not_approved_is_227_and_changes_nothing(site, answers, dialog, capfd, out, err, code, why):
    answers.call(1, NEVER)
    dialog.answer(out, err, code)
    assert run(site, "block_on") == 227
    assert capfd.readouterr() == ("", said(f"not approved: {why}; nothing was changed"))
    assert len(commands(site)) == 1


def test_on_that_finds_it_on_meanwhile_says_so(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, "@@already@@\n")
    assert run(site, "block_on") == 0
    assert capfd.readouterr().out == said("block on: already on: nothing changed")
    assert len(commands(site)) == 2


def test_on_whose_change_fails_is_225(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, err="Error: Could not process rule: No such file or directory\n", code=1)
    assert run(site, "block_on") == 225
    assert capfd.readouterr().err == said(
        "block on: the change failed on the server (exit 1): Error: Could not process rule: No such file or directory; "
        "see server-setup block status")
    assert len(commands(site)) == 2


def test_on_whose_change_says_nothing_known_is_225(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, "")
    assert run(site, "block_on") == 225
    assert "block on: the change failed on the server (exit 0): it said nothing" in capfd.readouterr().err


def test_on_when_the_server_stops_answering_during_the_change_is_203(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, code=255)
    assert run(site, "block_on") == 203
    assert capfd.readouterr().err == said(
        "block on: the server stopped answering during the change: the block may or may not be on; if it is, it goes "
        "by itself within 90 minutes; see server-setup block status")


def test_on_whose_proof_fails_is_226_and_says_the_block_goes_by_itself(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, "@@on@@\n")
    answers.call(3, code=255)
    assert run(site, "block_on") == 226
    out, err = capfd.readouterr()
    assert out == said(
        "block on: every new outgoing connection from gex is blocked and logged, with the program behind it, for 90 "
        "minutes; then it goes by itself (block keep to keep it, block off to end it)")
    assert err == said("block on: a new ssh call did not come through (it did not answer): the block goes by itself "
                       "within 90 minutes")


def test_on_whose_proof_answers_wrongly_is_226_with_its_words(site, answers, dialog, capfd):
    answers.call(1, NEVER)
    answers.call(2, "@@on@@\n")
    answers.call(3, err="nft: no such table\n", code=1)
    assert run(site, "block_on") == 226
    assert "(exit 1: nft: no such table)" in capfd.readouterr().err


# ---- keep and off ----

def test_keep_cancels_the_timer(site, answers, capfd):
    answers.call(1, "@@kept@@\n")
    assert run(site, "block_keep") == 0
    assert capfd.readouterr() == (said("block keep: kept: it goes only with block off or a reboot"), "")
    assert (commands(site), answers.sent(1)) == (["sh -s"], KEEP)


def test_keep_when_not_on_is_224(site, answers, capfd):
    answers.call(1, "@@not-on@@\n")
    assert run(site, "block_keep") == 224
    assert capfd.readouterr() == ("", said("block keep: the block is not on"))


def test_off_ends_the_block(site, answers, capfd):
    answers.call(1, "@@was-on@@\n@@off@@\n")
    assert run(site, "block_off") == 0
    assert capfd.readouterr() == (said("block off: done: new outgoing connections pass again"), "")
    assert (commands(site), answers.sent(1)) == (["sh -s"], OFF)


def test_off_when_it_was_not_on_says_so(site, answers, capfd):
    answers.call(1, "@@was-off@@\n@@off@@\n")
    assert run(site, "block_off") == 0
    assert capfd.readouterr().out == said("block off: the block was not on: nothing changed")


@pytest.mark.parametrize("answer, out", [
    (ON_NOW, "block off: would end the block (on since 2026-12-13T11:53:59Z); nothing was changed"),
    (NEVER, "block off: the block is not on: nothing to do"),
])
def test_off_dry_run_reads_and_changes_nothing(site, answers, capfd, answer, out):
    answers.call(1, answer)
    assert run(site, "block_off", dry_run=True) == 0
    assert capfd.readouterr().out == said(out)
    assert answers.sent(1) == STATUS


@pytest.mark.parametrize("verb", ["block_keep", "block_off"])
def test_keep_and_off_that_fail_are_225(site, answers, capfd, verb):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site, verb) == 225
    assert capfd.readouterr().err == said(
        f"{verb.replace('_', ' ')}: the change failed on the server (exit 1): sudo: a password is required; see "
        "server-setup block status")


@pytest.mark.parametrize("verb", ["block_keep", "block_off"])
def test_keep_and_off_not_answering_are_203(site, answers, capfd, verb):
    answers.call(1, code=255)
    assert run(site, verb) == 203
    assert capfd.readouterr().err == said(
        f"{verb.replace('_', ' ')}: the server did not answer: see server-setup block status")


# ---- the server's own name, never the tests' (found in round 1: "gex" written into the messages) ----

@pytest.mark.parametrize("verb, flags, answer", [
    ("status", {}, ON_NOW), ("status", {}, None), ("block_on", {"dry_run": True}, NEVER),
    ("block_keep", {}, "@@not-on@@\n"), ("block_off", {}, "@@was-on@@\n@@off@@\n")])
def test_messages_name_the_server_they_are_given(site, answers, capfd, verb, flags, answer):
    if answer is None:
        answers.call(1, code=255)
    else:
        answers.call(1, answer)
    settings, server = server_of(site)
    getattr(serverblock, verb)(settings, server, "lab", **flags)
    out, err = capfd.readouterr()
    assert "gex" not in out + err
    assert (out + err).startswith("server-setup: lab")
