"""Tier 2: server-setup block report against an invented server (Miao task 74b; Settled 112; PLAN.md "server-setup: the
offline kit"). The stand-in ssh answers from a folder (AFTER_TEST_SSH_ANSWERS). REPORT is the server's side, proved on a
test machine (13 December 2026) before it was written here; the answers below are invented in the shape it gave there:
the kernel's log lines of the block, ausearch's interpreted connect records, and the users."""
import pytest
from test_server_log import NOT_ANSWERING, Answers, as_user, said

from servertools import serverblockreport, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


REPORT = """\
s=$(cat /run/server-tools-block.since 2>/dev/null)
e=$(cat /run/server-tools-block.ended 2>/dev/null)
echo "@@since@@ $s"
echo "@@ended@@ $e"
[ -n "$s" ] || exit 0
echo "@@kernel@@"
if [ -n "$(journalctl -k -b -n 1 -q --no-pager -o short 2>/dev/null)" ] && said=$(journalctl -k --since "$s" ${e:+--until "$e"} --no-pager -o cat); then printf '%s\\n' "$said" | grep 'SERVER-TOOLS-BLOCKED '; else echo @@unread@@; fi
echo "@@audit@@"
if [ -n "$e" ]; then
  said=$(ausearch --input-logs -k server-tools-connect -i --start "$(date -d "$s" +%x)" "$(date -d "$s" +%T)" --end "$(date -d "$e" +%x)" "$(date -d "$e" +%T)" 2>&1); code=$?
else
  said=$(ausearch --input-logs -k server-tools-connect -i --start "$(date -d "$s" +%x)" "$(date -d "$s" +%T)" 2>&1); code=$?
fi
if [ -n "$e" ]; then rules=$(cat /run/server-tools-block.rules 2>/dev/null || echo 2); else rules=$(auditctl -l 2>/dev/null | grep -c key=server-tools-connect); fi
if [ "$(systemctl is-active auditd 2>/dev/null)" != active ]; then echo "@@notseen@@ auditd does not run"
elif auditctl -s 2>/dev/null | grep -q '^enabled 0'; then echo "@@notseen@@ the kernel's audit is switched off"
elif [ "$rules" -lt 2 ]; then echo "@@notseen@@ $rules of its 2 audit rules is loaded"
elif [ "$code" -ne 0 ] && ! printf '%s\\n' "$said" | grep -qx '<no matches>'; then echo "@@notseen@@ ausearch: $(printf '%s\\n' "$said" | tail -n 1)"
fi
printf '%s\\n' "$said" | grep -E '^type=(SYSCALL|SOCKADDR) '
echo "@@users@@"
getent passwd | cut -d: -f1,3
echo "@@end@@"
"""

def kernel(dst, proto, dport=None, uid=None):
    ports = f"SPT=40001 DPT={dport} " if dport else ""
    who = f"UID={uid} GID={uid} " if uid is not None else ""
    return (f"SERVER-TOOLS-BLOCKED IN= OUT=ens5 SRC=10.0.0.5 DST={dst} LEN=60 TOS=0x00 PREC=0x00 TTL=64 ID=1 DF "
            f"PROTO={proto} {ports}WINDOW=64240 RES=0x00 SYN URGP=0 {who}\n")


def connect(serial, family, addr, port, exe, syscall="connect"):
    stamp = f"msg=audit(12/13/26 12:01:{serial % 60:02d}.295:{serial})"
    return (f"type=SOCKADDR {stamp} : saddr={{ saddr_fam={family} laddr={addr} lport={port} }} \n"
            f"type=SYSCALL {stamp} : arch=x86_64 syscall={syscall} success=no exit=EINPROGRESS(Operation now in "
            f"progress) a0=0x3 a1=0x7ffd a2=0x10 a3=0x0 items=0 ppid=2 pid=3 auid=ubuntu uid=ubuntu gid=ubuntu "
            f"tty=(none) ses=3 comm=x exe={exe} subj=unconfined key=server-tools-connect \n")


SINCE = "2026-12-13T12:01:48Z"
ENDED = "2026-12-13T12:31:48Z"
USERS = "root:0\nsystemd-resolve:991\nubuntu:1000\nopenwebui:1001\n"
BLOCKED = (kernel("198.51.100.7", "TCP", 443, 1001) * 3 + kernel("192.0.2.53", "UDP", 53, 991) * 2
           + kernel("192.0.2.53", "TCP", 53, 991) + kernel("2001:db8::9", "TCP", 443, 1001)
           + kernel("203.0.113.9", "ICMP", None, 0))
CONNECTS = (connect(100, "inet", "198.51.100.7", 443, "/data/work/envs/openwebui/bin/python3.12")
            + connect(101, "inet", "198.51.100.7", 443, "/usr/bin/curl")
            + connect(102, "inet6", "2001:db8::9", 443, "/data/work/envs/openwebui/bin/python3.12")
            + connect(103, "inet", "127.0.0.53", 53, "/data/work/envs/openwebui/bin/python3.12")
            + connect(104, "inet", "127.0.0.53", 53, "/data/work/envs/openwebui/bin/python3.12")
            + connect(105, "inet", "127.0.0.53", 53, "/usr/bin/curl")
            + connect(106, "inet", "127.0.0.1", 8000, "/data/work/envs/openwebui/bin/python3.12")
            + connect(107, "inet", "0.0.0.0", 22, "/usr/sbin/sshd")
            + connect(108, "inet6", "::", 22, "/usr/sbin/sshd")
            + connect(109, "netlink", "x", 0, "/usr/sbin/auditctl", syscall="sendto"))


def answer(since=SINCE, ended=ENDED, blocked=BLOCKED, connects=CONNECTS, users=USERS):
    return (f"@@since@@ {since}\n@@ended@@ {ended}\n@@kernel@@\n{blocked}@@audit@@\n{connects}@@users@@\n{users}"
            "@@end@@\n")


def server_of(site):
    settings = servers.read_settings(site.settings, "server-setup")
    return settings, servers.check_server(settings, "gex", "server-setup")


def run(site, **flags):
    settings, server = server_of(site)
    return serverblockreport.report(settings, server, "gex", **flags)


REPORT_LINES = [
    "block report: since 2026-12-13T12:01:48Z, until 2026-12-13T12:31:48Z: 8 packets blocked, to 5 places",
    ("block report:   3  198.51.100.7 port 443 (tcp), from openwebui: /data/work/envs/openwebui/bin/python3.12, "
     "/usr/bin/curl"),
    "block report:   2  192.0.2.53 port 53 (udp), from systemd-resolve (no connect was seen: it sent without one)",
    "block report:   1  192.0.2.53 port 53 (tcp), from systemd-resolve (no connect was seen: it sent without one)",
    "block report:   1  2001:db8::9 port 443 (tcp), from openwebui: /data/work/envs/openwebui/bin/python3.12",
    "block report:   1  203.0.113.9 (icmp), from root (no connect was seen: it sent without one)",
    ("block report: names were asked of systemd-resolved by: /data/work/envs/openwebui/bin/python3.12 (2), "
     "/usr/bin/curl (1)"),
]


# ---- the script and the reading ----

def test_the_read_is_the_one_proved_on_the_test_machine():
    assert serverblockreport.REPORT == REPORT
    assert serverblockreport.TIME_LIMIT == 120


def test_read_report_reads_the_blocked_packets_the_connects_and_the_users():
    facts = serverblockreport.read_report(answer())
    assert (facts["since"], facts["ended"]) == (SINCE, ENDED)
    assert facts["blocked"][:2] == [("198.51.100.7", "443", "tcp", "1001")] * 2
    assert facts["blocked"][-1] == ("203.0.113.9", "", "icmp", "0")
    assert len(facts["blocked"]) == 8
    assert facts["connects"][0] == ("198.51.100.7", "443", "/data/work/envs/openwebui/bin/python3.12")
    assert facts["connects"][2] == ("2001:db8::9", "443", "/data/work/envs/openwebui/bin/python3.12")
    assert len(facts["connects"]) == 9  # every connect of an inet or inet6 address; the netlink sendto passed over
    assert facts["users"] == {"0": "root", "991": "systemd-resolve", "1000": "ubuntu", "1001": "openwebui"}


def test_read_report_takes_a_packet_with_no_user_and_lines_it_does_not_know():
    facts = serverblockreport.read_report(answer(blocked=kernel("192.0.2.1", "UDP", 123) + "garbage\n",
                                                 connects="type=SOCKADDR nonsense\n", users="bad line\n"))
    assert facts["blocked"] == [("192.0.2.1", "123", "udp", "")]
    assert (facts["connects"], facts["users"]) == ([], {})


def test_read_report_of_nothing():
    assert serverblockreport.read_report("") == {"since": "", "ended": "", "blocked": [], "connects": [], "users": {}, "unread": False, "not_seen": ""}


def test_summary_counts_by_place_names_the_user_and_the_programs_and_who_asked_for_names():
    assert serverblockreport.summary(serverblockreport.read_report(answer())) == REPORT_LINES


def test_summary_while_still_on():
    lines = serverblockreport.summary(serverblockreport.read_report(answer(ended="")))
    assert lines[0] == "block report: since 2026-12-13T12:01:48Z, still on: 8 packets blocked, to 5 places"


def test_summary_of_a_block_that_stopped_nothing():
    lines = serverblockreport.summary(serverblockreport.read_report(answer(blocked="", connects="")))
    assert lines == ["block report: since 2026-12-13T12:01:48Z, until 2026-12-13T12:31:48Z: nothing was blocked"]


def test_summary_names_an_unknown_user_by_number_and_a_packet_with_none():
    lines = serverblockreport.summary(serverblockreport.read_report(answer(
        blocked=kernel("192.0.2.1", "UDP", 123, 4242) + kernel("192.0.2.2", "UDP", 123), connects="")))
    assert lines[1:] == [
        "block report:   1  192.0.2.1 port 123 (udp), from user 4242 (no connect was seen: it sent without one)",
        "block report:   1  192.0.2.2 port 123 (udp), from an unknown user (no connect was seen: it sent without one)"]


def test_one_packet_is_said_as_one():
    lines = serverblockreport.summary(serverblockreport.read_report(answer(blocked=kernel("192.0.2.1", "UDP", 123, 0),
                                                                           connects="")))
    assert lines[0] == ("block report: since 2026-12-13T12:01:48Z, until 2026-12-13T12:31:48Z: 1 packet blocked, to 1 "
                        "place")


# ---- the command ----

def test_report_reads_once_as_root_and_says_each_line(site, answers, capfd):
    answers.call(1, answer())
    assert run(site) == 0
    assert capfd.readouterr() == (said(*REPORT_LINES), "")
    assert answers.sent(1) == REPORT
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s"]


def test_report_as_another_user_goes_through_sudo(site, answers):
    as_user(site, "ubuntu")
    answers.call(1, answer())
    run(site)
    assert [call[-1] for call in site.ssh_calls()] == ["sudo -n sh -s"]


def test_report_with_out_writes_the_lines_to_a_file_named_for_the_block(site, answers, tmp_path, capfd):
    answers.call(1, answer())
    out = tmp_path / "reports here"
    assert run(site, out=str(out)) == 0
    written = out / "block-report-2026-12-13T120148Z.txt"
    assert written.read_text(encoding="utf-8") == "".join(line + "\n" for line in REPORT_LINES)
    assert capfd.readouterr().out == said(*REPORT_LINES, f"block report: written to {written}")


def test_report_with_out_never_writes_over_a_report_already_there(site, answers, tmp_path, capfd):
    answers.call(1, answer())
    out = tmp_path / "reports"
    out.mkdir()
    (out / "block-report-2026-12-13T120148Z.txt").write_text("kept\n", encoding="utf-8")
    assert run(site, out=str(out)) == 0
    assert (out / "block-report-2026-12-13T120148Z.txt").read_text(encoding="utf-8") == "kept\n"
    assert (out / "block-report-2026-12-13T120148Z-2.txt").read_text(encoding="utf-8").startswith("block report: since")


def test_report_with_out_that_is_a_file_is_refused_before_reading(site, answers, tmp_path, capfd):
    a_file = tmp_path / "a file"
    a_file.write_text("x", encoding="utf-8")
    assert run(site, out=str(a_file)) == 2
    assert capfd.readouterr() == ("", said(f"block report: {a_file} is not a folder"))
    assert site.ssh_calls() == []


def test_report_when_no_block_has_been_on_says_so(site, answers, capfd):
    answers.call(1, "@@since@@ \n@@ended@@ \n")
    assert run(site) == 0
    assert capfd.readouterr().out == said(
        "block report: no block has been on since the server last started: nothing to report")


def test_report_not_answering_is_203(site, answers, capfd):
    answers.call(1, code=255)
    assert run(site) == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_report_past_its_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverblockreport, "TIME_LIMIT", 0.5)
    answers.call(1, hang=True)
    assert run(site) == 203
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.5 seconds: nothing was read.\n"


def test_report_whose_read_fails_is_225(site, answers, capfd):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site) == 225
    assert capfd.readouterr().err == said("block report: the read failed on the server (exit 1): sudo: a password is "
                                          "required")


# ---- the server's own name, never the tests' (found in 74a's and 74c's round 1: "gex" written into messages) ----

@pytest.mark.parametrize("answer", ["REPORT", "NONE", None])
def test_messages_name_the_server_they_are_given(site, answers, capfd, answer):
    if answer is None:
        answers.call(1, code=255)
    else:
        answers.call(1, globals()["answer"]() if answer == "REPORT" else "@@since@@ \n@@ended@@ \n")
    settings, server = server_of(site)
    serverblockreport.report(settings, server, "lab")
    out, err = capfd.readouterr()
    assert "gex" not in out + err
    assert (out + err).startswith("server-setup: lab")
