"""Tier 2: serverjobwait, server-job wait (Miao task 77b; Settled 115; PLAN.md "server-job"): asks a run's status every
so often until it is no longer running, waits through a lost connection, and exits with the run's own code. serverjob's
read_run is replaced by a recorder that gives each read in turn; describe is serverjob's own; the sleep is a recorder."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverjob, serverjobwait

T0 = "2026-12-13T18:00:35Z"
T1 = "2026-12-13T18:30:00Z"
BOOT = "2026-12-13T09:00:00Z"


def facts(active="inactive", started=T0, stopped="", boot=BOOT, end=None):
    result, code, status, ended = end or ("", "", "", "")
    return {"active": active, "started": started, "stopped": stopped, "boot": boot, "result": result, "code": code,
            "status": status, "ended": ended}


RUNNING = facts(active="active")
LOST = serverjob.JobError("server-job: gex is not answering over ssh: it may be stopped, starting, or unreachable "
                          "from here: see server-job status", 203)


class Reads:
    """read_run's answers in turn (facts, or a JobError to raise), the calls made, and the sleeps asked for."""

    def __init__(self, monkeypatch, *answers):
        self.answers = list(answers)
        self.calls = []
        self.sleeps = []
        monkeypatch.setattr(serverjob, "read_run", self.read)

    def read(self, settings, server, name, who, job):
        self.calls.append((name, who, job))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def sleep(self, seconds):
        self.sleeps.append(seconds)


def wait(reads, every=30):
    return serverjobwait.wait({"settings": True}, {"server": True}, "gex", "in-house-tools", "ctl", every=every,
                              sleep=reads.sleep)


def said(*lines):
    return "".join(f"server-job: gex: {line}\n" for line in lines)


def test_waits_while_it_runs_then_exits_with_its_own_code(monkeypatch, capfd):
    reads = Reads(monkeypatch, RUNNING, RUNNING, facts(end=("exit-code", "exited", "3", T1)))
    assert wait(reads) == 3
    assert reads.sleeps == [30, 30]
    assert reads.calls == [("gex", "in-house-tools", "ctl")] * 3
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: running since {T0}: waiting for it to end",
                                       f"in-house-tools/ctl: ended {T1} with exit 3 (started {T0})"), "")


def test_a_run_already_ended_with_0_is_said_and_waits_for_nothing(monkeypatch, capfd):
    reads = Reads(monkeypatch, facts(end=("success", "exited", "0", T1)))
    assert wait(reads) == 0
    assert reads.sleeps == []
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: ended {T1} with exit 0 (started {T0})"), "")


def test_every_sets_the_time_between_reads(monkeypatch):
    reads = Reads(monkeypatch, RUNNING, facts(end=("success", "exited", "0", T1)))
    wait(reads, every=5)
    assert reads.sleeps == [5]


@pytest.mark.parametrize("ended, words", [
    (facts(stopped=T1, end=("success", "killed", "TERM", T1)), f"ended {T1} by stop (started {T0})"),
    (facts(end=("timeout", "killed", "TERM", T1)), f"ended {T1} at its limit (started {T0})"),
    (facts(end=("signal", "killed", "KILL", T1)), f"ended {T1} by signal KILL (started {T0})"),
])
def test_a_run_ended_by_stop_its_limit_or_a_signal_is_124(monkeypatch, capfd, ended, words):
    reads = Reads(monkeypatch, ended)
    assert wait(reads) == 124
    assert capfd.readouterr() == (said(f"in-house-tools/ctl: {words}"), "")


@pytest.mark.parametrize("ended, words", [
    (facts(boot="2026-12-13T18:30:20Z", end=("success", "killed", "TERM", T1)),
     f"ended {T1} when the server restarted (started {T0})"),
    (facts(boot="2026-12-13T19:00:00Z"),
     f"gone: the server restarted while it ran, and nothing recorded its end (started {T0})"),
])
def test_a_run_ended_or_lost_by_a_restart_is_243(monkeypatch, capfd, ended, words):
    reads = Reads(monkeypatch, RUNNING, ended)
    assert wait(reads) == 243
    assert capfd.readouterr().out.splitlines()[-1] == f"server-job: gex: in-house-tools/ctl: {words}"


def test_no_run_of_that_name_is_242(monkeypatch, capfd):
    reads = Reads(monkeypatch, facts(started=""))
    assert wait(reads) == 242
    assert capfd.readouterr() == ("", said("in-house-tools/ctl: no run of that name"))
    assert reads.sleeps == []


def test_a_lost_connection_is_said_once_and_waited_through(monkeypatch, capfd):
    reads = Reads(monkeypatch, RUNNING, LOST, LOST, LOST, RUNNING, facts(end=("exit-code", "exited", "1", T1)))
    assert wait(reads) == 1
    assert reads.sleeps == [30] * 5
    out, err = capfd.readouterr()
    assert err == "server-job: gex: not answering over ssh: still waiting for in-house-tools/ctl\n"
    assert out == said(f"in-house-tools/ctl: running since {T0}: waiting for it to end", "answering again",
                       f"in-house-tools/ctl: ended {T1} with exit 1 (started {T0})")


def test_a_connection_lost_twice_is_said_each_time(monkeypatch, capfd):
    reads = Reads(monkeypatch, LOST, RUNNING, LOST, facts(end=("success", "exited", "0", T1)))
    assert wait(reads) == 0
    out, err = capfd.readouterr()
    assert err.count("not answering over ssh") == 2
    assert out.count("answering again") == 2


def test_a_read_that_fails_on_the_server_ends_the_wait_with_its_code(monkeypatch, capfd):
    failed = serverjob.JobError("server-job: gex: in-house-tools/ctl: the read failed on the server (exit 2): boom", 241)
    reads = Reads(monkeypatch, RUNNING, failed)
    assert wait(reads) == 241
    err = capfd.readouterr().err
    assert err == "server-job: gex: in-house-tools/ctl: the read failed on the server (exit 2): boom\n"
    assert reads.sleeps == [30]


def test_the_running_line_is_said_once_however_long_it_runs(monkeypatch, capfd):
    reads = Reads(monkeypatch, *[RUNNING] * 6, facts(end=("success", "exited", "0", T1)))
    wait(reads)
    assert capfd.readouterr().out.count("waiting for it to end") == 1


def test_messages_name_the_server_they_are_given(monkeypatch, capfd):
    reads = Reads(monkeypatch, LOST, facts(end=("success", "exited", "0", T1)))
    serverjobwait.wait({}, {}, "lab", "in-house-tools", "ctl", every=30, sleep=reads.sleep)
    out, err = capfd.readouterr()
    assert "server-job: lab: " in out and "server-job: lab: " in err and "gex" not in out + err
