"""Tier 2: a report over the kernel's log that could not be read says so, and never "none" (gardener's Request 108, 2). The scripts themselves run here, by the real sh, with a stand-in for journalctl (tests/stubs/kernlog)."""
import subprocess

import pytest
from conftest import STUBS

from servertools import (
    serveraccept,
    serveracceptjudge,
    serverblockreport,
    servermemlog,
)

NOT_READ = "the kernel's log could not be read"
WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
QUIET = "2026-12-27T10:00:00+00:00 miao kernel: Linux version 7.0.0\n"
XID = "2026-12-27T10:01:00+00:00 miao kernel: NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.\n"
KILLED = "2026-12-27T10:01:00+00:00 miao kernel: Out of memory: Killed process 411 (python3)\n"
BLOCKED = "2026-12-27T10:01:00+00:00 miao kernel: SERVER-TOOLS-BLOCKED IN= OUT=ens5 SRC=10.0.0.2 DST=192.0.2.7 LEN=60 PROTO=TCP SPT=4000 DPT=443 UID=1000 GID=1000\n"
SINCE = "2026-12-27T10:00:00Z"


@pytest.fixture
def kernel(tmp_path, monkeypatch):
    """Run a script, with the marks of our own that it reads under /run, and this kernel's log (None: nobody can read it)."""
    monkeypatch.setenv("PATH", f"{STUBS / 'kernlog'}:/usr/bin:/bin")
    monkeypatch.setenv("KERNLOG_TEST_LOG", str(tmp_path / "log"))
    for name in ("memlog", "block"):
        (tmp_path / f"server-tools-{name}.since").write_text(SINCE + "\n", encoding="ascii")

    def ran(script, log, since=None):
        for name, text in (("log", log), ("log.since", since)):
            if text is not None:
                (tmp_path / name).write_text(text, encoding="utf-8")
        return subprocess.run(["sh", "-s"], input=script.replace("/run/", f"{tmp_path}/"), capture_output=True, text=True, check=False).stdout
    return ran


def hardware_errors(answer):
    [check] = [check for check in serveracceptjudge.judge(serveraccept.read_accept(answer), {}) if check.looked == "hardware errors in the kernel's log"]
    return check.found, check.verdict


@pytest.mark.parametrize("log, found", [(QUIET, ("none", "ok")), (QUIET + XID, (f"1: {XID.strip()}", "not ok")),
                                        pytest.param(None, (f"not known: {NOT_READ}", "not ok"), marks=WAITS), pytest.param("", (f"not known: {NOT_READ}", "not ok"), marks=WAITS)])
def test_accept(kernel, log, found):
    """A Mac has no os-release: that line of the script is left out."""
    assert hardware_errors(kernel(serveraccept.READ.replace(". /etc/os-release; ", ""), log)) == found


@pytest.mark.parametrize("log, last", [(QUIET, "kernel: nothing was killed for lack of memory"), (QUIET + KILLED, f"  {KILLED.strip()}"),
                                       pytest.param(None, f"kernel: whether something was killed for lack of memory is not known: {NOT_READ}", marks=WAITS)])
def test_memlog_report(kernel, log, last):
    assert servermemlog.summary(servermemlog.read_log(kernel(servermemlog.READ, log)))[-1] == f"memlog report: {last}"


def test_a_kernel_that_said_nothing_since_is_not_taken_for_one_that_cannot_be_read(kernel):
    answer = kernel(servermemlog.READ, QUIET, since="")
    assert servermemlog.summary(servermemlog.read_log(answer))[-1] == "memlog report: kernel: nothing was killed for lack of memory"


@pytest.mark.parametrize("log, last", [(QUIET, "nothing was blocked"), (QUIET + BLOCKED, "192.0.2.7 port 443 (tcp), from user 1000"),
                                       pytest.param(None, f"since {SINCE}, still on: what was blocked is not known: {NOT_READ}", marks=WAITS)])
def test_block_report(kernel, log, last):
    assert last in serverblockreport.summary(serverblockreport.read_report(kernel(serverblockreport.REPORT, log)))[-1]


@WAITS
def test_a_report_that_could_not_look_does_not_end_with_0(monkeypatch, capsys):
    monkeypatch.setattr(servermemlog, "_read_state", lambda *_args: (servermemlog.read_log(f"@@since@@ {SINCE}\n@@kills@@\n@@unread@@\n@@end@@\n"), 0))
    monkeypatch.setattr(serverblockreport, "_do_read", lambda *_args: (serverblockreport.read_report(f"@@since@@ {SINCE}\n@@kernel@@\n@@unread@@\n@@end@@\n"), 0))
    assert (servermemlog.memlog_report(None, None, "gex"), serverblockreport.report(None, None, "gex")) == (228, 225)
    assert capsys.readouterr().out.count(NOT_READ) == 2
