"""Tier 2: what `server-job start --run-as USER` gives to the account (model-bench-tools' find, 25 December 2026): the start script itself, run by sh in a folder of the test's own in place of /data/work, with stand-ins for
chown, systemd-run and systemctl. Where a project has a release installed, whoever owns its folder can put another release in its place, so the account gets only the folder of its runs."""
import os
import subprocess

import pytest
from conftest import STUBS

from servertools import serverjob


@pytest.fixture
def start(tmp_path):
    """Starts a run of "lab" as miao; the paths that were given to it, without what stands before them."""
    work = tmp_path / "work"
    work.mkdir()

    def run():
        env = {**os.environ, "PATH": f"{STUBS / 'jobowner'}:/usr/bin:/bin", "JOBOWNER_LOG": str(tmp_path / "log")}
        done = subprocess.run(["sh", "-s", "lab", "train", "60", "5", "miao", "true"], input=serverjob.START.replace("/data/work", str(work)), env=env, capture_output=True, text=True, check=False)
        assert done.returncode == 0 and done.stdout.startswith("@@started@@"), done.stderr
        calls = [line.split() for line in (tmp_path / "log").read_text(encoding="utf-8").splitlines()]
        assert [call[0] for call in calls].count("systemd-run") == 1
        return sorted(path.replace(f"{work}/", "") for call in calls if call[0] == "chown" for path in call[1:] if path.startswith("/"))
    run.work = work
    return run


GIVEN = ["lab/jobs", "lab/jobs/train.started"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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


@pytest.mark.parametrize("there", [True, False])
def test_a_folder_with_no_release_in_it_is_the_accounts_as_before(start, there):
    if there:
        (start.work / "lab").mkdir()
    assert start() == ["lab", *GIVEN]
