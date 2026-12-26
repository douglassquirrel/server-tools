"""Tier 2: server-job where two accounts have to do with a run (gardener's reading of 25 December 2026, 18:09Z): a run in the systemd manager of another account than the highest owner's (M3), a folder that a group may write in (M4), two starts at one moment (M6), and a folder
that lies in an account's own (I1). The scripts themselves are run by sh with the stand-ins of test_server_job_owner.py."""
import os

import pytest
from test_server_job_owner import AS_MIAO, jobs, script  # noqa: F401
from test_server_job_root import AS_ROOT, ROOTS, called

from servertools import serverjob, serverjobwait

SINCE = "2026-12-25T10:00:00Z"
TWO = {"JOBOWNER_TOP": "film", "JOBOWNER_JOBS": "miao"}          # the project's folder is film's, the runs' miao's
NOT_KNOWN = "whether a run of that name goes is not known: the systemd that it was started in does not answer"


@pytest.fixture
def own_run(jobs):  # noqa: F811
    """A run that miao started in its own systemd."""
    (jobs / "train.user-unit").write_text("miao\n", encoding="utf-8")
    (jobs / "train.started").write_text(f"{SINCE}\n", encoding="utf-8")
    return jobs


# M3: whose systemd is asked

def test_a_run_in_its_owners_systemd_is_stopped_where_the_projects_folder_is_a_third_accounts(tmp_path, own_run):
    done, calls = script(tmp_path, serverjob.STOP, **TWO, JOBOWNER_RUN_OF="miao")
    assert done.returncode == 0 and "@@stopped@@" in done.stdout and "systemctl --user --machine=miao@ stop server-job-lab-train" in calls


def test_the_account_that_the_mark_names_is_asked_too_if_a_folder_on_the_way_is_its_own(tmp_path, own_run):
    (own_run / "train.user-unit").write_text("film\n", encoding="utf-8")
    done, calls = script(tmp_path, serverjob.STOP, **TWO, JOBOWNER_RUN_OF="film")
    assert done.returncode == 0 and "systemctl --user --machine=film@ stop server-job-lab-train" in calls


def test_a_systemd_that_does_not_answer_is_not_told_as_a_run_that_goes_no_more(tmp_path, own_run):
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_SILENT="miao")
    assert (done.returncode, done.stdout, done.stderr.splitlines()[-1]) == (5, "", NOT_KNOWN) and not [call for call in calls if " stop " in call]
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_SILENT="miao")
    assert (done.returncode, done.stderr.splitlines()[-1]) == (3, NOT_KNOWN) and not called(calls, "systemd-run")
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_SILENT="miao")
    assert "@@active@@ not-known\n" in done.stdout


def test_but_a_run_whose_end_is_written_has_ended_whoever_answers(tmp_path, own_run):
    (own_run / "train.end").write_text("@@code@@ exited\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.STOP, JOBOWNER_SILENT="miao")
    assert (done.returncode, done.stdout) == (0, "@@not-running@@\n")


def facts(**more):
    return {**serverjob.read_status(""), "boot": "2026-12-25T09:00:00Z", **more}


def test_that_it_is_not_known_is_said_and_a_wait_goes_on(monkeypatch, capsys):
    unknown, ended = facts(active="not-known", started=SINCE), facts(active="inactive", started=SINCE, result="success", code="exited", status="0", ended="2026-12-25T10:05:00Z")
    assert serverjob.describe(unknown) == ("unknown", f"not known whether it runs: the systemd that it was started in does not answer, and its end is not written (started {SINCE})")
    answers = [unknown, unknown, ended]
    monkeypatch.setattr(serverjob, "read_run", lambda *_args: answers.pop(0))
    assert serverjobwait.wait({}, {}, "gex", "lab", "train", sleep=lambda _seconds: None) == 0
    assert capsys.readouterr().out.count("not known whether it runs") == 1


# M4: who else may write in a folder on the way

@pytest.mark.parametrize("folder, args, owners", [("/work", AS_ROOT, ROOTS), ("/lab", AS_ROOT, ROOTS), ("/lab/jobs", AS_ROOT, ROOTS), ("/work", AS_MIAO, ROOTS), ("/lab", AS_MIAO, {})])
@pytest.mark.parametrize("says, who", [("film drwxrwxr-x", "the group film"), ("root drwxr-xrwx", "everybody"), ("root drwxrwxrwt", "everybody")])
def test_no_run_goes_in_a_folder_that_others_may_write_in(tmp_path, jobs, folder, args, owners, says, who):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *args, **owners, JOBOWNER_OPEN=folder, JOBOWNER_SAYS=says)
    path = {"/work": tmp_path / "work", "/lab": tmp_path / "work/lab", "/lab/jobs": jobs}[folder]
    assert (done.returncode, done.stderr) == (3, f"{path} may be written in by {who}, who could put anything in the place of what {args[2]}'s run writes there; first: sudo chmod go-w {path}\n")
    assert not called(calls, "chown", "systemd-run", "runuser")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("folder, args, owners", [("/work", AS_ROOT, ROOTS), ("/lab", AS_ROOT, ROOTS), ("/lab/jobs", AS_ROOT, ROOTS), ("/work", AS_MIAO, ROOTS), ("/lab", AS_MIAO, {})])
def test_nor_in_one_that_roots_own_group_may_write_in(tmp_path, jobs, folder, args, owners):  # noqa: F811
    """An access rule (setfacl) for a third account shows as just that."""
    who = "the group root, or an account that an access rule (setfacl) names"
    test_no_run_goes_in_a_folder_that_others_may_write_in(tmp_path, jobs, folder, args, owners, "root drwxrwxr-x", who)


@pytest.mark.parametrize("args, owners, says", [(AS_MIAO, {}, "miao drwxrwxr-x"), (AS_MIAO, ROOTS, "miao drwxrwxr-x")])
def test_the_runs_accounts_own_group_may(tmp_path, jobs, args, owners, says):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *args, **owners, JOBOWNER_OPEN="/lab", JOBOWNER_SAYS=says)
    assert done.returncode == 0 and called(calls, "systemd-run ")


# M6: two starts at one moment, and a run whose start cannot be read

def test_a_start_waits_for_another_of_the_same_name_and_gives_up_in_words(tmp_path, jobs):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    assert done.returncode == 0 and called(calls, "flock") and calls.index(called(calls, "flock")[0]) < calls.index(called(calls, "systemctl is-active")[0])
    (tmp_path / "log").unlink()
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_LOCKED="1")
    assert (done.returncode, done.stderr) == (3, "another start of that name is at work: look at its status; if that shows none, see who holds the lock: sudo lslocks | grep server-job\n") and not called(calls, "systemd-run", "chown")


def test_a_start_that_systemd_refused_leaves_the_start_of_a_run_that_goes(tmp_path, jobs, monkeypatch):  # noqa: F811
    done, _ = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_NO_START="1")
    assert done.returncode == 4 and not (jobs / "train.started").exists()
    seen = serverjob.START.replace("systemd-run --quiet", "JOBOWNER_RUNS=1; export JOBOWNER_RUNS; systemd-run --quiet")          # another start won meanwhile
    done, _ = script(tmp_path, seen, *AS_MIAO, JOBOWNER_NO_START="1")
    assert done.returncode == 4 and (jobs / "train.started").exists()


def test_a_run_that_goes_is_said_to_run_though_its_start_cannot_be_read():
    assert serverjob.describe(facts(active="active")) == ("running", "running, since when is not known")
    assert serverjob.describe(facts(active="inactive")) == ("none", "no run of that name")


# I1: in an account's own folder the account makes the folder of its runs, and nothing there is given to it

def test_nothing_in_an_accounts_own_folder_is_given_to_it(tmp_path, jobs):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    assert done.returncode == 0 and not called(calls, "chown") and f"runuser -u miao -- mkdir -p {jobs}" in calls


def test_a_folder_of_roots_that_lies_there_is_refused(tmp_path, jobs):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_JOBS="root")
    assert (done.returncode, done.stderr) == (3, f"{jobs} is not miao's, in a folder that is: look at what lies in it, and move it aside first\n") and not called(calls, "chown", "systemd-run")


def test_a_projects_folder_that_is_a_link_is_refused(tmp_path):
    (tmp_path / "elsewhere/jobs").mkdir(parents=True)
    (tmp_path / "work").mkdir()
    os.symlink(tmp_path / "elsewhere", tmp_path / "work/lab")
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    assert (done.returncode, done.stderr) == (3, f"{tmp_path}/work/lab is a link: no run is started through one\n") and not called(calls, "chown", "systemd-run", "runuser")
