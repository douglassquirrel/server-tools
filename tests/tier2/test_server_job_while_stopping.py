"""Tier 2: `server-job start` on a server that has been asked to shut down: it said "started, limit 12h", and the run died within ten minutes; `card run` refuses then (gardener, 28 December 2026, 08:30Z, its point 7).
systemd keeps the moment in /run/systemd/shutdown/scheduled, for every account to read: seen on Ubuntu 26.04 after `shutdown -h +10`, `shutdown -r +10` and `systemctl reboot --when`; `shutdown -c` takes the file away. The script is run here by the real sh, with stand-ins for what root would call."""
import pytest
from test_server_job_owner import AS_MIAO, jobs, script  # noqa: F401

from servertools import serverjob, serverjobscripts

SCHEDULED = "USEC=1798454256685107\nWARN_WALL=1\nMODE={}\nUID=0\n"
REFUSED = "this server is to {} soon, as was asked of it (shutdown): a run would be cut off, so nothing was started. See when: cat {}/scheduled; to call it off: sudo shutdown -c\n"


def started(tmp_path, text):
    return script(tmp_path, text.replace("/run/systemd/shutdown", str(tmp_path / "shutdown")), *AS_MIAO, JOBOWNER_NO_ACCOUNT="1")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("mode, words", [("poweroff", "stop"), ("halt", "stop"), ("reboot", "restart"), ("kexec", "restart")])
def test_no_run_is_started_that_the_shutdown_would_cut_off(tmp_path, jobs, mode, words):  # noqa: F811
    (tmp_path / "shutdown").mkdir()
    (tmp_path / "shutdown/scheduled").write_text(SCHEDULED.format(mode), encoding="utf-8")
    (tmp_path / "log").write_text("", encoding="utf-8")
    done, calls = started(tmp_path, serverjob.START)
    assert (done.returncode, done.stdout, done.stderr) == (3, "", REFUSED.format(words, tmp_path / "shutdown"))
    assert not any(call.startswith(("systemd-run", "chown", "runuser")) for call in calls) and list(jobs.iterdir()) == []


def test_with_the_shutdown_called_off_it_is_started(tmp_path, jobs):  # noqa: F811
    (tmp_path / "shutdown").mkdir()
    done, _ = started(tmp_path, serverjob.START)
    assert done.returncode == 0 and done.stdout.startswith("@@started@@")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_run_in_an_accounts_own_systemd_asks_too_before_anything_is_made():
    for text in (serverjobscripts.START, serverjobscripts.START_USER):
        assert text.count(serverjobscripts.NOT_WHILE_STOPPING) == 1
        assert text.index(serverjobscripts.NOT_WHILE_STOPPING) < text.index("mkdir")
