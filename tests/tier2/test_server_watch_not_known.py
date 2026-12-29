"""Tier 2: "none" said of a watch that did not watch is "not known", for `names report` and `block report`; `names start` and `block keep` look before they say "watching" and "kept" (gardener's Request 117, point 7; PLAN.md, Settled 368). Their reports are the proof
that no name was asked for outside. The scripts run here, by the real sh, in a folder that stands for /run, with stand-ins (tests/stubs/watch, tests/stubs/block). What each program really says was seen on Ubuntu 26.04 on 29 December 2026."""
import subprocess

import pytest
from conftest import STUBS
from test_server_block_looked import box  # noqa: F401
from test_server_block_report import BLOCKED, CONNECTS, ENDED, SINCE, USERS
from test_server_block_report import answer as block_answer
from test_server_block_report import answers as block_answers  # noqa: F401
from test_server_block_report import run as block_report
from test_server_names import WATCH, answers, run  # noqa: F401

from servertools import serverblock, serverblockreport, servernames

NAMES, REFUSED = "server-tools-names", "Failed to connect to query monitoring service /run/systemd/resolve/io.systemd.Resolve.Monitor: Connection refused"
HEAD = "names report: since 2026-12-29T08:00:00Z, until 2026-12-29T09:30:00Z"


@pytest.fixture
def there(tmp_path, monkeypatch):
    """A machine: run(script, words) gives (exit code, its lines, its last words on stderr)."""
    class There:
        folder, run_folder = tmp_path, tmp_path / "run"

        def run(self, script, *words):
            done = subprocess.run(["sh", "-s", "--", *words], input=script.replace("/run/", f"{tmp_path}/run/"), capture_output=True, text=True, check=False)
            return done.returncode, done.stdout.splitlines(), (done.stderr.splitlines() or [""])[-1]

        def put(self, name, text):
            (tmp_path / name).write_text(text, encoding="utf-8")
    stubs = tmp_path / "bin"
    stubs.mkdir()
    for name in ("systemctl", "systemd-run", "sleep", "ausearch", "auditctl", "journalctl", "getent"):
        (stubs / name).symlink_to(STUBS / "watch" / "stand-in")
    monkeypatch.setenv("WATCH_TEST", str(tmp_path))
    monkeypatch.setenv("PATH", f"{stubs}:/usr/bin:/bin")
    (tmp_path / "run").mkdir()
    return There()


# names

def watched(there, state="inactive", ended="2026-12-29T09:30:00Z", how=None, stopped=False, watch=""):
    """What `names report` makes of a machine that a watch has left so."""
    for name, text in ((".since", "2026-12-29T08:00:00Z\n"), (".ended", ended and f"{ended}\n"), (".how", how and f"{how}\n"), (".stopped", stopped and "\n"), (".txt", watch)):
        if text:
            there.put(f"run/{NAMES}{name}", text)
    there.put(f"active-{NAMES}", state)
    code, lines, _ = there.run(servernames.READ)
    assert code == 0
    return servernames.read_watch("\n".join(lines))


@pytest.mark.parametrize("left, why", [
    ({"state": "failed", "how": "exit-code exited", "watch": f"{REFUSED}\n"}, f"the watch ended by itself ({REFUSED})"),
    ({"how": "success exited"}, "the watch ended by itself (it said nothing)"),
    ({"state": "failed", "how": "signal killed"}, "the watch ended by itself (it said nothing)"),
    ({"how": None}, "how the watch ended was not noted, by an older release")], ids=["no resolved", "it went", "it was killed", "an older release"])
def test_a_watch_that_ended_by_itself_is_no_proof(there, left, why):
    assert servernames.summary(watched(there, **left)) == [f"{HEAD}: which names were looked up is not known: {why}"]


def test_what_it_saw_until_then_is_said_too(there):
    lines = servernames.summary(watched(there, how="exit-code exited", watch=f"→ Q: a.example IN A\n{REFUSED}\n"))
    assert lines == [f"{HEAD}: which names were looked up is not known: the watch ended by itself ({REFUSED})", "names report: seen until it ended: 1 lookup of 1 name", "names report:    1  a.example A"]


def test_one_that_never_began_is_not_still_watching(there):
    assert servernames.summary(watched(there, ended="")) == ["names report: since 2026-12-29T08:00:00Z: which names were looked up is not known: the watch did not begin"]


@pytest.mark.parametrize("left", [{"state": "failed", "how": "timeout killed"}, {"how": "success killed", "stopped": True}], ids=["its time was over", "stopped by hand"])
def test_a_whole_watch_that_saw_nothing_is_a_none(there, left):
    assert servernames.summary(watched(there, **left)) == [f"{HEAD}: no name was looked up"]


def test_one_that_still_watches_is_said_so(there):
    assert servernames.summary(watched(there, state="active", ended="")) == ["names report: since 2026-12-29T08:00:00Z, still watching: no name was looked up"]


def test_report_ends_with_228_where_it_is_not_known(site, answers, capfd):  # noqa: F811
    answers.call(1, f"@@running@@ failed\n@@since@@ 2026-12-29T08:00:00Z\n@@ended@@ 2026-12-29T09:30:00Z\n@@how@@ exit-code exited\n@@watch@@\n{WATCH}@@end@@\n")
    assert run(site, "names_report") == 228
    assert "is not known: the watch ended by itself (it said nothing)" in capfd.readouterr().out


def test_start_does_not_say_watching_of_one_that_ended_at_once(there):
    there.put(f"active-{NAMES}", "failed")
    there.put(f"run/{NAMES}.txt", f"{REFUSED}\n")
    for old in ("how", "stopped", "ended"):
        there.put(f"run/{NAMES}.{old}", "of the last one\n")
    code, lines, why = there.run(servernames.START, "90")
    assert (code, why) == (1, REFUSED) and "@@started@@" not in lines
    assert not [old for old in ("how", "stopped", "ended") if (there.run_folder / f"{NAMES}.{old}").exists()]


def test_how_it_ended_is_noted_by_systemds_own_word_and_a_stop_by_hand_by_ours(there):
    there.put(f"active-{NAMES}", "failed")
    there.run(servernames.START, "90")
    done = subprocess.run(["sh", str(there.run_folder / f"{NAMES}-ended.sh")], env={"PATH": "/usr/bin:/bin", "SERVICE_RESULT": "timeout", "EXIT_CODE": "killed"}, check=False)
    assert done.returncode == 0 and (there.run_folder / f"{NAMES}.how").read_text(encoding="utf-8") == "timeout killed\n" and (there.run_folder / f"{NAMES}.ended").exists()
    there.put(f"active-{NAMES}", "active")
    assert there.run(servernames.STOP) == (0, ["@@stopped@@"], "") and (there.run_folder / f"{NAMES}.stopped").exists()


# block report

@pytest.fixture
def blocked(there):
    """A machine whose block has ended, and has stopped something, with auditd running."""
    there.put("run/server-tools-block.since", f"{SINCE}\n")
    there.put("run/server-tools-block.ended", f"{ENDED}\n")
    there.put("active-auditd", "active")
    there.put("journalctl", BLOCKED)
    there.put("auditctl", "enabled 1\n")
    there.put("ausearch", CONNECTS)
    there.put("getent", USERS)

    def report():
        code, lines, _ = there.run(serverblockreport.REPORT.replace("$(date -d", "$(echo"))
        assert code == 0
        return serverblockreport.read_report("\n".join(lines))
    there.report = report
    return there


@pytest.mark.parametrize("wrong, why", [
    ({"active-auditd": "inactive"}, "auditd does not run"),
    ({"auditctl": "enabled 0\n"}, "the kernel's audit is switched off"),
    ({"ausearch": "stat: No such file or directory\n", "ausearch.code": "1"}, "ausearch: stat: No such file or directory")], ids=["no auditd", "switched off", "no log"])
def test_programs_that_nobody_looked_for_are_not_known(blocked, wrong, why):
    for name, text in wrong.items():
        blocked.put(name, text)
    lines = serverblockreport.summary(blocked.report())
    assert lines[1] == f"block report: which programs sent them is not known: {why}" and "it sent without one" not in "\n".join(lines)


def test_while_it_is_on_its_two_rules_are_counted(blocked):
    (blocked.run_folder / "server-tools-block.ended").unlink()
    blocked.put("auditctl", "enabled 1\n-a always,exit -F arch=b64 -S connect -F a2=16 -F key=server-tools-connect\n")
    assert "block report: which programs sent them is not known: 1 of its 2 audit rules is loaded" in serverblockreport.summary(blocked.report())


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_block_that_ended_without_its_rules_did_not_see_the_programs(blocked):
    """A restart of auditd takes them away (seen on Ubuntu 26.04), as `cleanroom open` makes it beside a block that is kept. How many were left is noted as it ends."""
    way_back = serverblock.ON.split("<<'OFF'\n")[1].split("\nOFF\n")[0]
    assert way_back.index("server-tools-block.rules") < way_back.index("auditctl -d")
    blocked.put("run/server-tools-block.rules", "0\n")
    assert "block report: which programs sent them is not known: 0 of its 2 audit rules is loaded" in serverblockreport.summary(blocked.report())
    blocked.put("run/server-tools-block.rules", "2\n")
    assert "not known" not in "\n".join(serverblockreport.summary(blocked.report()))


def test_no_matches_is_an_answer(blocked):
    blocked.put("ausearch", "<no matches>\n")
    blocked.put("ausearch.code", "1")
    assert any("no connect was seen: it sent without one" in line for line in serverblockreport.summary(blocked.report()))


def test_a_whole_one_names_the_programs(blocked):
    assert any("/data/work/envs/openwebui/bin/python3.12" in line for line in serverblockreport.summary(blocked.report()))


def test_a_block_that_stopped_nothing_needs_no_programs(blocked):
    blocked.put("journalctl", "another line\n")
    blocked.put("active-auditd", "inactive")
    facts = blocked.report()
    assert facts["not_seen"] == "auditd does not run" and serverblockreport.summary(facts) == [f"block report: since {SINCE}, until {ENDED}: nothing was blocked"]


def test_block_report_ends_with_225_where_the_programs_are_not_known(site, block_answers, capfd):  # noqa: F811
    block_answers.call(1, block_answer().replace("@@audit@@\n", "@@audit@@\n@@notseen@@ auditd does not run\n"))
    assert block_report(site) == 225
    assert "which programs sent them is not known: auditd does not run" in capfd.readouterr().out


# block keep

@pytest.mark.parametrize("left, why", [
    ({"active-server-tools-block-off.timer": "active"}, "its timer still runs, so the block goes at its time"),
    ({"active-server-tools-block-off.service": "activating"}, "the block is being ended just now, at its time"),
    ({"goes-at-stop": ""}, "the block went just now, at its time")], ids=["the timer stays", "it is being ended", "it went meanwhile"])
def test_keep_looks_before_it_says_kept(box, left, why):  # noqa: F811
    for name, text in left.items():
        (box.folder / name).write_text(text, encoding="utf-8")
    (box.folder / "run/server-tools-block.until").touch()
    code, said, last = box.run(serverblock.KEEP)
    assert (code, last) == (1, why) and "@@kept@@" not in said
    assert (box.folder / "run/server-tools-block.until").exists()


def test_keep_that_kept_it_says_so(box):  # noqa: F811
    (box.folder / "run/server-tools-block.until").touch()
    assert box.run(serverblock.KEEP) == (0, ["@@kept@@"], "") and not (box.folder / "run/server-tools-block.until").exists()
