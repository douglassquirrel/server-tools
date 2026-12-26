"""Tier 2: what `server-job start --run-as USER` gives to the account (model-bench-tools' find, 25 December 2026): the start script itself, run by sh in a folder of the test's own in place of /data/work, with stand-ins for
chown, systemd-run and systemctl. Where a project has a release installed, whoever owns its folder can put another release in its place, so the account gets only the folder of its runs."""
import os
import subprocess
import time

import pytest
from conftest import STUBS

from servertools import serverjob, serverjobscripts


@pytest.fixture
def start(tmp_path):
    """Starts a run of "lab" as miao; the paths that were given to it, without what stands before them."""
    work = tmp_path / "work"
    work.mkdir()

    def run():
        env = {**os.environ, "PATH": f"{STUBS / 'jobowner'}:/usr/bin:/bin", "JOBOWNER_LOG": str(tmp_path / "log"), "JOBOWNER_TOP": "root", "JOBOWNER_JOBS": "root"}
        done = subprocess.run(["sh", "-s", "lab", "train", "60", "5", "miao", "true"], input=serverjob.START.replace("/data/work", str(work)).replace("/run/server-job-", f"{tmp_path}/lock-"), env=env, capture_output=True, text=True, check=False)
        assert done.returncode == 0 and done.stdout.startswith("@@started@@"), done.stderr
        calls = [line.split() for line in (tmp_path / "log").read_text(encoding="utf-8").splitlines()]
        assert [call[0] for call in calls].count("systemd-run") == 1
        return sorted(path.replace(f"{work}/", "") for call in calls if call[0] == "chown" for path in call[1:] if path.startswith("/"))
    run.work = work
    return run


GIVEN = ["lab/jobs"]             # what lies in it is written by the account itself


@pytest.mark.parametrize("installed", ["current", "a current that points nowhere", "releases"])
def test_a_folder_with_a_release_in_it_keeps_its_owner(start, installed):
    (start.work / "lab").mkdir()
    if installed == "releases":
        (start.work / "lab/releases").mkdir()
    else:
        (start.work / "lab/current").symlink_to("releases/1a2b")
        if installed == "current":
            (start.work / "lab/releases/1a2b").mkdir(parents=True)
    assert start() == GIVEN


def test_a_projects_folder_that_the_start_itself_makes_is_the_accounts(start):
    assert start() == ["lab", *GIVEN]


def test_a_folder_of_roots_that_was_there_already_is_not_given_away_with_no_release_in_it_either(start):
    """The models' folder, the logs', a queue: whoever typed its name as --who had root give it to the run's account (finding 7 of the table of what runs as root, 25 December 2026)."""
    (start.work / "lab").mkdir()
    assert start() == GIVEN


# What root writes in the folder of the runs, which is the account's own: nothing. It would follow a link that the account put there, and make or change a file anywhere on the machine

def script(tmp_path, text, *args, **more):
    """One of server-job's scripts, run as if by root; how it ended, and what the stand-ins were called with."""
    env = {**os.environ, "PATH": f"{STUBS / 'jobowner'}:/usr/bin:/bin", "JOBOWNER_LOG": str(tmp_path / "log"), "XDG_RUNTIME_DIR": str(tmp_path), **more}
    done = subprocess.run(["sh", "-s", "lab", "train", *args], input=text.replace("/data/work", str(tmp_path / "work")).replace("/run/server-job-", f"{tmp_path}/lock-"), env=env, capture_output=True, text=True, check=False)
    return done, (tmp_path / "log").read_text(encoding="utf-8").splitlines()


@pytest.fixture
def jobs(tmp_path):
    (tmp_path / "work/lab/jobs").mkdir(parents=True)
    return tmp_path / "work/lab/jobs"


AS_MIAO = ("60", "5", "miao", "true")


OWN = {"JOBOWNER_WORK": "miao"}
OF_ITS_GROUP = {"JOBOWNER_OPEN": "/work", "JOBOWNER_SAYS": "miao drwxrwxr-x"}


@pytest.mark.parametrize("work", [OWN, OF_ITS_GROUP])
@pytest.mark.parametrize("there", [True, False])
def test_where_the_account_could_change_the_folder_of_all_projects_it_makes_its_own_and_root_gives_nothing(tmp_path, work, there):
    """It could put another folder in the place of the one that root just made, or a link on the way to it."""
    (tmp_path / "work").mkdir()
    if there:
        (tmp_path / "work/lab").mkdir()
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, **work, JOBOWNER_TOP="root" if there else "miao")
    assert done.returncode == 0 and f"runuser -u miao -- mkdir -p {tmp_path}/work/lab/jobs" in calls
    assert not any(call.startswith("chown") for call in calls)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("there", [True, False])
def test_nor_where_it_could_change_the_folder_above_that_one(tmp_path, there):
    """/data (gardener's I2 of its reading of da5126d, 26 December 2026)."""
    test_where_the_account_could_change_the_folder_of_all_projects_it_makes_its_own_and_root_gives_nothing(tmp_path, {"JOBOWNER_ABOVE": "miao"}, there)


def test_an_account_that_cannot_make_the_folder_of_its_runs_is_told_the_way(tmp_path):
    (tmp_path / "work/lab").mkdir(parents=True)
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, **OWN, JOBOWNER_TOP="root", JOBOWNER_ACCOUNT_FAILS="1")
    assert (done.returncode, done.stderr) == (3, f"miao cannot make {tmp_path}/work/lab/jobs: give it {tmp_path}/work/lab, or start the run under another --who\n")
    assert not any(call.startswith(("chown", "systemd-run")) for call in calls)


def test_all_files_of_a_start_are_written_as_the_account(tmp_path, jobs):
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_NO_ACCOUNT="1")
    assert done.returncode == 0 and any(call.startswith("runuser -u miao -- ") for call in calls)
    assert list(jobs.iterdir()) == []                # the account's part was left out: root itself wrote nothing


@pytest.mark.parametrize("part", ["started", "end.sh"])
@pytest.mark.parametrize("there", [True, False])
def test_a_start_follows_no_link_that_lies_where_its_files_go(tmp_path, jobs, part, there):
    other = tmp_path / "a file of the machine's"
    if there:
        other.write_text("as it was\n", encoding="utf-8")
    (jobs / f"train.{part}").symlink_to(other)
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    assert done.returncode == 0 and not (jobs / f"train.{part}").is_symlink()
    assert other.read_text(encoding="utf-8") == "as it was\n" if there else not other.exists()
    assert not any(call.startswith("chown") and "train" in call for call in calls)


def test_the_log_is_opened_by_the_run_itself_and_not_by_systemd_which_opens_it_as_root(tmp_path, jobs):
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    [call] = [call for call in calls if call.startswith("systemd-run ")]
    assert done.returncode == 0 and "append:" not in call and "StandardOutput" not in call
    program = call.partition(" -- ")[2]
    assert program.startswith("/bin/sh -c ") and program.endswith(f" {jobs}/train.log true")


def test_the_run_writes_its_output_and_its_errors_in_the_log_and_gets_its_words_as_given(tmp_path, jobs):
    """The unit's own command, run here without systemd."""
    words = ["sh", "-c", 'echo "$1"; echo wrong >&2; exit 7', "sh", "it's $HOME `x` é"]
    ended = subprocess.run(["/bin/sh", "-c", serverjobscripts.IN_THE_LOG, "sh", str(jobs / "train.log"), *words], check=False)
    assert ended.returncode == 7 and (jobs / "train.log").read_text(encoding="utf-8") == "it's $HOME `x` é\nwrong\n"


def test_a_folder_of_the_runs_that_is_a_link_is_refused_and_what_it_points_to_is_given_to_nobody(tmp_path, jobs):
    jobs.rmdir()
    other = tmp_path / "a folder of the machine's"
    other.mkdir()
    jobs.symlink_to(other)
    done, calls = script(tmp_path, serverjob.START, *AS_MIAO)
    assert done.returncode == 3 and "is a link" in done.stderr and list(other.iterdir()) == []
    assert not any(call.startswith(("chown", "systemd-run")) for call in calls)


def test_no_change_of_owner_follows_a_link(tmp_path, jobs):
    """One put there just after the look would else be followed."""
    calls = script(tmp_path, serverjob.START, *AS_MIAO, JOBOWNER_TOP="root", JOBOWNER_JOBS="root")[1]
    changes = [call for call in calls if call.startswith("chown")]
    assert changes and all(call.startswith("chown -h miao ") for call in changes)


@pytest.mark.parametrize("there", [True, False])
def test_a_stop_through_root_follows_no_link_either(tmp_path, jobs, there):
    other = tmp_path / "a file of the machine's"
    if there:
        other.write_text("as it was\n", encoding="utf-8")
    (jobs / "train.stopped").symlink_to(other)
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="1")
    assert done.returncode == 0 and done.stdout.endswith("@@stopped@@\n") and any(call.startswith("runuser -u miao -- ") for call in calls)
    assert not (jobs / "train.stopped").is_symlink() and (jobs / "train.stopped").read_text(encoding="utf-8").endswith("Z\n")
    assert other.read_text(encoding="utf-8") == "as it was\n" if there else not other.exists()


# A stop is a stop, also where its note cannot be written: a full disk, say (gardener's M5, 25 December 2026)

@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
@pytest.mark.parametrize("through_root", [True, False])
def test_a_run_is_stopped_even_when_that_cannot_be_written_down(tmp_path, jobs, through_root):
    jobs.chmod(0o555)
    done, calls = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="1", **({} if through_root else {"JOBOWNER_UID": "990"}))
    jobs.chmod(0o755)
    assert any(call.startswith("runuser ") for call in calls) == through_root
    assert "systemctl stop server-job-lab-train" in calls
    assert done.returncode == 0 and done.stdout.splitlines()[-2:] == ["@@unnoted@@", "@@stopped@@"]


def test_a_stop_does_not_wait_for_its_note_before_it_stops_the_run(tmp_path, jobs):
    """A disk that hangs would else keep the run going: the note is a pipe here, on which nobody reads until the stop has been asked."""
    os.mkfifo(jobs / "a pipe")
    text = serverjob.STOP.replace('rm -f "$1"; ', "").replace('$name.stopped"', 'a pipe"')
    env = {**os.environ, "PATH": f"{STUBS / 'jobowner'}:/usr/bin:/bin", "JOBOWNER_LOG": str(tmp_path / "log"), "JOBOWNER_RUNS": "1"}
    with subprocess.Popen(["sh", "-s", "lab", "train"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True) as going:
        try:
            going.stdin.write(text.replace("/data/work", str(tmp_path / "work")))
            going.stdin.close()
            until = time.monotonic() + 10
            while time.monotonic() < until and "systemctl stop " not in ((tmp_path / "log").read_text(encoding="utf-8") if (tmp_path / "log").exists() else ""):
                time.sleep(0.02)
            assert "systemctl stop server-job-lab-train" in (tmp_path / "log").read_text(encoding="utf-8")
            assert (jobs / "a pipe").read_text(encoding="utf-8").endswith("Z\n")
            assert going.wait(10) == 0
        finally:
            going.kill()


def test_a_stop_that_systemd_refuses_gives_the_line_to_stop_it_by_hand(tmp_path, jobs):
    done, _ = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="1", JOBOWNER_STOP_FAILS="1")
    assert done.returncode == 4 and "@@stopped@@" not in done.stdout
    assert done.stdout.splitlines()[-1] == "@@by-hand@@ sudo systemctl stop server-job-lab-train"


def test_a_stop_of_a_run_in_an_accounts_own_systemd_gives_that_line(tmp_path, jobs):
    (jobs / "train.user-unit").write_text("miao\n", encoding="utf-8")
    done, _ = script(tmp_path, serverjob.STOP, JOBOWNER_RUNS="own", JOBOWNER_STOP_FAILS="1")
    assert done.stdout.splitlines()[-1] == "@@by-hand@@ sudo systemctl --user --machine=miao@ stop server-job-lab-train"
