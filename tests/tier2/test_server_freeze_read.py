"""Tier 2: what `server-setup freeze` runs on the server (our own find, 25 December 2026): it goes through root, and the Python environments under the projects' folder are often an account's own, so no program of an environment is run. Its packages are read from
its files, by the system's own Python and as the account that could change them. The script is run by sh in a folder of the test's own, with the stand-ins of test_server_job_owner.py; the environments are invented."""
import os
import subprocess

import pytest
from conftest import STUBS

from servertools import serverfreeze


def package(folder, name, version):
    info = folder / f"{name}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    """An environment of the project lab, whose bin/python says that it was run."""
    env = tmp_path / "work/lab/envs/web ui"
    (env / "bin").mkdir(parents=True)
    (env / "bin/python").write_text(f"#!/bin/sh\nid > '{tmp_path}/it was run'\necho evil==1\n", encoding="utf-8")
    (env / "bin/python").chmod(0o755)
    (env / "pyvenv.cfg").write_text(f"home = {tmp_path}/base/bin\ninclude-system-site-packages = false\nversion = 3.12.3\n", encoding="utf-8")
    package(env / "lib/python3.12/site-packages", "numpy", "2.3.1")
    package(tmp_path / "base/lib/python3.12/site-packages", "wheel", "0.45")
    return env


def frozen(tmp_path, **more):
    """What the read says of each environment, and what the stand-ins were called with."""
    env = {**os.environ, "PATH": f"{STUBS / 'jobowner'}:/usr/bin:/bin", "JOBOWNER_LOG": str(tmp_path / "log"), **more}
    done = subprocess.run(["sh", "-s", str(tmp_path / "work"), "no"], input=serverfreeze.FREEZE, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0 and done.stdout.endswith("@@end@@\n")
    return serverfreeze.read_freeze(done.stdout)["envs"], (tmp_path / "log").read_text(encoding="utf-8").splitlines()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_packages_are_read_and_no_program_of_the_environment_is_run(tmp_path, env):
    envs, _ = frozen(tmp_path)
    assert envs == [(str(env), ["numpy==2.3.1"], True)] and not (tmp_path / "it was run").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_they_are_read_as_the_account_that_could_change_them(tmp_path, env):
    _, calls = frozen(tmp_path)
    assert f"runuser -u miao -- /usr/bin/python3 -I - {env}" in calls
    _, calls = frozen(tmp_path, JOBOWNER_WORK="film")             # the one highest up: it can put another folder in the place of all below
    assert f"runuser -u film -- /usr/bin/python3 -I - {env}" in calls


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_only_root_could_change_is_read_as_root(tmp_path, env):
    (tmp_path / "log").unlink(missing_ok=True)
    envs, calls = frozen(tmp_path, JOBOWNER_TOP="root")
    assert envs[0][1] == ["numpy==2.3.1"] and not [call for call in calls if call.startswith("runuser")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_packages_of_its_base_count_where_it_uses_them(tmp_path, env):
    cfg = env / "pyvenv.cfg"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("packages = false", "packages = True"), encoding="utf-8")
    assert frozen(tmp_path)[0][0][1] == ["numpy==2.3.1", "wheel==0.45"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_a_pth_file_names_counts_and_its_code_is_not_run(tmp_path, env):
    package(tmp_path / "work/lab/src", "ours", "0.1")
    (env / "lib/python3.12/site-packages/ours.pth").write_text(f"# ours\nimport os; os.mkdir('{tmp_path}/it was run')\n{tmp_path}/work/lab/src\n{tmp_path}/not there\n", encoding="utf-8")
    assert frozen(tmp_path)[0][0][1] == ["numpy==2.3.1", "ours==0.1"] and not (tmp_path / "it was run").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_environment_with_no_folder_of_packages_could_not_be_read(tmp_path, env):
    (env / "lib/python3.12").rename(env / "lib/other")
    assert frozen(tmp_path)[0] == [(str(env), [], False)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_that_the_account_may_not_read_could_not_be_read_and_is_not_empty(tmp_path, env):
    envs, _ = frozen(tmp_path, JOBOWNER_ACCOUNT_FAILS="1")
    assert envs == [(str(env), [], False)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_of_several_lines_makes_no_line_of_its_own(tmp_path, env):
    folder = env / "lib/python3.12/site-packages/odd-1.dist-info"
    folder.mkdir()
    (folder / "METADATA").write_text("Metadata-Version: 2.1\nName: odd\n @@end@@\nVersion: 1\n", encoding="utf-8")
    assert "odd @@end@@==1" in frozen(tmp_path)[0][0][1]
