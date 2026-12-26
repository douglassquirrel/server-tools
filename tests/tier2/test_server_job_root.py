"""Tier 2: what server-job does through root where the folder of the runs is an account's (gardener's M4 and I3, 25 December 2026, 16:50Z): nothing of that folder is ever run, no run goes in a folder that a third account could change, and what lies there is read as its
owner, since root would follow a link. The scripts themselves are run by sh, in a folder of the test's own, with the stand-ins of test_server_job_owner.py."""
import subprocess

import pytest
from test_server_job_owner import AS_MIAO, jobs, script  # noqa: F401

from servertools import serverjob, serverjobscripts

AS_ROOT = ("60", "5", "root", "true")
ROOTS = {"JOBOWNER_TOP": "root", "JOBOWNER_JOBS": "root"}
SECRET = "a line of a file that only root may read\n"


def called(calls, *names):
    return [call for call in calls if call.startswith(names)]


# The words that write a run's end are systemd's own: no file of the folder is run

def test_no_file_of_the_folder_is_run_at_the_end_of_a_run(tmp_path, jobs):  # noqa: F811
    (jobs / "train.end.sh").write_text("#!/bin/sh\nan older release's\n", encoding="utf-8")
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    [call] = called(calls, "systemd-run ")
    assert done.returncode == 0 and "end.sh" not in call and not (jobs / "train.end.sh").exists()
    assert f"--property=ExecStopPost=:/bin/sh -c '{serverjobscripts.AT_THE_END}' sh {jobs}/train.end" in call


def test_an_accounts_own_systemd_is_given_the_same_words(tmp_path, jobs):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START_USER, *AS_MIAO, JOBOWNER_UID="990")
    [call] = called(calls, "systemd-run ")
    assert done.returncode == 0 and f"--property=ExecStopPost=:/bin/sh -c '{serverjobscripts.AT_THE_END}' sh {jobs}/train.end" in call
    assert not (jobs / "train.end.sh").exists() and (jobs / "train.user-unit").read_text(encoding="utf-8") == "miao\n"


def test_these_words_write_how_the_run_ended(tmp_path):
    """As systemd runs them. They hold nothing that it, or the quotes around them, would change."""
    assert not set("'\\%") & set(serverjobscripts.AT_THE_END.replace("+%Y-%m-%dT%H:%M:%SZ", ""))
    end = tmp_path / "train.end"
    subprocess.run(["/bin/sh", "-c", serverjobscripts.AT_THE_END, "sh", str(end)], env={"PATH": "/usr/bin:/bin", "SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "3"}, check=True)
    facts = serverjob.read_status(end.read_text(encoding="utf-8"))
    assert (facts["result"], facts["code"], facts["status"]) == ("exit-code", "exited", "3") and facts["ended"].endswith("Z") and len(facts["ended"]) == 20


# Whose the folders may be

@pytest.mark.parametrize("args, owners, whose, account, folder", [
    (AS_ROOT, {"JOBOWNER_TOP": "root", "JOBOWNER_JOBS": "miao"}, "miao", "root", "/lab/jobs"),
    (AS_ROOT, {"JOBOWNER_TOP": "miao", "JOBOWNER_JOBS": "root"}, "miao", "root", "/lab"),
    (AS_MIAO, {"JOBOWNER_TOP": "root", "JOBOWNER_JOBS": "film"}, "film", "miao", "/lab/jobs"),
    (AS_MIAO, {"JOBOWNER_TOP": "film", "JOBOWNER_JOBS": "miao"}, "film", "miao", "/lab"),
    (AS_MIAO, {"JOBOWNER_TOP": "UNKNOWN", "JOBOWNER_JOBS": "miao"}, "UNKNOWN", "miao", "/lab"),
])
def test_no_run_goes_in_a_folder_that_a_third_account_could_change(tmp_path, jobs, args, owners, whose, account, folder):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *args, **owners)
    way = f"start it with --run-as {whose}, or under another --who" if whose != "UNKNOWN" else "start it under another --who"
    assert (done.returncode, done.stderr) == (3, f"{tmp_path}/work{folder} belongs to {whose}, who could put anything in the place of what {account}'s run writes there: {way}\n")
    assert not called(calls, "chown", "systemd-run", "runuser") and list(jobs.iterdir()) == []


def test_nor_where_another_account_could_put_another_project_in_the_place_of_this_one(tmp_path, jobs):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *AS_ROOT, **ROOTS, JOBOWNER_WORK="film")
    assert (done.returncode, done.stderr) == (3, f"{tmp_path}/work belongs to film, who could put anything in the place of what root's run writes there: start it with --run-as film, or give that folder to root\n")
    assert not called(calls, "chown", "systemd-run", "runuser")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nor_where_another_account_could_put_another_folder_in_the_place_of_all_projects(tmp_path, jobs):  # noqa: F811
    """/data, above /data/work (gardener's I2 of its reading of da5126d, 26 December 2026)."""
    done, calls = script(tmp_path, serverjob.START, *AS_ROOT, **ROOTS, JOBOWNER_ABOVE="film")
    assert (done.returncode, done.stderr) == (3, f"{tmp_path} belongs to film, who could put anything in the place of what root's run writes there: start it with --run-as film, or give that folder to root\n")
    assert not called(calls, "chown", "systemd-run", "runuser")


def test_what_lies_below_it_is_read_as_its_owner(tmp_path, old_run):
    _, calls = read(tmp_path, "STATUS", (), **ROOTS, JOBOWNER_WORK="film")
    assert called(calls, "runuser -u film -- ")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_as_the_owner_of_the_folder_above_all_projects(tmp_path, old_run):
    _, calls = read(tmp_path, "STATUS", (), **ROOTS, JOBOWNER_ABOVE="film")
    assert called(calls, "runuser -u film -- ")


@pytest.mark.parametrize("args, owners", [(AS_ROOT, ROOTS), (AS_MIAO, ROOTS), (AS_MIAO, {}), (AS_MIAO, {"JOBOWNER_TOP": "root"})])
def test_a_run_goes_in_folders_that_are_roots_or_its_own(tmp_path, jobs, args, owners):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *args, **owners)
    assert done.returncode == 0 and called(calls, "systemd-run ")


def shown(tmp_path, *units):
    """systemctl show of these units: (name, user, folder, state)."""
    path = tmp_path / "shown"
    path.write_text("\n".join(f"Id=server-job-{name}.service\nUser={user}\nWorkingDirectory={tmp_path}/work/{folder}\nActiveState={state}\n" for name, user, folder, state in units), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("state", ["active", "deactivating"])
def test_the_folder_is_not_given_away_while_another_accounts_run_goes_in_it(tmp_path, jobs, state):  # noqa: F811
    units = shown(tmp_path, ("lab-long", "root", "lab", state))
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, **ROOTS, JOBOWNER_SHOWN=units)
    assert (done.returncode, done.stderr) == (3, f"server-job-lab-long, a run of root's, goes in {jobs}, which would be miao's then: start it once that has ended, or under another --who\n")
    assert not called(calls, "chown", "systemd-run")


@pytest.mark.parametrize("unit", [("lab-long", "miao", "lab", "active"), ("lab-long", "root", "lab", "failed"), ("lab-two-long", "root", "lab-two", "active")])
def test_its_own_runs_ended_ones_and_another_projects_do_not_count(tmp_path, jobs, unit):  # noqa: F811
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, **ROOTS, JOBOWNER_SHOWN=shown(tmp_path, unit))
    assert done.returncode == 0 and called(calls, "systemd-run ")


# What lies there from before goes aside, links too, before the unit starts

@pytest.mark.parametrize("args, owners", [(AS_ROOT, ROOTS), (AS_MIAO, {})])
@pytest.mark.parametrize("part", ["log", "end", "stopped", "user-unit"])
@pytest.mark.parametrize("there", [True, False])
def test_an_old_name_is_out_of_the_way_also_with_no_run_before_it(tmp_path, jobs, args, owners, part, there):  # noqa: F811
    other = tmp_path / "a file of the machine's"
    if there:
        other.write_text("as it was\n", encoding="utf-8")
    (jobs / f"train.{part}").symlink_to(other)
    done, _ = script(tmp_path, serverjob.START, *args, **owners)
    assert done.returncode == 0 and not (jobs / f"train.{part}").is_symlink()
    [aside] = jobs.glob(f"train-before-*.{part}")          # put aside, not deleted: a log may lie there
    assert aside.is_symlink() and (other.read_text(encoding="utf-8") == "as it was\n" if there else not other.exists())


def test_the_time_of_an_old_run_is_used_in_a_name_only_if_it_is_one(tmp_path, jobs):  # noqa: F811
    (jobs / "train.started").write_text("../../else/where\n", encoding="utf-8")
    (jobs / "train.log").write_text("old\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.START, *AS_MIAO)
    [aside] = jobs.glob("train-before-*.log")
    assert done.returncode == 0 and aside.read_text(encoding="utf-8") == "old\n"


def test_an_old_runs_files_keep_its_time_as_before(tmp_path, jobs):  # noqa: F811
    for part, words in (("started", "2026-12-25T10:00:00Z\n"), ("log", "old\n")):
        (jobs / f"train.{part}").write_text(words, encoding="utf-8")
    script(tmp_path, serverjob.START, *AS_MIAO)
    assert (jobs / "train-2026-12-25T100000Z.log").read_text(encoding="utf-8") == "old\n"
    done, _ = script(tmp_path, serverjob.LIST, **ROOTS)
    assert [line for line in done.stdout.splitlines() if line.startswith("@@run@@")] == ["@@run@@ train"]


@pytest.mark.parametrize("state", ["deactivating", "activating"])
def test_a_run_that_is_still_ending_is_going(tmp_path, jobs, state):  # noqa: F811
    """Else its files were put aside under it, and the new one refused by systemd."""
    (jobs / "train.started").write_text("2026-12-25T10:00:00Z\n", encoding="utf-8")
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_RUNS=state)
    assert done.stdout == "@@already@@ 2026-12-25T10:00:00Z\n" and not called(calls, "systemd-run")
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS=state)
    assert "systemctl stop server-job-lab-train" in calls


# Reading: as the owner of the folder, never as root through a link

READS = [("STATUS", ()), ("LIST", ()), ("OUTPUT", ("all",)), ("OUTPUT", ("20",))]


@pytest.fixture
def old_run(jobs):  # noqa: F811
    for part in ("started", "stopped", "end", "log"):
        (jobs / f"train.{part}").write_text(SECRET, encoding="utf-8")
    return jobs


def read(tmp_path, name, more, **env):
    return script(tmp_path, getattr(serverjob, name), *more, **env)


@pytest.mark.parametrize("name, more", READS)
def test_root_reads_as_the_owner_of_the_folder(tmp_path, old_run, name, more):
    done, calls = read(tmp_path, name, more)
    assert SECRET in done.stdout and called(calls, "runuser -u miao -- ")
    done, _ = read(tmp_path, name, more, JOBOWNER_NO_ACCOUNT="1")
    assert SECRET not in done.stdout                 # the account's part was left out: root itself read nothing


@pytest.mark.parametrize("name, more", READS)
def test_the_projects_folder_counts_too_as_its_owner_can_put_another_in_the_place_of_the_runs(tmp_path, old_run, name, more):
    _, calls = read(tmp_path, name, more, JOBOWNER_JOBS="root")
    assert called(calls, "runuser -u miao -- ")


@pytest.mark.parametrize("name, more", READS)
def test_what_is_roots_own_is_read_by_root_but_no_link_that_was_left_there(tmp_path, jobs, name, more):  # noqa: F811
    other = tmp_path / "a file of the machine's"
    other.write_text(SECRET, encoding="utf-8")
    for part in ("started", "stopped", "end", "log"):
        (jobs / f"train.{part}").symlink_to(other)
    done, calls = read(tmp_path, name, more, **ROOTS)
    assert SECRET not in done.stdout and not called(calls, "runuser")
    if name == "OUTPUT":
        assert (done.returncode, done.stderr) == (3, f"{jobs}/train.log is a link: it is not read\n")


@pytest.mark.parametrize("name, more", READS[2:])
def test_an_account_that_is_not_root_reads_a_log_as_itself(tmp_path, old_run, name, more):
    done, calls = read(tmp_path, name, more, JOBOWNER_UID="990")
    assert SECRET in done.stdout and not called(calls, "runuser")


def test_an_account_that_is_not_root_reads_a_state_as_itself(tmp_path, old_run):
    for name in ("STATUS", "LIST"):
        done, calls = read(tmp_path, name, (), JOBOWNER_UID="990")
        assert SECRET in done.stdout and not called(calls, "runuser")


@pytest.mark.parametrize("name, more", READS)
def test_a_folder_whose_owner_has_no_name_is_not_said_to_hold_nothing(tmp_path, old_run, name, more):
    done, _ = read(tmp_path, name, more, JOBOWNER_TOP="root", JOBOWNER_JOBS="UNKNOWN")
    assert (done.returncode, done.stderr) == (3, f"{old_run} belongs to an account that has no name here, and root reads nothing in it: read it as its owner\n")


def test_the_start_of_a_run_that_goes_is_read_as_the_owner_too(tmp_path, old_run):
    _, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_RUNS="1")
    assert called(calls, "runuser -u miao -- cat ")


# Which systemd a run is in is asked of the machine's own first: the mark in the folder is the account's to write

@pytest.fixture
def decoy(jobs):  # noqa: F811
    (jobs / "train.user-unit").write_text("film\n", encoding="utf-8")
    (jobs / "train.started").write_text("2026-12-25T10:00:00Z\n", encoding="utf-8")
    return jobs


def test_a_mark_put_there_does_not_turn_a_stop_to_another_unit(tmp_path, decoy):
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="1")
    assert done.returncode == 0 and [call for call in called(calls, "systemctl") if " stop " in call] == ["systemctl stop server-job-lab-train"]


def test_nor_does_it_say_which_accounts_systemd_is_asked(tmp_path, decoy):
    _, calls = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="own")
    assert "systemctl --user --machine=miao@ stop server-job-lab-train" in calls and not [call for call in calls if "film" in call]


def test_a_run_of_the_machines_own_systemd_is_said_to_go_whatever_the_mark_says(tmp_path, decoy):
    done, _ = script(tmp_path, serverjob.STATUS, JOBOWNER_RUNS="1", JOBOWNER_UID="990")
    assert "@@active@@ active\n" in done.stdout


# An end that nothing recorded is not always a restart

def gone(boot):
    return serverjob.describe({**serverjob.read_status(""), "active": "inactive", "started": "2026-12-25T10:00:00Z", "boot": boot})


def test_a_run_whose_end_was_not_recorded_met_a_restart_if_there_was_one_since():
    assert gone("2026-12-25T11:00:00Z") == ("gone", "gone: the server restarted while it ran, and nothing recorded its end (started 2026-12-25T10:00:00Z)")


def test_a_run_whose_end_was_not_recorded_is_not_said_to_have_met_a_restart_that_was_not():
    assert gone("2026-12-25T09:00:00Z") == ("gone", "gone: it runs no more, and nothing recorded its end, though the server has not restarted since: was its disk full? (started 2026-12-25T10:00:00Z)")
