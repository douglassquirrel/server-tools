"""Tier 2: server-job where a systemd gives no answer, and where two starts meet (gardener's second reading for the air-gapped box, 25 December 2026, 18:58Z; its B1 to B4): no answer is never "not running" or "gone", a dry run says no more than the real stop, and the
second of two starts takes nothing of the first's away. The scripts themselves are run by sh with the stand-ins of test_server_job_owner.py."""
import pytest
from test_server_job_owner import AS_MIAO, jobs, script  # noqa: F401
from test_server_job_root import called
from test_server_job_two_accounts import NOT_KNOWN, SINCE, facts

from servertools import serverjob

AN_ACCOUNT = {"JOBOWNER_UID": "990"}          # the stand-in for id calls it root all the same
HELD = "another start of that name is at work: look at its status; if that shows none, see who holds the lock: {}lslocks | grep server-job\n"


@pytest.fixture
def began(jobs):  # noqa: F811
    """A run that root started: a unit of the machine's own systemd, so with no mark."""
    (jobs / "train.started").write_text(f"{SINCE}\n", encoding="utf-8")
    return jobs


# B1: the machine's own systemd

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_machine_whose_systemd_does_not_answer_is_not_told_as_a_run_that_goes_no_more(tmp_path, began):
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="machine")
    assert "@@active@@ not-known\n" in done.stdout
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_SILENT="machine")
    assert (done.returncode, done.stdout, done.stderr) == (5, "", f"{NOT_KNOWN}\n") and not [call for call in calls if " stop " in call]
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_SILENT="machine")
    assert (done.returncode, done.stderr) == (3, f"{NOT_KNOWN}\n") and not called(calls, "systemd-run") and (began / "train.started").read_text(encoding="utf-8") == f"{SINCE}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_but_a_run_whose_end_is_written_has_ended_whoever_is_silent(tmp_path, began):
    (began / "train.end").write_text("@@code@@ exited\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="machine")
    assert "@@active@@ inactive\n" in done.stdout


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_whose_start_is_not_written_is_not_known_either(tmp_path, jobs):  # noqa: F811
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="machine")
    assert "@@active@@ not-known\n" in done.stdout


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_mark_does_not_stand_in_for_the_machines_answer(tmp_path, began):
    """The mark is the account's to write."""
    (began / "train.user-unit").write_text("miao\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="machine")
    assert "@@active@@ not-known\n" in done.stdout
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="machine", JOBOWNER_RUN_OF="miao")
    assert "@@active@@ active\n" in done.stdout


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_whose_own_systemd_does_not_answer_is_not_told_that_its_run_has_gone(tmp_path, began):
    (began / "train.user-unit").write_text("root\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.STATUS, **AN_ACCOUNT, JOBOWNER_SILENT="own")
    assert "@@active@@ not-known\n" in done.stdout
    done, _ = script(tmp_path, serverjob.STATUS, **AN_ACCOUNT)
    assert "@@active@@ inactive\n" in done.stdout


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_is_said_whichever_systemd_is_silent():
    assert serverjob.describe(facts(active="not-known", started=SINCE)) == (
        "unknown", f"not known whether it runs: the systemd that it was started in does not answer, and its end is not written (started {SINCE})")
    assert serverjob.describe(facts(active="not-known")) == ("unknown", "not known whether a run of that name goes: systemd does not answer")


# B2

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_of_a_stop_says_that_it_is_not_known(monkeypatch, capsys):
    monkeypatch.setattr(serverjob, "read_run", lambda *_args: facts(active="not-known", started=SINCE))
    assert serverjob.stop({}, {}, "gex", "lab", "train", dry_run=True) == 241
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == (f"server-job: gex: lab/train: not known whether it runs: the systemd that it was started in does not answer, and its end is not written (started {SINCE}); "
                                                   "a stop now would fail; nothing was stopped\n")


# B3: two starts by an account in its own systemd

def user_start(tmp_path, text=serverjob.START_USER, **more):
    return script(tmp_path, text, *AS_MIAO, **AN_ACCOUNT, **more)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_second_start_in_an_accounts_own_systemd_waits_for_the_first(tmp_path, jobs):  # noqa: F811
    done, calls = user_start(tmp_path)
    assert done.returncode == 0 and calls.index(called(calls, "flock")[0]) < calls.index(called(calls, "systemctl")[0])
    assert (tmp_path / "server-job-lab-train.lock").stat().st_mode & 0o777 == 0o600
    (tmp_path / "log").unlink()
    done, calls = user_start(tmp_path, JOBOWNER_LOCKED="1")
    assert (done.returncode, done.stderr) == (3, HELD.format("")) and not called(calls, "systemd-run")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_that_systemd_refused_leaves_the_marks_of_a_run_that_goes(tmp_path, jobs):  # noqa: F811
    done, _ = user_start(tmp_path, JOBOWNER_NO_START="1")
    assert done.returncode == 4 and list(jobs.iterdir()) == []
    seen = serverjob.START_USER.replace("systemd-run --user", "JOBOWNER_RUNS=1; export JOBOWNER_RUNS; systemd-run --user")          # another start won meanwhile
    done, _ = user_start(tmp_path, seen, JOBOWNER_NO_START="1")
    assert done.returncode == 4 and sorted(path.name for path in jobs.iterdir()) == ["train.started", "train.user-unit"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_none_is_started_where_the_accounts_own_systemd_does_not_answer(tmp_path, began):
    (began / "train.user-unit").write_text("root\n", encoding="utf-8")
    done, calls = user_start(tmp_path, JOBOWNER_SILENT="own")
    assert (done.returncode, done.stderr) == (3, f"{NOT_KNOWN}\n") and not called(calls, "systemd-run")


# B4: root's lock

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lock_of_a_start_by_root_is_one_that_no_other_account_can_open(tmp_path, jobs):  # noqa: F811
    done, _ = script(tmp_path, serverjob.START, *AS_MIAO)
    assert done.returncode == 0 and (tmp_path / "lock-lab-train.lock").stat().st_mode & 0o777 == 0o600


def test_the_folders_of_a_start_by_root_have_the_rights_that_they_had(tmp_path):
    (tmp_path / "work").mkdir()
    done, _ = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_TOP="root")
    assert done.returncode == 0 and (tmp_path / "work/lab/jobs").stat().st_mode & 0o777 == 0o755


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_who_holds_the_lock_can_be_found(tmp_path, jobs):  # noqa: F811
    done, _ = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_LOCKED="1")
    assert (done.returncode, done.stderr) == (3, HELD.format("sudo "))
