"""Tier 2: the folders on the way to a folder of root's, link by link, in sh and in Python (gardener's I2 of its reading of 8859d83, 26 December 2026). Where /data is root's own link to /mnt/big/data, whoever owns /mnt/big can put another `data` there: root's installs and runs did not look at
it, as they asked of /data itself, links followed, alone. The scripts run in sh with the stand-ins of test_install_roots_folders.py and test_server_job_root.py."""
import os
import subprocess

import pytest
from conftest import STUBS
from test_server_job_owner import script

from servertools import rootsown, serverjob

AS_ROOT = ("60", "5", "root", "true")


@pytest.fixture
def linked(tmp_path):
    """in: a link to big/middle, which is a link to disk/data; in/work is there."""
    top = tmp_path.resolve()
    (top / "disk/data/work").mkdir(parents=True)
    (top / "big").mkdir()
    (top / "big/middle").symlink_to("../disk/data")
    (top / "in").symlink_to(top / "big/middle")
    return top


def words(folder, says):
    return rootsown.WORDS.format(folder=folder, says=says)


def guard(folder, odd=None):
    env = {**os.environ, "PATH": f"{STUBS / 'rootfolder'}:/usr/bin:/bin", **({"ROOTFOLDER_ODD": odd, "ROOTFOLDER_SAYS": "ana ana drwxr-xr-x"} if odd else {})}
    done = subprocess.run(["sh", "-c", rootsown.guard(str(folder)) + "echo right"], capture_output=True, text=True, check=False, env=env)
    return done.returncode, done.stdout + done.stderr


@pytest.mark.parametrize("odd", ["big", "disk", "disk/data"])
def test_in_sh_each_folder_that_holds_a_link_or_what_it_leads_to_counts(linked, odd):
    assert guard(linked / "in/work", f"/{odd}") == (4, words(linked / odd, "ana ana drwxr-xr-x") + "\n")


def test_in_sh_a_way_that_is_all_roots_is_right_and_so_is_what_is_not_there(linked):
    assert guard(linked / "in/work") == (0, "right\n") and guard(linked / "in/not there") == (0, "right\n")


def test_in_sh_a_link_that_leads_round_to_itself_comes_to_an_end(linked):
    (linked / "round").symlink_to("round")
    assert guard(linked / "round/x")[0] == 0          # there is no such folder: whoever makes something in it hears of it


@pytest.mark.parametrize("odd", ["big", "disk"])
def test_in_python_too(linked, monkeypatch, odd):
    real = os.stat

    def all_roots_but(path, *more, **kinds):
        found = list(real(path, *more, **kinds))
        found[4], found[0] = (4711 if str(path) == f"{linked}/{odd}" else 0), found[0] & ~0o022
        return os.stat_result(found)
    monkeypatch.setattr(rootsown.os, "stat", all_roots_but)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert rootsown.why_not([str(linked / "in/work")]).startswith(f"{linked}/{odd} can be changed by another account than root (")


def test_no_run_goes_where_the_folder_behind_a_link_is_a_groups(tmp_path):
    top = tmp_path.resolve()
    (top / "big/work/lab/jobs").mkdir(parents=True)
    (top / "work").symlink_to(top / "big/work")
    done, calls = script(top, serverjob.START, *AS_ROOT, JOBOWNER_TOP="root", JOBOWNER_JOBS="root", JOBOWNER_OPEN="/big", JOBOWNER_SAYS="film drwxrwxr-x")
    assert (done.returncode, done.stderr) == (3, f"{top}/big may be written in by the group film, who could put anything in the place of what root's run writes there; first: sudo chmod go-w {top}/big\n")
    assert not any(call.startswith(("chown", "systemd-run", "runuser")) for call in calls)


NOT_WHOLE = "lab/x is no whole path (it does not begin at /), so whether another account than root could change it is not known"


def test_a_path_that_does_not_begin_at_the_top_is_refused_in_python(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert rootsown.why_not(["lab/x"]) == NOT_WHOLE


def test_and_in_sh():
    assert guard("lab/x") == (4, f"{NOT_WHOLE}\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_run_in_a_folder_that_the_account_could_lead_elsewhere_by_a_link_further_up_is_given_nothing(tmp_path):
    """/data is root's own link to big/data, and big is the run's own account's: it was asked of /data and /data/work alone, and root made and gave away folders by path in a tree that the account can turn (gardener's I2 of its reading of 27cd707)."""
    top = tmp_path.resolve()
    (top / "big/work").mkdir(parents=True)
    (top / "work").symlink_to(top / "big/work")
    done, calls = script(top, serverjob.START, "60", "5", "miao", "true", JOBOWNER_TOP="root", JOBOWNER_OPEN="/big", JOBOWNER_SAYS="miao drwxrwxr-x")
    assert done.returncode == 0 and f"runuser -u miao -- mkdir -p {top}/work/lab/jobs" in calls and not any(call.startswith("chown") for call in calls)
